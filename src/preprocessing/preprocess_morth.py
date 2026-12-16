"""Preprocess MoRTH 2024 Indian road accident CSV datasets into tidy tables & risk priors."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .config import MORTH_DIR, PROCESSED_ROOT


def _parse_indian_number(val) -> float:
    """Convert Indian comma-formatted numbers (e.g. '1,77,175') or 'NA' to float."""
    if pd.isna(val):
        return np.nan
    s = str(val).strip().replace(",", "")
    if not s or s.upper() == "NA":
        return np.nan
    return float(s)


def _clean_interleaved_share_table(df: pd.DataFrame, entity_col: str) -> pd.DataFrame:
    """Merge interleaved '% share' rows into explicit *_share_pct columns on the parent row."""
    df = df.copy()
    df.columns = [c.strip().lstrip("\ufeff") for c in df.columns]
    records = []
    i = 0
    while i < len(df):
        row = df.iloc[i]
        label = str(row[entity_col]).strip()
        if label.lower().startswith("% share") or label.lower().startswith("share in"):
            i += 1
            continue
        rec = {entity_col: label}
        for col in df.columns[1:]:
            rec[col] = _parse_indian_number(row[col])
        # Look ahead for share row
        if i + 1 < len(df):
            next_label = str(df.iloc[i + 1][entity_col]).strip().lower()
            if next_label.startswith("% share") or next_label.startswith("share in"):
                share_row = df.iloc[i + 1]
                for col in df.columns[1:]:
                    v = _parse_indian_number(share_row[col])
                    if not np.isnan(v):
                        rec[f"{col}__share_pct"] = v
                i += 2
                records.append(rec)
                continue
        records.append(rec)
        i += 1
    return pd.DataFrame(records)


def _clean_state_table(path: Path, metric_prefix: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean state-level MoRTH accidents or fatalities table; separate Total row."""
    df = pd.read_csv(path, encoding="utf-8-sig")
    df.columns = [re.sub(r"\s+", " ", c.strip()) for c in df.columns]
    df = df.dropna(subset=["State"]).copy()
    df["State"] = df["State"].astype(str).str.strip()
    df = df[~df["State"].str.startswith("#")].copy()

    # Clean annotation symbol like 'J & K #' -> 'Jammu & Kashmir'
    df["State"] = df["State"].str.replace(r"\s*#\s*$", "", regex=True).replace({"J & K": "Jammu & Kashmir"})

    for col in df.columns:
        if col not in ("Sl No", "State"):
            df[col] = df[col].apply(_parse_indian_number)

    is_total = df["Sl No"].astype(str).str.strip().str.lower() == "total"
    totals = df[is_total].drop(columns=["Sl No"]).reset_index(drop=True)
    states = df[~is_total].copy().reset_index(drop=True)
    states["Sl No"] = states["Sl No"].astype(int)
    return states, totals


