"""Preprocess BharatPotHole dataset: polygon->bbox normalization, deduplication, and session-grouped splitting."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from PIL import Image

from .config import BHARATPOTHOLE_DIR, PROCESSED_ROOT, RANDOM_SEED, SPLIT_RATIOS


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _normalize_yolo_label_lines(label_path: Path) -> tuple[list[str], int, int]:
    """Convert mixed 5-col bbox & >5-col polygon annotations to clean 5-col YOLO bboxes."""
    if not label_path.exists():
        return [], 0, 0
    raw_lines = [ln.strip() for ln in label_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    clean_lines: list[str] = []
    poly_converted = 0
    dropped = 0

    for line in raw_lines:
        parts = line.split()
        cls_id = int(float(parts[0]))
        coords = [float(x) for x in parts[1:]]

        if len(parts) == 5:
            xc, yc, w, h = coords
            x1 = max(0.0, min(1.0, xc - w / 2.0))
            y1 = max(0.0, min(1.0, yc - h / 2.0))
            x2 = max(0.0, min(1.0, xc + w / 2.0))
            y2 = max(0.0, min(1.0, yc + h / 2.0))
        elif len(parts) > 5 and len(coords) % 2 == 0:
            xs = [max(0.0, min(1.0, v)) for v in coords[0::2]]
            ys = [max(0.0, min(1.0, v)) for v in coords[1::2]]
            x1, x2 = min(xs), max(xs)
            y1, y2 = min(ys), max(ys)
            poly_converted += 1
        else:
            dropped += 1
            continue

        nw = x2 - x1
        nh = y2 - y1
        if nw <= 1e-4 or nh <= 1e-4:
            dropped += 1
            continue
        nxc = (x1 + x2) / 2.0
        nyc = (y1 + y2) / 2.0
        clean_lines.append(f"{cls_id} {nxc:.6f} {nyc:.6f} {nw:.6f} {nh:.6f}")

    return clean_lines, poly_converted, dropped


def _assign_grouped_stratified_splits(df: pd.DataFrame, group_col: str = "video_session_id") -> pd.Series:
    """Assign train/val/test by group while preserving frame & positive-class ratios."""
    rng = np.random.default_rng(RANDOM_SEED)
    grp = (
        df.groupby(group_col)
        .agg(n_frames=("filename", "count"), n_pos=("has_pothole", "sum"), n_boxes=("num_boxes", "sum"))
        .reset_index()
    )
    # Shuffle deterministically then sort descending by size within positive/negative strata
    grp["_rand"] = rng.random(len(grp))
    grp = grp.sort_values(["n_frames", "_rand"], ascending=[False, True]).reset_index(drop=True)

    total_frames = float(grp["n_frames"].sum())
    total_pos = max(1.0, float(grp["n_pos"].sum()))
    targets = {"train": SPLIT_RATIOS[0], "val": SPLIT_RATIOS[1], "test": SPLIT_RATIOS[2]}
    cur_frames = {"train": 0.0, "val": 0.0, "test": 0.0}
    cur_pos = {"train": 0.0, "val": 0.0, "test": 0.0}

    session_to_split: dict[str, str] = {}
    for _, row in grp.iterrows():
        # Pick split with largest positive deficit across frame & positive-frame targets
        best_split = max(
            ("train", "val", "test"),
            key=lambda s: (targets[s] - cur_frames[s] / total_frames) + (targets[s] - cur_pos[s] / total_pos),
        )
        session_to_split[row[group_col]] = best_split
        cur_frames[best_split] += row["n_frames"]
        cur_pos[best_split] += row["n_pos"]

    return df[group_col].map(session_to_split)


def run_bharatpothole_preprocessing() -> dict:
    out_dir = PROCESSED_ROOT / "bharatpothole_yolo"
    out_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes: dict[str, dict] = {}
    records: list[dict] = []
    corrupt_images = 0
    duplicate_images = 0
    total_poly_converted = 0
    total_dropped_boxes = 0

    for orig_split in ("train", "valid", "test"):
        img_dir = BHARATPOTHOLE_DIR / orig_split / "images"
        lbl_dir = BHARATPOTHOLE_DIR / orig_split / "labels"
        for img_name in sorted(os.listdir(img_dir)):
            img_path = img_dir / img_name
            lbl_path = lbl_dir / (Path(img_name).stem + ".txt")

            try:
                with Image.open(img_path) as im:
                    im.verify()
                with Image.open(img_path) as im:
                    w, h = im.size
            except Exception:
                corrupt_images += 1
                continue

            md5 = _md5(img_path)
            if md5 in seen_hashes:
                duplicate_images += 1
                continue
            seen_hashes[md5] = {"orig_split": orig_split, "filename": img_name}

            clean_lines, poly_conv, dropped = _normalize_yolo_label_lines(lbl_path)
            total_poly_converted += poly_conv
            total_dropped_boxes += dropped

            session_id = img_name.split("_frame_")[0]
            records.append(
                {
                    "filename": img_name,
                    "orig_split": orig_split,
                    "video_session_id": session_id,
                    "md5": md5,
                    "width": w,
                    "height": h,
                    "num_boxes": len(clean_lines),
                    "has_pothole": int(len(clean_lines) > 0),
                    "poly_converted": poly_conv,
                    "src_image_path": str(img_path),
                    "_clean_lines": clean_lines,
                }
            )

    df = pd.DataFrame(records)
    df["split"] = _assign_grouped_stratified_splits(df, group_col="video_session_id")

    # Materialize clean YOLO directories & labels
    for sp in ("train", "val", "test"):
        (out_dir / sp / "images").mkdir(parents=True, exist_ok=True)
        (out_dir / sp / "labels").mkdir(parents=True, exist_ok=True)

    for _, row in df.iterrows():
        sp = row["split"]
        src_img = Path(row["src_image_path"])
        dst_img = out_dir / sp / "images" / row["filename"]
        dst_lbl = out_dir / sp / "labels" / (Path(row["filename"]).stem + ".txt")
        _link_or_copy(src_img, dst_img)
        lines = row["_clean_lines"]
        dst_lbl.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    # Write clean data.yaml
    data_yaml = {
        "path": str(out_dir),
        "train": "train/images",
        "val": "val/images",
        "test": "test/images",
        "nc": 1,
        "names": ["pothole"],
    }
    (out_dir / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")

    manifest = df.drop(columns=["_clean_lines"])
    manifest.to_csv(out_dir / "bharatpothole_manifest.csv", index=False)

    # Verify zero leakage
    split_sessions = {sp: set(manifest.loc[manifest["split"] == sp, "video_session_id"]) for sp in ("train", "val", "test")}
    summary = {
        "total_unique_images": int(len(manifest)),
        "corrupt_images_removed": int(corrupt_images),
        "duplicate_images_removed": int(duplicate_images),
        "polygons_converted_to_bbox": int(total_poly_converted),
        "degenerate_boxes_dropped": int(total_dropped_boxes),
        "total_clean_boxes": int(manifest["num_boxes"].sum()),
        "unique_video_sessions": int(manifest["video_session_id"].nunique()),
        "session_overlap_train_val": len(split_sessions["train"] & split_sessions["val"]),
        "session_overlap_train_test": len(split_sessions["train"] & split_sessions["test"]),
        "session_overlap_val_test": len(split_sessions["val"] & split_sessions["test"]),
        "splits": {},
    }
    for sp in ("train", "val", "test"):
        sub = manifest[manifest["split"] == sp]
        summary["splits"][sp] = {
            "images": int(len(sub)),
            "pct_images": round(len(sub) / len(manifest) * 100.0, 2),
            "sessions": int(sub["video_session_id"].nunique()),
            "positive_images": int(sub["has_pothole"].sum()),
            "positive_rate_pct": round(sub["has_pothole"].mean() * 100.0, 2),
            "total_boxes": int(sub["num_boxes"].sum()),
        }

    (out_dir / "bharatpothole_split_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
