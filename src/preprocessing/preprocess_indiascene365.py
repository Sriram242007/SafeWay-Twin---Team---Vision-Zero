"""Preprocess IndiaScene365: MD5 deduplication, OpenCV visibility features, and stratified splits."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from .config import INDIASCENE365_DIR, PROCESSED_ROOT, RANDOM_SEED, SPLIT_RATIOS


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


def _extract_visibility_features(img_path: Path) -> dict | None:
    """Compute OpenCV low-light, contrast, blur, haze (dark channel), and color cast features."""
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        return None
    orig_h, orig_w = img.shape[:2]
    # Standardize analysis resolution for resolution-invariant edge/laplacian metrics
    resized = cv2.resize(img, (640, 360), interpolation=cv2.INTER_AREA)

    ycrcb = cv2.cvtColor(resized, cv2.COLOR_BGR2YCrCb)
    y_chan = ycrcb[:, :, 0].astype(np.float32)
    mean_lum = float(np.mean(y_chan))
    std_lum = float(np.std(y_chan))
    p5_lum = float(np.percentile(y_chan, 5))
    p95_lum = float(np.percentile(y_chan, 95))
    michelson_contrast = float((p95_lum - p5_lum) / (p95_lum + p5_lum + 1e-6))
    rms_contrast = float(std_lum / 255.0)

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(gx * gx + gy * gy)
    sobel_edge_density = float(np.mean(grad_mag > 30.0))

    # Dark Channel Prior (He et al. haze/fog density proxy)
    min_rgb = np.min(resized.astype(np.float32) / 255.0, axis=2)
    kernel = np.ones((15, 15), np.uint8)
    dark_channel = cv2.erode(min_rgb, kernel)
    dark_channel_mean = float(np.mean(dark_channel))
    dark_channel_p90 = float(np.percentile(dark_channel, 90))

    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    s_chan = hsv[:, :, 1].astype(np.float32) / 255.0
    mean_sat = float(np.mean(s_chan))
    std_sat = float(np.std(s_chan))

    b_mean, g_mean, r_mean = [float(np.mean(resized[:, :, c])) for c in range(3)]
    blue_red_ratio = float(b_mean / (r_mean + 1e-6))
    rgb_avg = (b_mean + g_mean + r_mean) / 3.0
    gray_world_dev = float(
        (abs(b_mean - rgb_avg) + abs(g_mean - rgb_avg) + abs(r_mean - rgb_avg)) / (3.0 * 255.0)
    )

    # Composite low-visibility risk index [0, 1] (higher = poorer visibility / haze / low contrast)
    low_vis_index = float(
        np.clip(
            0.40 * dark_channel_mean
            + 0.35 * (1.0 - michelson_contrast)
            + 0.25 * (1.0 - min(1.0, mean_sat * 2.0)),
            0.0,
            1.0,
        )
    )

    return {
        "orig_width": int(orig_w),
        "orig_height": int(orig_h),
        "mean_luminance": round(mean_lum, 3),
        "std_luminance": round(std_lum, 3),
        "p5_luminance": round(p5_lum, 3),
        "p95_luminance": round(p95_lum, 3),
        "michelson_contrast": round(michelson_contrast, 4),
        "rms_contrast": round(rms_contrast, 4),
        "laplacian_var": round(laplacian_var, 3),
        "sobel_edge_density": round(sobel_edge_density, 4),
        "dark_channel_mean": round(dark_channel_mean, 4),
        "dark_channel_p90": round(dark_channel_p90, 4),
        "mean_saturation": round(mean_sat, 4),
        "std_saturation": round(std_sat, 4),
        "blue_red_ratio": round(blue_red_ratio, 4),
        "gray_world_deviation": round(gray_world_dev, 4),
        "low_visibility_index": round(low_vis_index, 4),
    }


def _parse_valid_voc_xmls(out_dir: Path) -> dict:
    """Parse valid Foggy and Rainy Pascal VOC XMLs (excluding corrupted Day XMLs)."""
    rows = []
    for cond in ("Foggy", "Rainy"):
        xml_dir = INDIASCENE365_DIR / "XML Files" / cond
        for fn in sorted(os.listdir(xml_dir)):
            tree = ET.parse(xml_dir / fn)
            sz = tree.find("size")
            w = int(sz.findtext("width", "640")) if sz is not None else 640
            h = int(sz.findtext("height", "640")) if sz is not None else 640
            for obj in tree.findall("object"):
                name = (obj.findtext("name") or "").strip()
                bnd = obj.find("bndbox")
                if bnd is None:
                    continue
                rows.append(
                    {
                        "condition": cond.lower(),
                        "xml_file": fn,
                        "image_ref": tree.findtext("filename", ""),
                        "class_name": name,
                        "width": w,
                        "height": h,
                        "xmin": float(bnd.findtext("xmin", "0")),
                        "ymin": float(bnd.findtext("ymin", "0")),
                        "xmax": float(bnd.findtext("xmax", "0")),
                        "ymax": float(bnd.findtext("ymax", "0")),
                    }
                )
    df_voc = pd.DataFrame(rows)
    df_voc.to_csv(out_dir / "indiascene365_voc_annotations.csv", index=False)
    return {
        "total_valid_voc_boxes": int(len(df_voc)),
        "by_condition": df_voc.groupby("condition")["class_name"].value_counts().to_dict() if len(df_voc) else {},
    }


def run_indiascene365_preprocessing() -> dict:
    out_dir = PROCESSED_ROOT / "indiascene365_weather"
    out_dir.mkdir(parents=True, exist_ok=True)

    sources = [
        ("day_clear", "Day2Rainy/Day/Train A"),
        ("day_clear", "Day2Rainy/Day/Test A"),
        ("rainy", "Day2Rainy/Rainy/Train B"),
        ("rainy", "Day2Rainy/Rainy/Test B"),
        ("day_clear", "Day2fog/Day/Train A"),
        ("day_clear", "Day2fog/Day/Test A"),
        ("foggy", "Day2fog/foggy/Train B"),
        ("foggy", "Day2fog/foggy/Test B"),
    ]

    seen_hashes: dict[str, dict] = {}
    records: list[dict] = []
    duplicates_removed = 0
    corrupt_removed = 0
    cross_class_conflicts = 0

    for weather_cls, rel in sources:
        folder = INDIASCENE365_DIR / rel
        for fn in sorted(os.listdir(folder)):
            fp = folder / fn
            md5 = _md5(fp)
            if md5 in seen_hashes:
                duplicates_removed += 1
                if seen_hashes[md5]["weather_class"] != weather_cls:
                    cross_class_conflicts += 1
                continue

            feats = _extract_visibility_features(fp)
            if feats is None:
                corrupt_removed += 1
                continue

            unique_name = f"{weather_cls}_{md5[:10]}_{fn}"
            rec = {
                "image_id": md5[:12],
                "weather_class": weather_cls,
                "source_folder": rel,
                "orig_filename": fn,
                "clean_filename": unique_name,
                "md5": md5,
                "src_path": str(fp),
                **feats,
            }
            seen_hashes[md5] = rec
            records.append(rec)

    df = pd.DataFrame(records)

    # Stratified 70 / 15 / 15 split
    val_test_ratio = SPLIT_RATIOS[1] + SPLIT_RATIOS[2]
    train_idx, temp_idx = train_test_split(
        df.index, test_size=val_test_ratio, stratify=df["weather_class"], random_state=RANDOM_SEED
    )
    rel_test = SPLIT_RATIOS[2] / val_test_ratio
    val_idx, test_idx = train_test_split(
        temp_idx, test_size=rel_test, stratify=df.loc[temp_idx, "weather_class"], random_state=RANDOM_SEED
    )

    df["split"] = "train"
    df.loc[val_idx, "split"] = "val"
    df.loc[test_idx, "split"] = "test"

    # Materialize clean directory structure & export OpenCV visibility feature CSVs
    for _, row in df.iterrows():
        dst = out_dir / row["split"] / row["weather_class"] / row["clean_filename"]
        _link_or_copy(Path(row["src_path"]), dst)

    df.to_csv(out_dir / "visibility_features_full.csv", index=False)
    for sp in ("train", "val", "test"):
        df[df["split"] == sp].to_csv(out_dir / f"visibility_features_{sp}.csv", index=False)

    voc_summary = _parse_valid_voc_xmls(out_dir)

    summary = {
        "total_unique_images": int(len(df)),
        "duplicates_removed": int(duplicates_removed),
        "corrupt_removed": int(corrupt_removed),
        "cross_class_conflicts": int(cross_class_conflicts),
        "class_distribution_total": df["weather_class"].value_counts().to_dict(),
        "splits": {
            sp: {
                "total": int((df["split"] == sp).sum()),
                "by_class": df[df["split"] == sp]["weather_class"].value_counts().to_dict(),
            }
            for sp in ("train", "val", "test")
        },
        "feature_means_by_class": (
            df.groupby("weather_class")[
                ["mean_luminance", "michelson_contrast", "laplacian_var", "dark_channel_mean", "mean_saturation", "low_visibility_index"]
            ]
            .mean()
            .round(4)
            .to_dict(orient="index")
        ),
        "voc_annotations": {
            "total_valid_voc_boxes": voc_summary["total_valid_voc_boxes"],
            "note": "Only Foggy & Rainy XMLs exported; XML Files/Day had corrupted Roboflow README text in <name> tags.",
        },
    }
    (out_dir / "indiascene365_split_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
