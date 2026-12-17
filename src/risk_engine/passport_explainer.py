"""Feature explanation, completeness, confidence, and risk-tier normalization helpers."""

from __future__ import annotations

import math
from typing import Any

from src.geospatial.geometry import RoadGeometry

from .passport_models import (
    ConfidenceLevel,
    ContributingFeature,
    DataCompletenessReport,
    InterventionRecommendation,
    RiskTier,
)

# Exact intervention codes verified in tn_road_safety_passport_full.parquet
INTERVENTION_CATALOG: dict[str, tuple[str, str]] = {
    "curve_chevron_signs_and_solar_studs": (
        "Curve Chevron Signs & Solar Studs",
        "Install curve chevron alignment signs and solar-powered road studs for sharp curves, hairpins, or large speed-geometry gaps.",
    ),
    "school_zone_rumble_strips_and_signage": (
        "School-Zone Rumble Strips & Signage",
        "Deploy transverse rumble strips, speed reduction markings, and school-zone warning signage near educational facilities.",
    ),
    "unpaved_surface_upgradation": (
        "Unpaved Surface Upgradation",
        "Prioritize carriageway paving/surface rehabilitation on higher-hierarchy unpaved segments.",
    ),
    "vru_shoulder_and_lighting_package": (
        "VRU Shoulder & Lighting Package",
        "Provide paved pedestrian/cyclist shoulders and street lighting along densely populated corridors.",
    ),
    "advisory_speed_delineators": (
        "Advisory Speed Delineators",
        "Add advisory speed plaques and edge/curve delineator posts to guide driver speed selection.",
    ),
    "routine_monitoring": (
        "Routine Monitoring",
        "Maintain periodic inspection and baseline monitoring; no immediate capital engineering trigger in static passport.",
    ),
}

# Tracked schema columns for data completeness assessment (excluding geometry, checked separately)
TRACKED_COMPLETENESS_FIELDS: tuple[str, ...] = (
    "ER_ID",
    "DRRP_ROAD_",
    "STATE_ID",
    "BLOCK_ID",
    "DISTRICT_I",
    "district_id",
    "RoadName",
    "RoadCatego",
    "RoadOwner",
    "length_m",
    "min_curve_radius_m",
    "design_speed_kmph",
    "advisory_speed_kmph",
    "speed_geometry_gap_kmph",
    "surface_clean",
    "osm_highway",
    "nearest_habitation_m",
    "pop_within_250m",
    "total_facilities_250m",
    "school_zone_flag",
    "passport_risk_score",
    "risk_tier",
    "recommended_intervention",
)

UNKNOWN_STRING_MARKERS = frozenset({"", "unknown", "unnamed_road", "unmatched", "na", "nan", "none"})


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and not val.strip():
        return True
    return False


def _is_unknown_marker(field_name: str, val: Any) -> bool:
    if _is_missing(val):
        return False
    if field_name == "district_id" and val == -1:
        return True
    if isinstance(val, str) and val.strip().lower() in UNKNOWN_STRING_MARKERS:
        return True
    return False


def normalize_existing_risk(
    raw_risk_score: Any,
    raw_risk_tier: Any,
    raw_is_high_or_critical: Any = None,
) -> tuple[float | None, RiskTier, bool, bool | None, str]:
    """Normalize existing score and tier without fabricating scores or classifying unknowns as safe."""
    score: float | None = None
    if not _is_missing(raw_risk_score):
        try:
            parsed = float(raw_risk_score)
            if not math.isnan(parsed) and not math.isinf(parsed):
                score = round(parsed, 2)
        except (TypeError, ValueError):
            score = None

    tier = RiskTier.UNKNOWN
    tier_known = False
    if not _is_missing(raw_risk_tier):
        candidate = str(raw_risk_tier).strip().lower()
        for member in (RiskTier.LOW, RiskTier.MEDIUM, RiskTier.HIGH, RiskTier.CRITICAL):
            if candidate == member.value:
                tier = member
                tier_known = True
                break

    if tier_known:
        is_high_or_crit: bool | None = tier in {RiskTier.HIGH, RiskTier.CRITICAL}
        if raw_is_high_or_critical is not None and not _is_missing(raw_is_high_or_critical):
            is_high_or_crit = bool(int(raw_is_high_or_critical))
        note = (
            f"Existing dataset classification: risk_tier='{tier.value}'"
            + (f", passport_risk_score={score:.2f}." if score is not None else ", passport_risk_score missing.")
        )
    else:
        is_high_or_crit = None
        note = (
            "Risk tier is missing or unrecognized; segment is marked 'unknown' "
            "and is NOT classified as safe."
        )

    return score, tier, tier_known, is_high_or_crit, note


