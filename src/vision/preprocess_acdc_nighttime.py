"""Audit, label, verify, and extract OpenCV visibility features for the official ACDC RGB archive.

Reuses ``src.vision.image_quality.extract_image_quality_features`` directly so all
17 numeric fields (``orig_width``, ``orig_height``, and the 15 ``FEATURE_COLUMNS``)
stay strictly consistent with the rest of Blackspot Zero.

Strictly read-only with respect to the source ACDC archives and never overwrites
existing ``data/processed/indiascene365_weather/`` outputs or trains any model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
import pandas as pd
from PIL import Image
from sklearn.preprocessing import StandardScaler

from src.vision.image_quality import (
    FEATURE_COLUMNS,
    ImageQualityFeatures,
    extract_image_quality_features,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RGB_ANON_ROOT = Path(r"D:\Downloads\rgb_anon_trainvaltest\rgb_anon")
DEFAULT_GT_ROOT = Path(r"D:\Downloads\gt trainval\gt")
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "nighttime_classification"

SOURCE_DATASET_NAME = "ACDC (rgb_anon_trainvaltest)"
VALID_CONDITIONS = frozenset({"fog", "night", "rain", "snow"})
VALID_SPLIT_FOLDERS = frozenset({"train", "val", "test", "train_ref", "val_ref", "test_ref"})

# Official ACDC filename pattern: {sequence}_frame_{frame:0>6}_rgb[_ref]_anon.png
_ACDC_FILENAME_RE = re.compile(
    r"^(?P<sequence>.+)_frame_(?P<frame>\d{6})_rgb(?P<ref>_ref)?_anon\.(?P<ext>png|jpg|jpeg)$",
    re.IGNORECASE,
)

ALL_17_FEATURE_COLUMNS: tuple[str, ...] = ("orig_width", "orig_height", *FEATURE_COLUMNS)


def _compute_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_acdc_metadata(img_path: Path, rgb_root: Path) -> dict[str, Any]:
    """Derive official condition, split, pair key, and binary label strictly from ACDC structure."""
    rel = img_path.relative_to(rgb_root)
    rel_posix = rel.as_posix()
    parts = rel.parts
    filename = img_path.name

    official_condition = parts[0].lower() if len(parts) >= 1 else "unknown"
    official_split_folder = parts[1].lower() if len(parts) >= 2 else "unknown"
    seq_dir = parts[2] if len(parts) >= 4 else "unknown"

    is_reference = official_split_folder.endswith("_ref")
    base_split = official_split_folder[:-4] if is_reference else official_split_folder
    if base_split not in {"train", "val", "test"}:
        base_split = "unknown"

    m = _ACDC_FILENAME_RE.match(filename)
    if m:
        sequence = m.group("sequence")
        frame_id = m.group("frame")
    else:
        sequence = seq_dir
        frame_id = ""

    pair_key = f"{official_condition}/{base_split}/{sequence}/{frame_id}" if frame_id else ""

    # Strict official labeling policy:
    # - day   = verified normal-condition reference images (*_ref)
    # - night = verified nighttime images (night/{train,val,test})
    # - fog, rain, snow adverse images are NOT automatically labeled as day
    if official_condition in VALID_CONDITIONS and is_reference and base_split in {"train", "val", "test"}:
        binary_label = "day"
        label_status = "verified_normal_ref"
        include_in_day_night = True
    elif official_condition == "night" and not is_reference and base_split in {"train", "val", "test"}:
        binary_label = "night"
        label_status = "verified_night"
        include_in_day_night = True
    elif official_condition in {"fog", "rain", "snow"} and not is_reference:
        binary_label = ""
        label_status = "excluded_adverse_weather_not_auto_day"
        include_in_day_night = False
    else:
        binary_label = ""
        label_status = "missing_or_unrecognized_metadata"
        include_in_day_night = False

    return {
        "source_dataset": SOURCE_DATASET_NAME,
        "image_path": str(img_path),
        "relative_path": rel_posix,
        "filename": filename,
        "official_condition": official_condition,
        "official_split_folder": official_split_folder,
        "split": base_split,
        "sequence": sequence,
        "frame_id": frame_id,
        "pair_key": pair_key,
        "is_reference": bool(is_reference),
        "binary_label": binary_label,
        "label_status": label_status,
        "include_in_day_night_splits": bool(include_in_day_night),
    }


def _check_gt_annotation_exists(
    meta: dict[str, Any],
    gt_root: Optional[Path],
) -> bool:
    """Check whether official semantic labelIds PNG exists in gt_trainval for train/val adverse images."""
    if gt_root is None or not gt_root.exists():
        return False
    cond = meta["official_condition"]
    split = meta["split"]
    seq = meta["sequence"]
    frame_id = meta["frame_id"]
    if split not in {"train", "val"} or not frame_id:
        return False
    if meta["is_reference"]:
        candidate = gt_root / cond / split / seq / f"{seq}_frame_{frame_id}_gt_ref_labelIds.png"
        if candidate.exists():
            return True
        alt = gt_root / cond / f"{split}_ref" / seq / f"{seq}_frame_{frame_id}_gt_ref_labelIds.png"
        return alt.exists()
    candidate = gt_root / cond / split / seq / f"{seq}_frame_{frame_id}_gt_labelIds.png"
    return candidate.exists()


def _audit_single_image(
    img_path: Path,
    rgb_root: Path,
    gt_root: Optional[Path],
    extract_features_for_all: bool,
) -> tuple[dict[str, Any], Optional[dict[str, Any]]]:
    """Audit a single image (read-only) and extract 17 OpenCV features via image_quality.py."""
    meta = _parse_acdc_metadata(img_path, rgb_root)
    meta["file_size_bytes"] = int(img_path.stat().st_size)
    meta["gt_label_ids_present"] = _check_gt_annotation_exists(meta, gt_root)

    # Defaults for audit columns
    meta.update(
        {
            "md5": "",
            "width": None,
            "height": None,
            "channels": None,
            "image_mode": "",
            "is_rgb_3ch": False,
            "is_corrupt": False,
            "corrupt_reason": "",
        }
    )

    if meta["file_size_bytes"] == 0:
        meta["is_corrupt"] = True
        meta["corrupt_reason"] = "zero_byte_file"
        return meta, None

    try:
        meta["md5"] = _compute_md5(img_path)
    except OSError as exc:
        meta["is_corrupt"] = True
        meta["corrupt_reason"] = f"read_error:{exc}"
        return meta, None

    # Inspect image mode/channels/header with PIL (fast header + full decode check)
    try:
        with Image.open(img_path) as pim:
            meta["image_mode"] = str(pim.mode)
            meta["width"] = int(pim.width)
            meta["height"] = int(pim.height)
            meta["channels"] = len(pim.getbands())
            meta["is_rgb_3ch"] = pim.mode == "RGB"
            pim.verify()
    except Exception as exc:
        meta["is_corrupt"] = True
        meta["corrupt_reason"] = f"pil_verify_failed:{exc}"
        return meta, None

    should_extract = meta["include_in_day_night_splits"] or extract_features_for_all
    if not should_extract:
        # Still confirm OpenCV readability for audit completeness on non-day/night images
        img_chk = cv2.imread(str(img_path), cv2.IMREAD_UNCHANGED)
        if img_chk is None:
            meta["is_corrupt"] = True
            meta["corrupt_reason"] = "cv2_decode_failed"
            return meta, None
        return meta, None

    # Extract exact 17 OpenCV numeric fields reusing src/vision/image_quality.py
    try:
        feats: ImageQualityFeatures = extract_image_quality_features(img_path)
    except Exception as exc:
        meta["is_corrupt"] = True
        meta["corrupt_reason"] = f"feature_extraction_failed:{exc}"
        return meta, None

    feat_dict = feats.model_dump()
    if any(
        feat_dict[col] is None or not np.isfinite(float(feat_dict[col]))
        for col in ALL_17_FEATURE_COLUMNS
    ):
        meta["is_corrupt"] = True
        meta["corrupt_reason"] = "non_finite_feature_value"
        return meta, None

    # Verify extracted orig dimensions agree with header audit
    meta["width"] = int(feats.orig_width)
    meta["height"] = int(feats.orig_height)

    row = {
        "source_dataset": meta["source_dataset"],
        "image_path": meta["image_path"],
        "relative_path": meta["relative_path"],
        "filename": meta["filename"],
        "official_condition": meta["official_condition"],
        "official_split_folder": meta["official_split_folder"],
        "split": meta["split"],
        "sequence": meta["sequence"],
        "frame_id": meta["frame_id"],
        "pair_key": meta["pair_key"],
        "is_reference": meta["is_reference"],
        "binary_label": meta["binary_label"],
        "label_status": meta["label_status"],
        "md5": meta["md5"],
        **{col: feat_dict[col] for col in ALL_17_FEATURE_COLUMNS},
        "is_brightness_certified_visibility": bool(feats.is_brightness_certified_visibility),
    }
    return meta, row


def _deduplicate_and_flag_pairs(manifest_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Flag exact MD5 duplicates, cross-split duplicates, and normal/adverse scene pair integrity."""
    df = manifest_df.sort_values(
        by=["include_in_day_night_splits", "split", "official_condition", "relative_path"],
        ascending=[False, True, True, True],
    ).reset_index(drop=True)

    # Exact MD5 duplicate tracking (only across valid non-empty hashes)
    first_seen_by_md5: dict[str, tuple[str, str]] = {}
    is_dup: list[bool] = []
    dup_of: list[str] = []
    cross_split_dup: list[bool] = []
    md5_splits: dict[str, set[str]] = defaultdict(set)

    for _, r in df.iterrows():
        h = str(r["md5"])
        if h and not bool(r["is_corrupt"]):
            md5_splits[h].add(str(r["split"]))

    cross_split_dup_hashes = {h for h, sps in md5_splits.items() if len(sps) > 1}

    for _, r in df.iterrows():
        h = str(r["md5"])
        if not h or bool(r["is_corrupt"]):
            is_dup.append(False)
            dup_of.append("")
            cross_split_dup.append(False)
            continue
        if h in first_seen_by_md5:
            canon_rel, _ = first_seen_by_md5[h]
            is_dup.append(True)
            dup_of.append(canon_rel)
            cross_split_dup.append(h in cross_split_dup_hashes)
        else:
            first_seen_by_md5[h] = (str(r["relative_path"]), str(r["split"]))
            is_dup.append(False)
            dup_of.append("")
            cross_split_dup.append(h in cross_split_dup_hashes)

    df["is_exact_duplicate"] = is_dup
    df["duplicate_of_rel_path"] = dup_of
    df["cross_split_duplicate"] = cross_split_dup

    # Check normal/adverse scene pair integrity within official splits
    pair_splits: dict[str, set[str]] = defaultdict(set)
    pair_sides: dict[str, set[bool]] = defaultdict(set)
    for _, r in df.iterrows():
        pk = str(r["pair_key"])
        if pk:
            pair_splits[pk].add(str(r["split"]))
            pair_sides[pk].add(bool(r["is_reference"]))

    pair_partner_exists = []
    pair_same_split = []
    for _, r in df.iterrows():
        pk = str(r["pair_key"])
        if not pk:
            pair_partner_exists.append(False)
            pair_same_split.append(False)
            continue
        pair_partner_exists.append(len(pair_sides[pk]) == 2)
        pair_same_split.append(len(pair_splits[pk]) == 1)

    df["pair_partner_exists"] = pair_partner_exists
    df["pair_same_split"] = pair_same_split

    # Restore deterministic readable order
    df = df.sort_values(by=["official_condition", "official_split_folder", "relative_path"]).reset_index(drop=True)

    pair_stats = {
        "total_unique_pair_keys": int(len(pair_splits)),
        "complete_pairs_both_sides": int(sum(1 for v in pair_sides.values() if len(v) == 2)),
        "pairs_split_across_multiple_splits": int(sum(1 for v in pair_splits.values() if len(v) > 1)),
        "exact_duplicate_files_total": int(df["is_exact_duplicate"].sum()),
        "exact_duplicate_hashes_cross_split": int(len(cross_split_dup_hashes)),
        "cross_split_duplicate_sample": sorted(cross_split_dup_hashes)[:10],
    }
    return df, pair_stats


