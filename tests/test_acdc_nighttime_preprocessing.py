"""Unit and output-integrity tests for ACDC nighttime classification preprocessing."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from src.vision.image_quality import FEATURE_COLUMNS
from src.vision.preprocess_acdc_nighttime import (
    ALL_17_FEATURE_COLUMNS,
    DEFAULT_OUTPUT_DIR,
    run_acdc_nighttime_preprocessing,
)


def test_outputs_exist_and_manifest_policy_holds() -> None:
    out_dir = DEFAULT_OUTPUT_DIR
    expected_files = [
        "image_manifest.csv",
        "acdc_features_train.csv",
        "acdc_features_val.csv",
        "acdc_features_test.csv",
        "preprocessing_summary.json",
    ]
    for fn in expected_files:
        assert (out_dir / fn).exists(), f"Missing expected output: {out_dir / fn}"

    manifest = pd.read_csv(out_dir / "image_manifest.csv", keep_default_na=False)
    assert len(manifest) == 8012
    assert manifest["relative_path"].nunique() == 8012

    # Verify fog, rain, snow adverse (non-ref) images are NEVER auto-classified as day
    adverse_weather = manifest[
        manifest["official_condition"].isin(["fog", "rain", "snow"]) & (~manifest["is_reference"])
    ]
    assert len(adverse_weather) == 3000
    assert (adverse_weather["binary_label"] == "").all()
    assert (~adverse_weather["include_in_day_night_splits"]).all()

    # Verify night labels come exclusively from night non-ref folders
    night_rows = manifest[manifest["binary_label"] == "night"]
    assert len(night_rows) == 1006
    assert (night_rows["official_condition"] == "night").all()
    assert (~night_rows["is_reference"]).all()

    # Verify day labels come exclusively from verified *_ref normal-condition folders
    day_rows = manifest[manifest["binary_label"] == "day"]
    assert len(day_rows) == 4006
    assert day_rows["is_reference"].all()

    # Every complete normal/adverse pair stays within its official geographical split
    complete_pairs = manifest[manifest["pair_partner_exists"]]
    assert len(complete_pairs) == 8012
    assert complete_pairs["pair_same_split"].all()

    # Verify spot-checked image paths exist on disk
    sample_paths = manifest["image_path"].iloc[::500].tolist()
    assert all(Path(p).exists() for p in sample_paths)


def test_feature_splits_schema_no_leakage_and_scaler_train_only() -> None:
    out_dir = DEFAULT_OUTPUT_DIR
    summary = json.loads((out_dir / "preprocessing_summary.json").read_text(encoding="utf-8"))

    splits = {sp: pd.read_csv(out_dir / f"acdc_features_{sp}.csv") for sp in ("train", "val", "test")}
    md5_sets = {}
    for sp, df in splits.items():
        assert len(df) > 0
        assert (df["split"] == sp).all()
        assert set(df["binary_label"].unique()) == {"day", "night"}
        assert all(col in df.columns for col in ALL_17_FEATURE_COLUMNS)
        assert not df[list(ALL_17_FEATURE_COLUMNS)].isna().any().any()
        assert np.isfinite(df[list(ALL_17_FEATURE_COLUMNS)].to_numpy(dtype=np.float64)).all()
        assert (~df["is_brightness_certified_visibility"]).all()
        assert df["md5"].nunique() == len(df)
        md5_sets[sp] = set(df["md5"].astype(str))

    # Zero MD5 overlap across train / val / test
    assert len(md5_sets["train"] & md5_sets["val"]) == 0
    assert len(md5_sets["train"] & md5_sets["test"]) == 0
    assert len(md5_sets["val"] & md5_sets["test"]) == 0

    # Verify scaler was fit strictly on training data only
    scaler_info = summary["train_only_scaler"]
    train_df = splits["train"]
    assert scaler_info["n_samples"] == len(train_df)
    for col in FEATURE_COLUMNS:
        expected_mean = float(train_df[col].mean())
        assert scaler_info["means"][col] == pytest.approx(expected_mean, abs=1e-4)

    policy = summary["policy_compliance"]
    assert policy["original_images_modified"] is False
    assert policy["indiascene365_modified"] is False
    assert policy["fog_rain_snow_auto_labeled_day"] is False
    assert policy["model_trained"] is False


def test_synthetic_corrupt_duplicate_and_labeling_rules(tmp_path: Path) -> None:
    rgb_root = tmp_path / "rgb_anon"
    out_dir = tmp_path / "out"

    def _write_png(rel: str, img: np.ndarray) -> Path:
        p = rgb_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        ok, buf = cv2.imencode(".png", img)
        assert ok
        p.write_bytes(buf.tobytes())
        return p

    img_day = np.full((64, 96, 3), 180, dtype=np.uint8)
    img_night = np.full((64, 96, 3), 25, dtype=np.uint8)
    img_fog = np.full((64, 96, 3), 140, dtype=np.uint8)

    _write_png("night/train/SEQ1/SEQ1_frame_000001_rgb_anon.png", img_night)
    _write_png("night/train_ref/SEQ1/SEQ1_frame_000001_rgb_ref_anon.png", img_day)
    # Cross-split exact duplicate of night/train image in night/val
    _write_png("night/val/SEQ2/SEQ2_frame_000002_rgb_anon.png", img_night)
    _write_png("night/val_ref/SEQ2/SEQ2_frame_000002_rgb_ref_anon.png", img_day + 5)
    # Adverse fog image must NOT be labeled as day
    _write_png("fog/train/SEQ3/SEQ3_frame_000003_rgb_anon.png", img_fog)
    # Corrupt image
    corrupt_path = rgb_root / "night/test/SEQ4/SEQ4_frame_000004_rgb_anon.png"
    corrupt_path.parent.mkdir(parents=True, exist_ok=True)
    corrupt_path.write_bytes(b"not-a-valid-png")

    summary = run_acdc_nighttime_preprocessing(
        rgb_anon_root=rgb_root,
        gt_root=None,
        output_dir=out_dir,
        max_workers=2,
    )
    assert summary["totals"]["total_images_audited"] == 6
    assert summary["totals"]["corrupt_images"] == 1
    assert summary["totals"]["exact_duplicates_all_audited"] == 1
    assert summary["scene_pair_and_duplicate_audit"]["exact_duplicate_hashes_cross_split"] == 1
    assert summary["totals"]["excluded_or_missing_labels"] == 1

    # Duplicate excluded from val split so train/val have 0 MD5 overlap
    assert summary["exported_split_md5_overlap"]["train_val"] == 0
    assert summary["exported_splits"]["train"]["total"] == 2
    assert summary["exported_splits"]["val"]["total"] == 1
