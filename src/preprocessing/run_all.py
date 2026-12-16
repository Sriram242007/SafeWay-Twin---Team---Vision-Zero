"""Run the complete SafeWay Twin preprocessing, feature engineering, and splitting pipeline."""

from __future__ import annotations

import json
import time

from .audit_sources import run_audit
from .config import PROCESSED_ROOT
from .preprocess_bharatpothole import run_bharatpothole_preprocessing
from .preprocess_geospatial_passport import run_geospatial_passport_preprocessing
from .preprocess_indiascene365 import run_indiascene365_preprocessing
from .preprocess_morth import run_morth_preprocessing


def main() -> None:
    t0 = time.time()
    PROCESSED_ROOT.mkdir(parents=True, exist_ok=True)

    print("[1/5] Auditing all raw datasets...")
    audit = run_audit()

    print("[2/5] Preprocessing MoRTH 2024 accident & violation priors...")
    morth = run_morth_preprocessing()

    print("[3/5] Preprocessing BharatPotHole (polygon->bbox, dedup, video-session grouped splits)...")
    bharatpothole = run_bharatpothole_preprocessing()

    print("[4/5] Preprocessing IndiaScene365 (MD5 dedup, OpenCV visibility features, stratified splits)...")
    indiascene365 = run_indiascene365_preprocessing()

    print("[5/5] Preprocessing PMGSY TN + HeiGIT + HOTOSM (Road Safety Passport + district-grouped splits)...")
    passport = run_geospatial_passport_preprocessing()

    summary = {
        "elapsed_seconds": round(time.time() - t0, 2),
        "audit": audit,
        "morth_priors": morth,
        "bharatpothole": bharatpothole,
        "indiascene365": indiascene365,
        "road_safety_passport": passport,
    }
    out_file = PROCESSED_ROOT / "pipeline_summary.json"
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Done in {summary['elapsed_seconds']}s -> {out_file}")


if __name__ == "__main__":
    main()