def explain_intervention(raw_intervention: Any) -> InterventionRecommendation:
    """Format the existing intervention recommendation without inventing a replacement."""
    if _is_missing(raw_intervention) or _is_unknown_marker("recommended_intervention", raw_intervention):
        return InterventionRecommendation(
            code="unknown",
            title="Unknown / Missing Intervention",
            description="No existing intervention recommendation is available for this segment.",
            is_known=False,
        )

    code = str(raw_intervention).strip()
    if code in INTERVENTION_CATALOG:
        title, description = INTERVENTION_CATALOG[code]
        return InterventionRecommendation(
            code=code,
            title=title,
            description=description,
            is_known=True,
        )

    return InterventionRecommendation(
        code=code,
        title=code.replace("_", " ").title(),
        description=f"Existing dataset recommendation code '{code}'.",
        is_known=True,
    )


def _feature_missing(name: str, domain: str, unit: str | None = None) -> ContributingFeature:
    return ContributingFeature(
        feature_name=name,
        domain=domain,
        value=None,
        unit=unit,
        status="missing",
        impact_direction="unknown",
        explanation=f"{name} is missing; impact on safety cannot be treated as safe.",
    )


def _explain_speed_geometry(record: dict[str, Any]) -> list[ContributingFeature]:
    features: list[ContributingFeature] = []
    domain = "Speed-Geometry Intelligence"

    design = record.get("design_speed_kmph")
    advisory = record.get("advisory_speed_kmph")
    gap = record.get("speed_geometry_gap_kmph")
    ratio = record.get("speed_incompatibility_ratio")

    if _is_missing(design) or _is_missing(advisory) or _is_missing(gap):
        for col, unit in (
            ("design_speed_kmph", "km/h"),
            ("advisory_speed_kmph", "km/h"),
            ("speed_geometry_gap_kmph", "km/h"),
        ):
            val = record.get(col)
            if _is_missing(val):
                features.append(_feature_missing(col, domain, unit))
            else:
                features.append(
                    ContributingFeature(
                        feature_name=col,
                        domain=domain,
                        value=round(float(val), 2),
                        unit=unit,
                        status="observed",
                        impact_direction="neutral_or_baseline",
                        explanation=f"{col} is {float(val):.1f} {unit}.",
                    )
                )
        return features

    design_f = float(design)
    advisory_f = float(advisory)
    gap_f = float(gap)
    ratio_f = float(ratio) if not _is_missing(ratio) else None

    if gap_f >= 15.0:
        direction = "risk_increasing"
        desc = (
            f"Large speed-geometry gap of {gap_f:.1f} km/h "
            f"(category design speed {design_f:.1f} km/h vs curve advisory speed {advisory_f:.1f} km/h"
            + (f", incompatibility ratio {ratio_f:.2f}" if ratio_f is not None else "")
            + ")."
        )
    elif gap_f > 0.0:
        direction = "elevated_attention"
        desc = (
            f"Moderate speed-geometry gap of {gap_f:.1f} km/h "
            f"(design {design_f:.1f} km/h vs curve advisory {advisory_f:.1f} km/h)."
        )
    else:
        direction = "neutral_or_baseline"
        desc = (
            f"Curve advisory speed ({advisory_f:.1f} km/h) matches category design speed ({design_f:.1f} km/h)."
        )

    features.append(
        ContributingFeature(
            feature_name="speed_geometry_gap_kmph",
            domain=domain,
            value=round(gap_f, 2),
            unit="km/h",
            status="observed",
            impact_direction=direction,
            explanation=desc,
        )
    )
    return features