def run_morth_preprocessing() -> dict:
    out_dir = PROCESSED_ROOT / "morth"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. State fatalities & state accidents
    st_fat, tot_fat = _clean_state_table(MORTH_DIR / "road-accidents-2024-states-fatalities.csv", "fatalities")
    st_acc, tot_acc = _clean_state_table(MORTH_DIR / "road-accidents-2024-states-road-accidents.csv", "accidents")

    # Merge state accidents + fatalities for 2024 state risk profile
    st_merged = pd.merge(
        st_acc[["State", "2020 Accidents", "2021 Accidents", "2022 Accidents", "2023 Accidents", "2024 Accidents", "% change from 2023 to 2024", "2024 Ranking"]].rename(
            columns={"% change from 2023 to 2024": "accidents_pct_change_2023_2024", "2024 Ranking": "accidents_rank_2024"}
        ),
        st_fat[["State", "2020 Killed", "2021 Killed", "2022 Killed", "2023 Killed", "2024 Killed", "% change from 2023 to 2024", "2024 Ranking"]].rename(
            columns={"% change from 2023 to 2024": "fatalities_pct_change_2023_2024", "2024 Ranking": "fatalities_rank_2024"}
        ),
        on="State",
        how="outer",
    )
    st_merged["fatality_rate_per_100_accidents_2024"] = (
        (st_merged["2024 Killed"] / st_merged["2024 Accidents"].replace(0, np.nan)) * 100.0
    ).round(2)

    st_fat.to_csv(out_dir / "state_fatalities_2020_2024.csv", index=False)
    st_acc.to_csv(out_dir / "state_accidents_2020_2024.csv", index=False)
    st_merged.to_csv(out_dir / "state_risk_profile_2020_2024.csv", index=False)

    # 2. Violation priors (note: excluding duplicate 'road-accidents-2024-type-of-violation (1).csv')
    df_viol = pd.read_csv(MORTH_DIR / "road-accidents-2024-type-of-violation.csv", encoding="utf-8-sig")
    viol_clean = _clean_interleaved_share_table(df_viol, "Category")
    viol_clean.to_csv(out_dir / "violation_priors_2023_2024.csv", index=False)

    # 3. Collision type priors
    df_coll = pd.read_csv(MORTH_DIR / "road-accidents-2024-type-of-collision.csv", encoding="utf-8-sig")
    coll_clean = _clean_interleaved_share_table(df_coll, "Type of collision")
    coll_clean.to_csv(out_dir / "collision_priors_2023_2024.csv", index=False)

    # 4. Road user fatalities
    df_ru = pd.read_csv(MORTH_DIR / "road-accidents-2024-fatality-road-user.csv", encoding="utf-8-sig")
    ru_clean = _clean_interleaved_share_table(df_ru, "Road-user category")
    ru_clean.to_csv(out_dir / "road_user_fatality_priors.csv", index=False)

    # 5. Victim vs Crime vehicle matrix
    df_vc = pd.read_csv(MORTH_DIR / "road-accidents-2024-victims-crime-vehicle.csv", encoding="utf-8-sig")
    df_vc.columns = [c.strip().lstrip("\ufeff") for c in df_vc.columns]
    first_col = df_vc.columns[0]
    df_vc = df_vc[~df_vc[first_col].astype(str).str.startswith("Victim Vehicle")].copy()
    vc_clean = _clean_interleaved_share_table(df_vc.drop(columns=["<-- Crime Vehicle"], errors="ignore"), first_col)
    vc_clean = vc_clean.rename(columns={first_col: "Victim_Vehicle"})
    vc_clean.to_csv(out_dir / "victim_crime_vehicle_matrix_2024.csv", index=False)

    # Build SafeWay Twin Calibration Priors JSON
    tn_row = st_merged[st_merged["State"] == "Tamil Nadu"].iloc[0]
    overspeed_row = viol_clean[viol_clean["Category"] == "Over-speeding"].iloc[0]
    ped_row = ru_clean[ru_clean["Road-user category"] == "Pedestrian"].iloc[0]
    tw_row = ru_clean[ru_clean["Road-user category"] == "Two-wheelers"].iloc[0]
    cyc_row = ru_clean[ru_clean["Road-user category"] == "Bicycles"].iloc[0]

    priors = {
        "national_2024": {
            "total_accidents": int(tot_acc["2024 Accidents"].iloc[0]),
            "total_fatalities": int(tot_fat["2024 Killed"].iloc[0]),
            "overspeeding_accident_share_pct": float(overspeed_row["2024-Accidents__share_pct"]),
            "overspeeding_fatality_share_pct": float(overspeed_row["2024-Killed__share_pct"]),
            "vru_fatality_share_pct": round(
                float(ped_row["Persons killed 2024__share_pct"])
                + float(tw_row["Persons killed 2024__share_pct"])
                + float(cyc_row["Persons killed 2024__share_pct"]),
                2,
            ),
            "pedestrian_fatality_share_pct": float(ped_row["Persons killed 2024__share_pct"]),
            "two_wheeler_fatality_share_pct": float(tw_row["Persons killed 2024__share_pct"]),
        },
        "tamil_nadu_2024": {
            "accidents_2024": int(tn_row["2024 Accidents"]),
            "fatalities_2024": int(tn_row["2024 Killed"]),
            "fatality_rate_per_100_accidents": float(tn_row["fatality_rate_per_100_accidents_2024"]),
            "national_accident_share_pct": round(
                float(tn_row["2024 Accidents"]) / float(tot_acc["2024 Accidents"].iloc[0]) * 100.0, 2
            ),
            "national_fatality_share_pct": round(
                float(tn_row["2024 Killed"]) / float(tot_fat["2024 Killed"].iloc[0]) * 100.0, 2
            ),
        },
        "collision_shares_2024_pct": {
            row["Type of collision"]: float(row["2024-Accidents__share_pct"])
            for _, row in coll_clean.iterrows()
            if pd.notna(row.get("2024-Accidents__share_pct"))
        },
    }
    (out_dir / "morth_risk_priors.json").write_text(json.dumps(priors, indent=2), encoding="utf-8")
    return priors