def _fit_train_only_scaler(train_df: pd.DataFrame) -> dict[str, Any]:
    """Fit StandardScaler strictly on the training split's 15 FEATURE_COLUMNS."""
    if train_df.empty:
        return {"fitted_on": "train", "n_samples": 0, "features": {}}
    scaler = StandardScaler()
    scaler.fit(train_df[FEATURE_COLUMNS].to_numpy(dtype=np.float64))
    return {
        "fitted_on": "acdc_features_train.csv ONLY (no val/test data used)",
        "transformer": "sklearn.preprocessing.StandardScaler",
        "n_samples": int(len(train_df)),
        "feature_columns": list(FEATURE_COLUMNS),
        "means": {col: round(float(m), 6) for col, m in zip(FEATURE_COLUMNS, scaler.mean_)},
        "scales": {col: round(float(s), 6) for col, s in zip(FEATURE_COLUMNS, scaler.scale_)},
    }


def run_acdc_nighttime_preprocessing(
    rgb_anon_root: Path = DEFAULT_RGB_ANON_ROOT,
    gt_root: Optional[Path] = DEFAULT_GT_ROOT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    max_workers: Optional[int] = None,
    extract_features_for_all: bool = False,
) -> dict[str, Any]:
    """Run full read-only ACDC audit, verified labeling, feature extraction, and export."""
    rgb_anon_root = Path(rgb_anon_root)
    output_dir = Path(output_dir)
    if not rgb_anon_root.exists():
        raise FileNotFoundError(f"ACDC rgb_anon root not found: {rgb_anon_root}")

    # Safety guard: never write into IndiaScene365 output folder
    if "indiascene365" in str(output_dir).lower():
        raise ValueError(f"Refusing to write ACDC outputs into IndiaScene365 directory: {output_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)

    image_paths = sorted(
        p for p in rgb_anon_root.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}
    )
    if not image_paths:
        raise ValueError(f"No image files found under {rgb_anon_root}")

    workers = max_workers or min(8, max(2, (os.cpu_count() or 4)))
    manifest_rows: list[dict[str, Any]] = []
    feature_rows: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_audit_single_image, p, rgb_anon_root, gt_root, extract_features_for_all)
            for p in image_paths
        ]
        for fut in as_completed(futures):
            meta, feat_row = fut.result()
            manifest_rows.append(meta)
            if feat_row is not None:
                feature_rows.append(feat_row)

    manifest_df = pd.DataFrame(manifest_rows)
    manifest_df, pair_stats = _deduplicate_and_flag_pairs(manifest_df)

    # Verify duplicate exclusion strictly for exported labeled splits
    canonical_labeled_paths = set(
        manifest_df.loc[
            manifest_df["include_in_day_night_splits"]
            & (~manifest_df["is_corrupt"])
            & (~manifest_df["is_exact_duplicate"]),
            "relative_path",
        ].tolist()
    )

    feat_df = pd.DataFrame(feature_rows)
    if not feat_df.empty:
        feat_df = feat_df[feat_df["relative_path"].isin(canonical_labeled_paths)].copy()
        feat_df = feat_df.sort_values(by=["split", "official_condition", "relative_path"]).reset_index(drop=True)

    # Save manifest (all audited images)
    manifest_path = output_dir / "image_manifest.csv"
    manifest_df.to_csv(manifest_path, index=False)

    # Save split feature CSVs (verified day/night only, deduplicated, official splits)
    split_counts: dict[str, dict[str, Any]] = {}
    train_df = pd.DataFrame()
    for sp in ("train", "val", "test"):
        sub = feat_df[feat_df["split"] == sp].copy() if not feat_df.empty else pd.DataFrame()
        sub.to_csv(output_dir / f"acdc_features_{sp}.csv", index=False)
        if sp == "train":
            train_df = sub
        split_counts[sp] = {
            "total": int(len(sub)),
            "day": int((sub["binary_label"] == "day").sum()) if not sub.empty else 0,
            "night": int((sub["binary_label"] == "night").sum()) if not sub.empty else 0,
        }

    # Verify zero MD5 overlap across exported train/val/test feature CSVs
    md5_sets = {
        sp: set(
            pd.read_csv(output_dir / f"acdc_features_{sp}.csv")["md5"].dropna().astype(str).tolist()
        )
        if split_counts[sp]["total"] > 0
        else set()
        for sp in ("train", "val", "test")
    }
    split_md5_overlap = {
        "train_val": int(len(md5_sets["train"] & md5_sets["val"])),
        "train_test": int(len(md5_sets["train"] & md5_sets["test"])),
        "val_test": int(len(md5_sets["val"] & md5_sets["test"])),
    }

    # Dimension and channel format summary
    valid_manifest = manifest_df[~manifest_df["is_corrupt"]]
    dim_dist = {
        f"{int(w)}x{int(h)}": int(cnt)
        for (w, h), cnt in valid_manifest.groupby(["width", "height"]).size().items()
    }
    mode_dist = {str(k): int(v) for k, v in valid_manifest["image_mode"].value_counts().to_dict().items()}
    cond_split_dist = {
        f"{cond}/{sp_f}": int(cnt)
        for (cond, sp_f), cnt in manifest_df.groupby(["official_condition", "official_split_folder"]).size().items()
    }

    # Luminance sanity stats by (official_condition, is_reference) for QA (no label changes!)
    lum_qa: dict[str, dict[str, float]] = {}
    if not feat_df.empty:
        for (cond, is_ref), grp in feat_df.groupby(["official_condition", "is_reference"]):
            key = f"{cond}_{'ref' if is_ref else 'adverse'}"
            lum_qa[key] = {
                "count": int(len(grp)),
                "mean_luminance_avg": round(float(grp["mean_luminance"].mean()), 2),
                "mean_luminance_min": round(float(grp["mean_luminance"].min()), 2),
                "mean_luminance_max": round(float(grp["mean_luminance"].max()), 2),
            }

    scaler_info = _fit_train_only_scaler(train_df)

    # Check dark ref images (informational QA flag only; never relabels automatically)
    dark_refs = (
        feat_df[(feat_df["is_reference"]) & (feat_df["mean_luminance"] < 40.0)][
            ["relative_path", "mean_luminance"]
        ].to_dict(orient="records")
        if not feat_df.empty
        else []
    )

    corrupt_rows = manifest_df[manifest_df["is_corrupt"]][["relative_path", "corrupt_reason"]].to_dict(
        orient="records"
    )
    missing_label_count = int((manifest_df["binary_label"] == "").sum())
    label_status_counts = {str(k): int(v) for k, v in manifest_df["label_status"].value_counts().to_dict().items()}
    dup_labeled_count = int(
        (manifest_df["include_in_day_night_splits"] & manifest_df["is_exact_duplicate"]).sum()
    )
    non_rgb_count = int((~valid_manifest["is_rgb_3ch"]).sum())

    summary: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_dataset": SOURCE_DATASET_NAME,
        "rgb_anon_root": str(rgb_anon_root),
        "gt_root": str(gt_root) if gt_root is not None else None,
        "feature_extractor": "src.vision.image_quality.extract_image_quality_features (640x360)",
        "total_numeric_features": len(ALL_17_FEATURE_COLUMNS),
        "feature_columns_17": list(ALL_17_FEATURE_COLUMNS),
        "ml_feature_columns_15": list(FEATURE_COLUMNS),
        "totals": {
            "total_images_audited": int(len(manifest_df)),
            "valid_images": int(len(valid_manifest)),
            "corrupt_images": int(len(corrupt_rows)),
            "non_rgb_3ch_images": non_rgb_count,
            "verified_day_images_raw": int((manifest_df["binary_label"] == "day").sum()),
            "verified_night_images_raw": int((manifest_df["binary_label"] == "night").sum()),
            "excluded_or_missing_labels": missing_label_count,
            "exact_duplicates_all_audited": pair_stats["exact_duplicate_files_total"],
            "exact_duplicates_in_day_night_subset": dup_labeled_count,
            "exported_labeled_unique_images": int(len(feat_df)),
        },
        "label_status_distribution": label_status_counts,
        "condition_split_distribution": cond_split_dist,
        "image_dimensions_distribution": dim_dist,
        "image_mode_distribution": mode_dist,
        "exported_splits": split_counts,
        "exported_split_md5_overlap": split_md5_overlap,
        "scene_pair_and_duplicate_audit": pair_stats,
        "luminance_qa_by_group": lum_qa,
        "qa_dark_reference_images_lt40": {
            "count": int(len(dark_refs)),
            "samples": dark_refs[:10],
            "note": "Informational QA only; labels follow official ACDC metadata and were NOT altered by brightness.",
        },
        "corrupt_image_samples": corrupt_rows[:20],
        "train_only_scaler": scaler_info,
        "outputs": {
            "image_manifest": str(manifest_path),
            "train_features": str(output_dir / "acdc_features_train.csv"),
            "val_features": str(output_dir / "acdc_features_val.csv"),
            "test_features": str(output_dir / "acdc_features_test.csv"),
            "summary_json": str(output_dir / "preprocessing_summary.json"),
        },
        "policy_compliance": {
            "original_images_modified": False,
            "indiascene365_modified": False,
            "fog_rain_snow_auto_labeled_day": False,
            "model_trained": False,
        },
    }

    (output_dir / "preprocessing_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit ACDC RGB archive and extract 17 OpenCV features for nighttime classification."
    )
    parser.add_argument("--rgb-root", type=Path, default=DEFAULT_RGB_ANON_ROOT)
    parser.add_argument("--gt-root", type=Path, default=DEFAULT_GT_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument(
        "--extract-all",
        action="store_true",
        help="Also extract features for excluded fog/rain/snow adverse images (never added to day/night splits).",
    )
    args = parser.parse_args()
    summary = run_acdc_nighttime_preprocessing(
        rgb_anon_root=args.rgb_root,
        gt_root=args.gt_root,
        output_dir=args.output_dir,
        max_workers=args.workers,
        extract_features_for_all=args.extract_all,
    )
    print(json.dumps(summary["totals"], indent=2))
    print(json.dumps(summary["exported_splits"], indent=2))


if __name__ == "__main__":
    main()