def _explain_curvature(record: dict[str, Any]) -> list[ContributingFeature]:
    features: list[ContributingFeature] = []
    domain = "Horizontal Alignment & Curvature"

    sharp = record.get("sharp_curve_count")
    hairpin = record.get("hairpin_count")
    min_r = record.get("min_curve_radius_m")
    sinuosity = record.get("sinuosity")
    length_m = record.get("length_m")

    if _is_missing(sharp):
        features.append(_feature_missing("sharp_curve_count", domain, "curves"))
    else:
        s_cnt = int(sharp)
        h_cnt = int(hairpin) if not _is_missing(hairpin) else 0
        r_txt = f", min radius {float(min_r):.2f} m" if not _is_missing(min_r) else ""
        if h_cnt > 0 or s_cnt >= 3:
            direction = "risk_increasing"
        elif s_cnt > 0:
            direction = "elevated_attention"
        else:
            direction = "neutral_or_baseline"
        features.append(
            ContributingFeature(
                feature_name="sharp_curve_count",
                domain=domain,
                value=s_cnt,
                unit="curves",
                status="observed",
                impact_direction=direction,
                explanation=f"{s_cnt} sharp curve(s) (>=30 deg) and {h_cnt} hairpin bend(s) (>=75 deg){r_txt}.",
            )
        )

    if _is_missing(min_r):
        features.append(_feature_missing("min_curve_radius_m", domain, "m"))
    else:
        r_val = float(min_r)
        direction = "risk_increasing" if r_val < 50.0 else ("elevated_attention" if r_val < 120.0 else "neutral_or_baseline")
        features.append(
            ContributingFeature(
                feature_name="min_curve_radius_m",
                domain=domain,
                value=round(r_val, 2),
                unit="m",
                status="observed",
                impact_direction=direction,
                explanation=f"Minimum horizontal curve radius is {r_val:.2f} m.",
            )
        )

    if _is_missing(length_m):
        features.append(_feature_missing("length_m", domain, "m"))
    else:
        l_val = float(length_m)
        sin_txt = f" (sinuosity {float(sinuosity):.2f})" if not _is_missing(sinuosity) else ""
        features.append(
            ContributingFeature(
                feature_name="length_m",
                domain=domain,
                value=round(l_val, 2),
                unit="m",
                status="observed",
                impact_direction="elevated_attention" if l_val >= 3000.0 else "neutral_or_baseline",
                explanation=f"Segment length is {l_val:.2f} m{sin_txt}.",
            )
        )

    return features


def _explain_surface(record: dict[str, Any]) -> list[ContributingFeature]:
    domain = "Surface & OSM Enrichment"
    surface = record.get("surface_clean")
    osm_hw = record.get("osm_highway")
    match_dist = record.get("surface_match_dist_m")
    dl_preds = record.get("surface_dl_preds")

    if _is_missing(surface) or str(surface).strip().lower() == "unknown":
        return [
            ContributingFeature(
                feature_name="surface_clean",
                domain=domain,
                value="unknown" if not _is_missing(surface) else None,
                unit=None,
                status="unknown" if not _is_missing(surface) else "missing",
                impact_direction="unknown",
                explanation=(
                    "Surface condition is unknown (no HeiGIT/OSM match within 30 m); "
                    "not assumed paved or safe."
                ),
            )
        ]

    surf_str = str(surface).strip().lower()
    hw_str = str(osm_hw).strip() if not _is_missing(osm_hw) else "unmatched"
    dist_txt = f" at {float(match_dist):.2f} m" if not _is_missing(match_dist) else ""
    dl_txt = f", {int(dl_preds)} DL surface prediction(s)" if not _is_missing(dl_preds) else ""

    if surf_str == "unpaved":
        direction = "risk_increasing"
    elif surf_str == "paved":
        direction = "neutral_or_baseline"
    else:
        direction = "unknown"

    return [
        ContributingFeature(
            feature_name="surface_clean",
            domain=domain,
            value=surf_str,
            unit=None,
            status="observed" if direction != "unknown" else "unknown",
            impact_direction=direction,
            explanation=f"Surface classified as '{surf_str}' (OSM highway '{hw_str}'{dist_txt}{dl_txt}).",
        )
    ]


