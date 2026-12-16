"""Pytest verification suite for SafeWay Twin preprocessed datasets and leak-free splits."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

PROCESSED_ROOT = Path(r"c:\Users\Sriram.S\SafeWay Twin\data\processed")


def test_bharatpothole_no_leakage_and_valid_yolo():
    bp_dir = PROCESSED_ROOT / "bharatpothole_yolo"
    manifest = pd.read_csv(bp_dir / "bharatpothole_manifest.csv")
    assert set(manifest["split"].unique()) == {"train", "val", "test"}

    # Zero video session overlap and zero MD5 overlap across splits
    sessions = {sp: set(manifest.loc[manifest["split"] == sp, "video_session_id"]) for sp in ("train", "val", "test")}
    assert len(sessions["train"] & sessions["val"]) == 0
    assert len(sessions["train"] & sessions["test"]) == 0
    assert len(sessions["val"] & sessions["test"]) == 0

    md5s = {sp: set(manifest.loc[manifest["split"] == sp, "md5"]) for sp in ("train", "val", "test")}
    assert len(md5s["train"] & md5s["val"]) == 0
    assert len(md5s["train"] & md5s["test"]) == 0
    assert len(md5s["val"] & md5s["test"]) == 0

    # Verify every materialized label file is strict 5-column YOLO format in [0, 1]
    for sp in ("train", "val", "test"):
        imgs = sorted(os.listdir(bp_dir / sp / "images"))
        lbls = sorted(os.listdir(bp_dir / sp / "labels"))
        assert len(imgs) == len(lbls) > 0
        for lfn in lbls:
            txt = (bp_dir / sp / "labels" / lfn).read_text(encoding="utf-8").strip()
            if not txt:
                continue
            for line in txt.splitlines():
                parts = line.split()
                assert len(parts) == 5, f"Expected 5 tokens in {sp}/{lfn}, got {len(parts)}"
                xc, yc, w, h = [float(v) for v in parts[1:]]
                assert 0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0
                assert 0.0 < w <= 1.0 and 0.0 < h <= 1.0


def test_indiascene365_dedup_and_features():
    is_dir = PROCESSED_ROOT / "indiascene365_weather"
    full = pd.read_csv(is_dir / "visibility_features_full.csv")
    assert full["md5"].nunique() == len(full)
    assert set(full["split"].unique()) == {"train", "val", "test"}
    assert set(full["weather_class"].unique()) == {"day_clear", "rainy", "foggy"}

    for sp in ("train", "val", "test"):
        df_sp = pd.read_csv(is_dir / f"visibility_features_{sp}.csv")
        assert len(df_sp) > 0
        assert not df_sp.isna().any().any()
        assert ((df_sp["low_visibility_index"] >= 0.0) & (df_sp["low_visibility_index"] <= 1.0)).all()


def test_road_safety_passport_no_district_leakage():
    rp_dir = PROCESSED_ROOT / "road_safety_passport"
    tr = pd.read_parquet(rp_dir / "tn_road_safety_passport_train.parquet")
    va = pd.read_parquet(rp_dir / "tn_road_safety_passport_val.parquet")
    te = pd.read_parquet(rp_dir / "tn_road_safety_passport_test.parquet")

    d_tr = set(tr["district_id"].unique())
    d_va = set(va["district_id"].unique())
    d_te = set(te["district_id"].unique())
    assert len(d_tr & d_va) == 0
    assert len(d_tr & d_te) == 0
    assert len(d_va & d_te) == 0

    for df in (tr, va, te):
        assert len(df) > 0
        assert (df["length_m"] > 0).all()
        assert ((df["advisory_speed_kmph"] >= 15.0) & (df["advisory_speed_kmph"] <= 100.0)).all()
        assert ((df["passport_risk_score"] >= 0.0) & (df["passport_risk_score"] <= 100.0)).all()
        assert not df["recommended_intervention"].isna().any()


def test_morth_priors_clean():
    priors = json.loads((PROCESSED_ROOT / "morth" / "morth_risk_priors.json").read_text(encoding="utf-8"))
    assert priors["national_2024"]["total_accidents"] == 487707
    assert priors["national_2024"]["total_fatalities"] == 177175
    assert priors["national_2024"]["overspeeding_fatality_share_pct"] > 70.0
    assert priors["tamil_nadu_2024"]["accidents_2024"] == 67526