def _explain_vru_exposure(record: dict[str, Any]) -> list[ContributingFeature]:
    features: list[ContributingFeature] = []
    domain = "VRU & Facility Exposure"

    school_flag = record.get("school_zone_flag")
    edu_pmgsy = record.get("edu_pmgsy_250m")
    edu_osm = record.get("osm_edu_150m")
    if _is_missing(school_flag):
        features.append(_feature_missing("school_zone_flag", domain))
    else:
        sf = int(school_flag)
        pmgsy_cnt = int(edu_pmgsy) if not _is_missing(edu_pmgsy) else 0
        osm_cnt = int(edu_osm) if not _is_missing(edu_osm) else 0
        features.append(
            ContributingFeature(
                feature_name="school_zone_flag",
                domain=domain,
                value=sf,
                unit="flag",
                status="observed",
                impact_direction="risk_increasing" if sf == 1 else "neutral_or_baseline",
                explanation=(
                    f"School zone proximity active (PMGSY edu within 250m={pmgsy_cnt}, HOTOSM edu within 150m={osm_cnt})."
                    if sf == 1
                    else "No educational facility detected within school-zone buffers."
                ),
            )
        )

    pop = record.get("pop_within_250m")
    nearest_hab = record.get("nearest_habitation_m")
    habs = record.get("habitations_250m")
    if _is_missing(pop):
        features.append(_feature_missing("pop_within_250m", domain, "persons"))
    else:
        pop_val = float(pop)
        hab_cnt = int(habs) if not _is_missing(habs) else 0
        dist_txt = f", nearest habitation {float(nearest_hab):.1f} m" if not _is_missing(nearest_hab) else ""
        direction = "risk_increasing" if pop_val >= 500.0 else ("elevated_attention" if pop_val > 0.0 else "neutral_or_baseline")
        features.append(
            ContributingFeature(
                feature_name="pop_within_250m",
                domain=domain,
                value=round(pop_val, 0),
                unit="persons",
                status="observed",
                impact_direction=direction,
                explanation=f"Estimated {int(round(pop_val))} residents across {hab_cnt} habitation(s) within 250 m{dist_txt}.",
            )
        )

    fac_total = record.get("total_facilities_250m")
    if _is_missing(fac_total):
        features.append(_feature_missing("total_facilities_250m", domain, "facilities"))
    else:
        fac_cnt = int(fac_total)
        med = int(record["medical_250m"]) if not _is_missing(record.get("medical_250m")) else 0
        agro = int(record["agro_250m"]) if not _is_missing(record.get("agro_250m")) else 0
        trans = int(record["transport_admin_250m"]) if not _is_missing(record.get("transport_admin_250m")) else 0
        edu_f = int(edu_pmgsy) if not _is_missing(edu_pmgsy) else 0
        features.append(
            ContributingFeature(
                feature_name="total_facilities_250m",
                domain=domain,
                value=fac_cnt,
                unit="facilities",
                status="observed",
                impact_direction="elevated_attention" if fac_cnt > 0 else "neutral_or_baseline",
                explanation=(
                    f"{fac_cnt} PMGSY facilities within 250 m "
                    f"(Education={edu_f}, Medical={med}, Agro={agro}, Transport/Admin={trans})."
                ),
            )
        )

    return features


def _explain_hierarchy_and_admin(record: dict[str, Any]) -> list[ContributingFeature]:
    features: list[ContributingFeature] = []
    domain = "Road Hierarchy & Admin Context"

    cat = record.get("RoadCatego")
    if _is_missing(cat) or _is_unknown_marker("RoadCatego", cat):
        features.append(
            ContributingFeature(
                feature_name="RoadCatego",
                domain=domain,
                value=cat if not _is_missing(cat) else None,
                unit=None,
                status="unknown" if not _is_missing(cat) else "missing",
                impact_direction="unknown",
                explanation="Road category is UNKNOWN/missing; default hierarchy assumptions are not safe.",
            )
        )
    else:
        cat_s = str(cat).strip()
        high_hier = cat_s in {"NH", "SH", "MDR"}
        features.append(
            ContributingFeature(
                feature_name="RoadCatego",
                domain=domain,
                value=cat_s,
                unit=None,
                status="observed",
                impact_direction="elevated_attention" if high_hier else "neutral_or_baseline",
                explanation=f"Road category is '{cat_s}' (owner: {record.get('RoadOwner') or 'missing'}).",
            )
        )

    dist_orig = record.get("DISTRICT_I")
    dist_norm = record.get("district_id")
    dist_imp = record.get("district_imputed_flag")
    if dist_norm == -1 or (_is_missing(dist_orig) and _is_missing(dist_norm)):
        features.append(
            ContributingFeature(
                feature_name="district_id",
                domain=domain,
                value=dist_norm,
                unit=None,
                status="unknown",
                impact_direction="unknown",
                explanation="Original DISTRICT_I missing and block-level district fallback unavailable (district_id=-1).",
            )
        )
    elif dist_imp == 1 or _is_missing(dist_orig):
        features.append(
            ContributingFeature(
                feature_name="district_id",
                domain=domain,
                value=int(dist_norm),
                unit=None,
                status="imputed",
                impact_direction="neutral_or_baseline",
                explanation=f"Original DISTRICT_I was missing; imputed district_id={int(dist_norm)} via BLOCK_ID mode.",
            )
        )
    else:
        features.append(
            ContributingFeature(
                feature_name="district_id",
                domain=domain,
                value=int(dist_norm) if not _is_missing(dist_norm) else int(dist_orig),
                unit=None,
                status="observed",
                impact_direction="neutral_or_baseline",
                explanation=f"Verified original DISTRICT_I={int(dist_orig)}.",
            )
        )

    return features


def explain_contributing_features(record: dict[str, Any]) -> list[ContributingFeature]:
    """Build structured, human-readable explanations for all available passport features."""
    return [
        *_explain_speed_geometry(record),
        *_explain_curvature(record),
        *_explain_surface(record),
        *_explain_vru_exposure(record),
        *_explain_hierarchy_and_admin(record),
    ]


def assess_data_completeness_and_confidence(
    record: dict[str, Any],
    geometry: RoadGeometry | None,
) -> DataCompletenessReport:
    """Compute transparent field completeness and evidence confidence for a segment."""
    missing_fields: list[str] = []
    unknown_or_imputed: list[str] = []
    present_count = 0

    for col in TRACKED_COMPLETENESS_FIELDS:
        val = record.get(col)
        if _is_missing(val):
            missing_fields.append(col)
        elif _is_unknown_marker(col, val):
            unknown_or_imputed.append(col)
            present_count += 1
        else:
            present_count += 1

    # Track district_imputed_flag separately if DISTRICT_I was imputed
    if record.get("district_imputed_flag") == 1 and "DISTRICT_I" not in unknown_or_imputed:
        unknown_or_imputed.append("district_imputed_flag=1")

    # Track geometry completeness
    total_tracked = len(TRACKED_COMPLETENESS_FIELDS) + 1
    if geometry is None or not geometry.is_present:
        missing_fields.append("geometry")
    elif not geometry.is_valid or geometry.is_empty:
        unknown_or_imputed.append("geometry(invalid_or_empty)")
        present_count += 1
    else:
        present_count += 1

    effective_known_count = max(0, present_count - len(unknown_or_imputed))
    completeness_score = round(effective_known_count / total_tracked, 4)

    # Confidence scoring starts from completeness and applies explicit evidence adjustments
    confidence = completeness_score
    reasons: list[str] = []

    if missing_fields:
        reasons.append(f"Missing {len(missing_fields)} tracked field(s): {', '.join(missing_fields)}.")
    if geometry is None or not geometry.is_present or not geometry.is_valid:
        confidence = min(confidence, 0.5)
        reasons.append("Road polyline geometry is missing or invalid.")
    if _is_missing(record.get("passport_risk_score")) or _is_unknown_marker("risk_tier", record.get("risk_tier")) or _is_missing(record.get("risk_tier")):
        confidence = min(confidence, 0.45)
        reasons.append("Existing risk score or risk tier is missing/unknown.")

    surface_val = record.get("surface_clean")
    if _is_missing(surface_val) or str(surface_val).strip().lower() == "unknown":
        confidence -= 0.12
        reasons.append("Surface condition is unknown (no HeiGIT/OSM match within 30 m).")
    else:
        dl_preds = record.get("surface_dl_preds") or 0
        if int(dl_preds) > 0:
            confidence = min(1.0, confidence + 0.05)
            reasons.append(f"Surface verified via OSM/HeiGIT with {int(dl_preds)} DL prediction(s).")
        else:
            reasons.append("Surface matched via OSM/HeiGIT highway/surface attributes.")

    if record.get("district_id") == -1:
        confidence -= 0.10
        reasons.append("District identifier could not be resolved (district_id=-1).")
    elif record.get("district_imputed_flag") == 1:
        confidence -= 0.05
        reasons.append("Original DISTRICT_I was missing and imputed from BLOCK_ID.")

    if _is_missing(record.get("DRRP_ROAD_")):
        reasons.append("Original DRRP_ROAD_ code is missing.")

    confidence = round(max(0.0, min(1.0, confidence)), 4)

    if confidence >= 0.80 and not missing_fields and geometry is not None and geometry.is_valid:
        level = ConfidenceLevel.HIGH
    elif confidence >= 0.55:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW

    if not reasons:
        reasons.append("All tracked road identifiers, geometry, surface, and risk fields are present.")

    return DataCompletenessReport(
        completeness_score=completeness_score,
        present_fields_count=present_count,
        total_tracked_fields=total_tracked,
        missing_fields=missing_fields,
        unknown_or_imputed_fields=unknown_or_imputed,
        confidence_score=confidence,
        confidence_level=level,
        confidence_reasons=reasons,
    )
