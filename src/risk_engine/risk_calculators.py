"""Pure calculation functions for the Blackspot Zero Risk Intelligence Engine.

Every function in this module is deterministic, framework-agnostic, and enforces:
1. Missing / unknown data returns ``None`` or ``"unknown"`` (never coerced to 0 / low risk).
2. All numeric scores are engineering risk indices in [0, 100], NEVER accident probabilities.
3. Single-image observations never alter historical ``passport_risk_score`` / ``road_risk_score``.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional

from src.interventions.catalog import ILLUSTRATIVE_COST_DISCLAIMER
from src.interventions.mapper import map_deficiencies_to_interventions
from src.interventions.models import (
    CostScheduleEntry,
    ExposureInput,
    InterventionCategory,
    OptimizationStrategy,
    RoadAssessmentInput,
    SpeedRiskInput,
    SurfaceDamageInput,
    VisibilityFindingsInput,
)
from src.interventions.optimizer import optimize_action_plan
from src.risk_engine.passport_models import ConfidenceLevel, RiskTier, RoadSafetyPassport
from src.vision.image_quality import (
    ImageQualityFeatures,
    NighttimeScreeningAssessment,
    compute_interpretable_low_visibility_score,
    compute_nighttime_screening_assessment,
)
from src.vision.pothole_detector import BoundingBoxDetection

from .risk_models import (
    AssessmentCompletenessStatus,
    CurrentHazardAssessmentOutput,
    DataConfidenceOutput,
    HazardObservationScope,
    LightingAssessmentOutput,
    LightingClassificationInput,
    LightingSourceType,
    LowLightScreeningOutput,
    MissingEvidenceAction,
    NighttimeRoadUserSummary,
    OpenCVVisibilityIndicators,
    RecommendedInterventionsOutput,
    RoadRiskComponent,
    RoadRiskScoreOutput,
    SpeedEvaluationMode,
    SpeedObservationInput,
    SpeedRiskScoreOutput,
    VerifiedWeatherInput,
    VisibilityAssessmentOutput,
    WeatherAssessmentOutput,
    WeatherSourceType,
)

# ---------------------------------------------------------------------------
# Explicit, auditable weight & threshold constants
# ---------------------------------------------------------------------------

ROAD_RISK_WEIGHTS: dict[str, float] = {
    "horizontal_alignment": 0.35,
    "speed_design_gap": 0.25,
    "surface_condition": 0.20,
    "vru_exposure": 0.20,
}

WEATHER_ADVISORY_MULTIPLIERS: dict[str, float] = {
    "clear": 1.00,
    "rainy": 0.80,
    "foggy": 0.75,
}

WEATHER_RISK_SCORES: dict[str, float] = {
    "clear": 5.0,
    "rainy": 55.0,
    "foggy": 70.0,
}

LIGHTING_ADVISORY_MULTIPLIERS: dict[str, float] = {
    "day": 1.00,
    "night": 0.85,
}

STREAM_CONFIDENCE_WEIGHTS: dict[str, float] = {
    "road_safety_passport": 0.30,
    "speed_telemetry": 0.18,
    "pothole_detection": 0.16,
    "weather_classification": 0.14,
    "lighting_classification": 0.12,
    "opencv_visibility_screening": 0.10,
}

UNPAVED_SURFACE_FACTOR = 0.85
ADVISORY_CAUTION_EXCESS_KMPH = 1.0
ADVISORY_WARNING_EXCESS_KMPH = 8.0
ADVISORY_CRITICAL_EXCESS_KMPH = 18.0
STATIC_MISMATCH_GAP_KMPH = 10.0
STATIC_MISMATCH_RATIO = 0.20


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(val)))


def _is_finite_number(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        f = float(val)
        return not math.isnan(f) and not math.isinf(f)
    except (TypeError, ValueError):
        return False


def _score_to_risk_tier(score: Optional[float]) -> RiskTier:
    if score is None:
        return RiskTier.UNKNOWN
    if score >= 65.0:
        return RiskTier.CRITICAL
    if score >= 45.0:
        return RiskTier.HIGH
    if score >= 25.0:
        return RiskTier.MEDIUM
    return RiskTier.LOW


def _get_attr(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


# ---------------------------------------------------------------------------
# 1. Static Road-Design Risk (Immutable wrt Single-Image Uploads)
# ---------------------------------------------------------------------------


def calculate_static_road_risk(passport: RoadSafetyPassport) -> RoadRiskScoreOutput:
    """Compute static road-design risk from Road Safety Passport geometry, surface, and exposure.

    Missing or ``"unknown"`` attributes are excluded from the numerator AND denominator
    (never treated as 0 / low risk). If insufficient factors are present, returns ``score=None``
    and ``risk_tier=RiskTier.UNKNOWN``.
    """
    attrs = passport.attributes
    components: list[RoadRiskComponent] = []
    missing_or_unknown: list[str] = []

    # --- Component A: Horizontal Alignment & Curvature (weight 0.35) ---
    align_parts: list[float] = []
    align_notes: list[str] = []
    if _is_finite_number(attrs.hairpin_count):
        hc = max(0, int(attrs.hairpin_count))
        align_parts.append(_clamp(hc * 35.0))
        align_notes.append(f"hairpins={hc}")
    if _is_finite_number(attrs.sharp_curve_count):
        sc = max(0, int(attrs.sharp_curve_count))
        align_parts.append(_clamp(sc * 12.0))
        align_notes.append(f"sharp_curves={sc}")
    if _is_finite_number(attrs.min_curve_radius_m) and float(attrs.min_curve_radius_m) > 0:
        r = float(attrs.min_curve_radius_m)
        if r <= 20.0:
            r_score = 100.0
        elif r <= 40.0:
            r_score = 80.0 + (40.0 - r)
        elif r <= 80.0:
            r_score = 50.0 + (80.0 - r) * 0.75
        elif r <= 150.0:
            r_score = 20.0 + (150.0 - r) * (30.0 / 70.0)
        elif r <= 300.0:
            r_score = (300.0 - r) * (20.0 / 150.0)
        else:
            r_score = 0.0
        align_parts.append(_clamp(r_score))
        align_notes.append(f"min_R={r:.1f}m")
    if _is_finite_number(attrs.sinuosity) and float(attrs.sinuosity) >= 1.0:
        sin_val = float(attrs.sinuosity)
        sin_score = _clamp((sin_val - 1.0) * 100.0)
        align_parts.append(sin_score)
        align_notes.append(f"sinuosity={sin_val:.2f}")

    if align_parts:
        align_score = round(_clamp(0.55 * max(align_parts) + 0.45 * (sum(align_parts) / len(align_parts))), 2)
        components.append(
            RoadRiskComponent(
                name="horizontal_alignment",
                score=align_score,
                weight=ROAD_RISK_WEIGHTS["horizontal_alignment"],
                status="observed",
                detail=f"Derived from {', '.join(align_notes)}.",
            )
        )
    else:
        missing_or_unknown.append("horizontal_alignment")
        components.append(
            RoadRiskComponent(
                name="horizontal_alignment",
                score=None,
                weight=ROAD_RISK_WEIGHTS["horizontal_alignment"],
                status="missing",
                detail="Curve/alignment geometry attributes are missing; not assumed straight or low risk.",
            )
        )

    # --- Component B: Static Speed-Design Gap (weight 0.25) ---
    gap_score: Optional[float] = None
    gap_detail: str
    if _is_finite_number(attrs.speed_geometry_gap_kmph) or _is_finite_number(attrs.speed_incompatibility_ratio):
        parts: list[float] = []
        notes: list[str] = []
        if _is_finite_number(attrs.speed_geometry_gap_kmph):
            gap = max(0.0, float(attrs.speed_geometry_gap_kmph))
            # 35 km/h gap maps to 100 engineering risk index
            parts.append(_clamp((gap / 35.0) * 100.0))
            notes.append(f"gap={gap:.1f} km/h")
        if _is_finite_number(attrs.speed_incompatibility_ratio):
            ratio = max(0.0, float(attrs.speed_incompatibility_ratio))
            # 0.50 ratio maps to 100 engineering risk index
            parts.append(_clamp((ratio / 0.50) * 100.0))
            notes.append(f"ratio={ratio:.2f}")
        gap_score = round(sum(parts) / len(parts), 2)
        gap_detail = f"Static category design vs curve advisory mismatch ({', '.join(notes)})."
        components.append(
            RoadRiskComponent(
                name="speed_design_gap",
                score=gap_score,
                weight=ROAD_RISK_WEIGHTS["speed_design_gap"],
                status="observed",
                detail=gap_detail,
            )
        )
    else:
        missing_or_unknown.append("speed_design_gap")
        components.append(
            RoadRiskComponent(
                name="speed_design_gap",
                score=None,
                weight=ROAD_RISK_WEIGHTS["speed_design_gap"],
                status="missing",
                detail="Speed-geometry gap/ratio missing; not treated as compatible or safe.",
            )
        )

    # --- Component C: Surface Condition (weight 0.20) ---
    surf_raw = (attrs.surface_clean or "").strip().lower()
    if surf_raw == "unpaved":
        components.append(
            RoadRiskComponent(
                name="surface_condition",
                score=75.0,
                weight=ROAD_RISK_WEIGHTS["surface_condition"],
                status="observed",
                detail="Unpaved surface increases rutting, braking distance, and loss-of-control risk.",
            )
        )
    elif surf_raw == "paved":
        components.append(
            RoadRiskComponent(
                name="surface_condition",
                score=15.0,
                weight=ROAD_RISK_WEIGHTS["surface_condition"],
                status="observed",
                detail="Paved surface (baseline design condition; live defects tracked separately).",
            )
        )
    elif surf_raw in {"gravel", "partially_paved", "semi_paved", "mixed"}:
        components.append(
            RoadRiskComponent(
                name="surface_condition",
                score=55.0,
                weight=ROAD_RISK_WEIGHTS["surface_condition"],
                status="observed",
                detail=f"Surface classified as '{surf_raw}'.",
            )
        )
    else:
        surf_status = "unknown" if surf_raw == "unknown" else "missing"
        missing_or_unknown.append("surface_condition")
        components.append(
            RoadRiskComponent(
                name="surface_condition",
                score=None,
                weight=ROAD_RISK_WEIGHTS["surface_condition"],
                status=surf_status,
                detail="Surface condition is unknown/missing; NOT assumed paved or low risk.",
            )
        )

    # --- Component D: VRU & School Exposure (weight 0.20) ---
    vru_parts: list[float] = []
    vru_notes: list[str] = []
    if attrs.school_zone_flag is not None:
        sf = int(attrs.school_zone_flag)
        vru_parts.append(85.0 if sf == 1 else 0.0)
        vru_notes.append(f"school_zone={sf}")
    if _is_finite_number(attrs.pop_within_250m):
        pop = max(0.0, float(attrs.pop_within_250m))
        vru_parts.append(_clamp((pop / 1500.0) * 100.0))
        vru_notes.append(f"pop_250m={int(round(pop))}")
    if _is_finite_number(attrs.total_facilities_250m):
        fac = max(0, int(attrs.total_facilities_250m))
        vru_parts.append(_clamp(fac * 20.0))
        vru_notes.append(f"facilities_250m={fac}")
    if _is_finite_number(attrs.nearest_habitation_m):
        dist = max(0.0, float(attrs.nearest_habitation_m))
        # Closer habitation increases VRU exposure (<= 25m -> 90, >= 500m -> 0)
        dist_score = _clamp(((500.0 - dist) / 475.0) * 90.0)
        vru_parts.append(dist_score)
        vru_notes.append(f"nearest_hab={dist:.1f}m")

    if vru_parts:
        # Take max-biased blend so a school zone is never diluted by empty fields
        vru_score = round(_clamp(0.60 * max(vru_parts) + 0.40 * (sum(vru_parts) / len(vru_parts))), 2)
        components.append(
            RoadRiskComponent(
                name="vru_exposure",
                score=vru_score,
                weight=ROAD_RISK_WEIGHTS["vru_exposure"],
                status="observed",
                detail=f"Derived from {', '.join(vru_notes)}.",
            )
        )
    else:
        missing_or_unknown.append("vru_exposure")
        components.append(
            RoadRiskComponent(
                name="vru_exposure",
                score=None,
                weight=ROAD_RISK_WEIGHTS["vru_exposure"],
                status="missing",
                detail="Habitation/school/facility exposure attributes are missing; not assumed uninhabited.",
            )
        )

    # Aggregate ONLY over observed components (missing data never contributes 0!)
    observed_components = [c for c in components if c.score is not None]
    available_weight = sum(c.weight for c in observed_components)
    available_ratio = round(available_weight / sum(ROAD_RISK_WEIGHTS.values()), 4)

    if available_weight <= 0.0:
        composite_score: Optional[float] = None
        status = AssessmentCompletenessStatus.INSUFFICIENT_DATA
        tier = RiskTier.UNKNOWN
    else:
        weighted_sum = sum(c.score * c.weight for c in observed_components if c.score is not None)
        composite_score = round(_clamp(weighted_sum / available_weight), 2)
        if available_ratio >= 0.999:
            status = AssessmentCompletenessStatus.ASSESSED
        elif available_ratio >= 0.50:
            status = AssessmentCompletenessStatus.PARTIAL
        else:
            status = AssessmentCompletenessStatus.INSUFFICIENT_DATA
        tier = _score_to_risk_tier(composite_score)

    return RoadRiskScoreOutput(
        score=composite_score,
        risk_tier=tier,
        status=status,
        historical_passport_risk_score=passport.passport_risk_score,
        historical_risk_tier=passport.risk_tier,
        available_weight_ratio=available_ratio,
        components=components,
        missing_or_unknown_factors=missing_or_unknown,
    )


# ---------------------------------------------------------------------------
# 2. Speed-Geometry Compatibility Risk
# ---------------------------------------------------------------------------


def _round_advisory_down(raw_kmph: float, cap_kmph: float, step: float = 5.0) -> float:
    if step <= 0:
        return max(10.0, min(cap_kmph, raw_kmph))
    adjusted = math.floor((raw_kmph / step) + 1e-6) * step
    return float(max(10.0, min(cap_kmph, adjusted)))


def calculate_speed_risk(
    passport: RoadSafetyPassport,
    *,
    speed_observation: Optional[SpeedObservationInput] = None,
    speed_evaluation_result: Optional[Any] = None,
    weather_assessment: Optional[WeatherAssessmentOutput] = None,
    lighting_assessment: Optional[LightingAssessmentOutput] = None,
) -> SpeedRiskScoreOutput:
    """Evaluate speed-geometry compatibility separately from static road-design risk.

    Rules:
    - Category design speed is NEVER treated as a legal speed limit.
    - When GPS speed telemetry is missing, dynamic ``score`` is ``None`` and status is
      ``"UNKNOWN_NO_TELEMETRY"`` (never coerced to 0 / SAFE).
    - Static design-vs-advisory mismatch is always reported separately.
    """
    attrs = passport.attributes
    reasons: list[str] = []

    design_speed = float(attrs.design_speed_kmph) if _is_finite_number(attrs.design_speed_kmph) and float(attrs.design_speed_kmph) > 0 else None
    geom_advisory = float(attrs.advisory_speed_kmph) if _is_finite_number(attrs.advisory_speed_kmph) and float(attrs.advisory_speed_kmph) > 0 else None
    static_gap = float(attrs.speed_geometry_gap_kmph) if _is_finite_number(attrs.speed_geometry_gap_kmph) else None
    static_ratio = float(attrs.speed_incompatibility_ratio) if _is_finite_number(attrs.speed_incompatibility_ratio) else None
    surf_clean = (attrs.surface_clean or "").strip().lower()

    if static_gap is None and design_speed is not None and geom_advisory is not None:
        static_gap = round(max(0.0, design_speed - geom_advisory), 2)
    if static_ratio is None and static_gap is not None and design_speed is not None:
        static_ratio = round(static_gap / design_speed, 4)

    has_static: Optional[bool] = None
    static_mismatch_score: Optional[float] = None
    if static_gap is not None or static_ratio is not None:
        gap_val = static_gap or 0.0
        ratio_val = static_ratio or 0.0
        has_static = gap_val >= STATIC_MISMATCH_GAP_KMPH or ratio_val >= STATIC_MISMATCH_RATIO
        gap_norm = _clamp((gap_val / 35.0) * 100.0)
        ratio_norm = _clamp((ratio_val / 0.50) * 100.0)
        static_mismatch_score = round(0.55 * gap_norm + 0.45 * ratio_norm, 2)
        if has_static:
            reasons.append(
                f"Static design mismatch: gap={gap_val:.1f} km/h, ratio={ratio_val:.2f}."
            )
    else:
        reasons.append("Static design/advisory speed values are unavailable from the passport.")

    # Case A: Pre-computed Module 2 SegmentEvaluationResult provided
    if speed_evaluation_result is not None:
        comp = _get_attr(speed_evaluation_result, "speed_comparison")
        mismatch = _get_attr(speed_evaluation_result, "mismatch") or _get_attr(speed_evaluation_result, "speed_geometry_mismatch")
        compat_raw = _get_attr(speed_evaluation_result, "compatibility_status")
        compat_str = compat_raw.value if hasattr(compat_raw, "value") else str(compat_raw or "INSUFFICIENT_DATA")
        obs_speed = _get_attr(comp, "observed_speed_kmph")
        verified_legal = _get_attr(comp, "verified_legal_speed_limit_kmph")
        legal_status_raw = _get_attr(comp, "legal_limit_status", "UNAVAILABLE")
        legal_status = legal_status_raw.value if hasattr(legal_status_raw, "value") else str(legal_status_raw)
        legal_excess = _get_attr(comp, "legal_limit_excess_kmph")
        eng_adv = _get_attr(comp, "engineer_approved_advisory_speed_kmph")
        geo_adv = _get_attr(comp, "geometry_estimated_advisory_speed_kmph", geom_advisory)
        active_adv = _get_attr(comp, "compared_advisory_speed_kmph", geo_adv)
        weather_adv = _get_attr(comp, "weather_adjusted_advisory_speed_kmph", active_adv)
        adv_cert = bool(_get_attr(comp, "is_advisory_officially_certified", False))
        weather_excess = _get_attr(comp, "weather_adjusted_excess_kmph")
        if weather_excess is None:
            weather_excess = _get_attr(comp, "advisory_excess_kmph")
        high_risk_curves = _get_attr(speed_evaluation_result, "high_risk_curve_approaches")
        hr_count = len(high_risk_curves) if high_risk_curves is not None else None
        has_dyn = _get_attr(mismatch, "has_dynamic_speed_mismatch")
        harsh_braking = speed_observation.harsh_braking_events_7d if speed_observation else None

        # Compute dynamic score in [0, 100] from excess speed, legal excess, curve approaches, and static gap
        if _is_finite_number(weather_excess):
            ex_val = float(weather_excess)
            dyn_base = 10.0 if ex_val <= 0.0 else _clamp(15.0 + ex_val * 3.5)
            if _is_finite_number(legal_excess) and float(legal_excess) > 0.0:
                dyn_base = max(dyn_base, _clamp(35.0 + float(legal_excess) * 3.0))
            curve_boost = min(20.0, (hr_count or 0) * 10.0)
            static_boost = min(15.0, (static_mismatch_score or 0.0) * 0.15)
            braking_boost = min(15.0, (harsh_braking or 0) * 3.0)
            score = round(_clamp(dyn_base + curve_boost + static_boost + braking_boost), 2)
        else:
            score = None

        eval_reasons = list(_get_attr(mismatch, "reasons") or [])
        reasons.extend(eval_reasons)
        weather_adj_applied = (
            _is_finite_number(weather_adv)
            and _is_finite_number(active_adv)
            and float(weather_adv) < float(active_adv) - 1e-6
        )

        allowed_compat = {"SAFE", "CAUTION", "UNSAFE_MODERATE", "UNSAFE_CRITICAL"}
        return SpeedRiskScoreOutput(
            score=score,
            static_mismatch_score=static_mismatch_score,
            evaluation_mode=SpeedEvaluationMode.DYNAMIC_TELEMETRY,
            compatibility_status=compat_str if compat_str in allowed_compat else "INSUFFICIENT_DATA",  # type: ignore[arg-type]
            dynamic_speed_available=obs_speed is not None,
            observed_speed_kmph=round(float(obs_speed), 2) if _is_finite_number(obs_speed) else None,
            category_design_speed_kmph=round(float(_get_attr(comp, "category_design_speed_kmph", design_speed)), 2)
            if _is_finite_number(_get_attr(comp, "category_design_speed_kmph", design_speed))
            else None,
            verified_legal_speed_limit_kmph=round(float(verified_legal), 2) if _is_finite_number(verified_legal) else None,
            legal_limit_status="VERIFIED" if legal_status == "VERIFIED" and verified_legal is not None else "UNAVAILABLE",
            legal_limit_excess_kmph=round(float(legal_excess), 2) if _is_finite_number(legal_excess) else None,
            engineer_approved_advisory_speed_kmph=round(float(eng_adv), 2) if _is_finite_number(eng_adv) else None,
            geometry_estimated_advisory_speed_kmph=round(float(geo_adv), 2) if _is_finite_number(geo_adv) else None,
            active_advisory_speed_kmph=round(float(active_adv), 2) if _is_finite_number(active_adv) else None,
            advisory_is_officially_certified=adv_cert,
            weather_surface_adjusted_advisory_kmph=round(float(weather_adv), 2) if _is_finite_number(weather_adv) else None,
            weather_adjustment_applied=weather_adj_applied,
            advisory_excess_kmph=round(float(weather_excess), 2) if _is_finite_number(weather_excess) else None,
            static_speed_geometry_gap_kmph=static_gap,
            static_incompatibility_ratio=static_ratio,
            has_static_design_mismatch=has_static,
            has_dynamic_speed_mismatch=bool(has_dyn) if has_dyn is not None else (float(weather_excess) > 0.0 if _is_finite_number(weather_excess) else None),
            high_risk_curve_approaches_count=hr_count,
            harsh_braking_events_7d=harsh_braking,
            reasons=reasons or ["Evaluated via Module 2 Speed-Geometry Intelligence."],
        )

    # Case B: Raw SpeedObservationInput provided (evaluate using IRC:73-aligned advisory logic)
    if speed_observation is not None:
        obs_speed = float(speed_observation.observed_speed_kmph)

        # Legal limit strictly requires an explicit source; never fabricated from design speed
        verified_legal: Optional[float] = None
        legal_status: str = "UNAVAILABLE"
        legal_excess: Optional[float] = None
        if (
            speed_observation.verified_legal_speed_limit_kmph is not None
            and speed_observation.legal_limit_source
            and speed_observation.legal_limit_source.strip()
        ):
            verified_legal = float(speed_observation.verified_legal_speed_limit_kmph)
            legal_status = "VERIFIED"
            legal_excess = round(obs_speed - verified_legal, 2)
            reasons.append(
                f"Verified legal limit {verified_legal:.1f} km/h ({speed_observation.legal_limit_source}); "
                f"excess={legal_excess:+.1f} km/h."
            )
        else:
            reasons.append(
                "No verified legal speed limit supplied; category design speed is NOT treated as a legal limit."
            )

        eng_adv = (
            float(speed_observation.engineer_approved_advisory_speed_kmph)
            if (
                speed_observation.engineer_approved_advisory_speed_kmph is not None
                and speed_observation.advisory_approved_by
                and speed_observation.advisory_approved_by.strip()
            )
            else None
        )
        active_adv = eng_adv if eng_adv is not None else geom_advisory
        is_certified = eng_adv is not None

        if active_adv is None:
            reasons.append("No advisory speed available; dynamic compatibility cannot be scored as safe.")
            return SpeedRiskScoreOutput(
                score=None,
                static_mismatch_score=static_mismatch_score,
                evaluation_mode=SpeedEvaluationMode.UNAVAILABLE,
                compatibility_status="INSUFFICIENT_DATA",
                dynamic_speed_available=True,
                observed_speed_kmph=round(obs_speed, 2),
                category_design_speed_kmph=design_speed,
                verified_legal_speed_limit_kmph=verified_legal,
                legal_limit_status=legal_status,  # type: ignore[arg-type]
                legal_limit_excess_kmph=legal_excess,
                engineer_approved_advisory_speed_kmph=eng_adv,
                geometry_estimated_advisory_speed_kmph=geom_advisory,
                active_advisory_speed_kmph=None,
                advisory_is_officially_certified=is_certified,
                static_speed_geometry_gap_kmph=static_gap,
                static_incompatibility_ratio=static_ratio,
                has_static_design_mismatch=has_static,
                harsh_braking_events_7d=speed_observation.harsh_braking_events_7d,
                reasons=reasons,
            )

        # Apply weather / lighting / surface multipliers ONLY when actually known
        w_mult = 1.0
        w_applied = False
        if weather_assessment is not None and weather_assessment.advisory_speed_multiplier is not None:
            w_mult *= weather_assessment.advisory_speed_multiplier
            if weather_assessment.advisory_speed_multiplier < 0.999:
                w_applied = True
                reasons.append(
                    f"Weather adjustment applied ({weather_assessment.weather_class}, x{weather_assessment.advisory_speed_multiplier:.2f})."
                )
        else:
            reasons.append("Weather unknown; advisory speed not downgraded for unverified weather (uncertainty recorded in confidence).")

        if lighting_assessment is not None and lighting_assessment.lighting_class in LIGHTING_ADVISORY_MULTIPLIERS:
            l_mult = LIGHTING_ADVISORY_MULTIPLIERS[lighting_assessment.lighting_class]
            w_mult *= l_mult
            if l_mult < 0.999:
                w_applied = True
                reasons.append(f"Lighting adjustment applied ({lighting_assessment.lighting_class}, x{l_mult:.2f}).")

        if surf_clean == "unpaved":
            w_mult *= UNPAVED_SURFACE_FACTOR
            w_applied = True
            reasons.append(f"Unpaved surface adjustment applied (x{UNPAVED_SURFACE_FACTOR:.2f}).")

        adj_adv = _round_advisory_down(active_adv * w_mult, active_adv) if w_applied else active_adv
        excess = round(obs_speed - adj_adv, 2)

        if excess >= ADVISORY_CRITICAL_EXCESS_KMPH or (legal_excess is not None and legal_excess >= 15.0):
            compat = "UNSAFE_CRITICAL"
        elif excess >= ADVISORY_WARNING_EXCESS_KMPH or (legal_excess is not None and legal_excess > 0.0):
            compat = "UNSAFE_MODERATE"
        elif excess >= ADVISORY_CAUTION_EXCESS_KMPH:
            compat = "CAUTION"
        else:
            compat = "SAFE"

        dyn_base = 10.0 if excess <= 0.0 else _clamp(15.0 + excess * 3.5)
        if legal_excess is not None and legal_excess > 0.0:
            dyn_base = max(dyn_base, _clamp(35.0 + legal_excess * 3.0))
        static_boost = min(15.0, (static_mismatch_score or 0.0) * 0.15)
        braking_boost = min(15.0, (speed_observation.harsh_braking_events_7d or 0) * 3.0)
        score = round(_clamp(dyn_base + static_boost + braking_boost), 2)

        reasons.append(
            f"Observed speed {obs_speed:.1f} km/h vs active advisory {adj_adv:.1f} km/h "
            f"(excess={excess:+.1f} km/h, status={compat})."
        )
        return SpeedRiskScoreOutput(
            score=score,
            static_mismatch_score=static_mismatch_score,
            evaluation_mode=SpeedEvaluationMode.DYNAMIC_TELEMETRY,
            compatibility_status=compat,  # type: ignore[arg-type]
            dynamic_speed_available=True,
            observed_speed_kmph=round(obs_speed, 2),
            category_design_speed_kmph=design_speed,
            verified_legal_speed_limit_kmph=verified_legal,
            legal_limit_status=legal_status,  # type: ignore[arg-type]
            legal_limit_excess_kmph=legal_excess,
            engineer_approved_advisory_speed_kmph=eng_adv,
            geometry_estimated_advisory_speed_kmph=geom_advisory,
            active_advisory_speed_kmph=round(active_adv, 2),
            advisory_is_officially_certified=is_certified,
            weather_surface_adjusted_advisory_kmph=round(adj_adv, 2),
            weather_adjustment_applied=w_applied,
            advisory_excess_kmph=excess,
            static_speed_geometry_gap_kmph=static_gap,
            static_incompatibility_ratio=static_ratio,
            has_static_design_mismatch=has_static,
            has_dynamic_speed_mismatch=excess > 0.0,
            harsh_braking_events_7d=speed_observation.harsh_braking_events_7d,
            reasons=reasons,
        )

    # Case C: No dynamic telemetry supplied — NEVER invent 0 / SAFE
    if design_speed is not None or geom_advisory is not None:
        reasons.append(
            "No live GPS speed telemetry provided; dynamic speed risk is NOT scored as zero/safe."
        )
        mode = SpeedEvaluationMode.STATIC_ONLY_NO_TELEMETRY
        compat = "UNKNOWN_NO_TELEMETRY"
    else:
        mode = SpeedEvaluationMode.UNAVAILABLE
        compat = "INSUFFICIENT_DATA"

    return SpeedRiskScoreOutput(
        score=None,
        static_mismatch_score=static_mismatch_score,
        evaluation_mode=mode,
        compatibility_status=compat,  # type: ignore[arg-type]
        dynamic_speed_available=False,
        category_design_speed_kmph=design_speed,
        geometry_estimated_advisory_speed_kmph=geom_advisory,
        active_advisory_speed_kmph=geom_advisory,
        advisory_is_officially_certified=False,
        static_speed_geometry_gap_kmph=static_gap,
        static_incompatibility_ratio=static_ratio,
        has_static_design_mismatch=has_static,
        reasons=reasons,
    )


# ---------------------------------------------------------------------------
# 3. Current Hazard Assessment (Potholes, Nighttime Road Users, Field Reports)
# ---------------------------------------------------------------------------


def calculate_current_hazard_assessment(
    *,
    pothole_detection_result: Optional[Any] = None,
    pothole_model_status: Optional[str] = None,
    pothole_model_note: Optional[str] = None,
    nighttime_detection_result: Optional[Any] = None,
    field_hazard_reports_count: Optional[int] = None,
    field_hazard_report_types: Optional[list[str]] = None,
    edge_erosion_detected: Optional[bool] = None,
) -> CurrentHazardAssessmentOutput:
    """Incorporate actual point-in-time hazard detections without rewriting historical road risk."""
    notes: list[str] = []
    report_types = list(field_hazard_report_types or [])

    # --- Pothole detector ---
    detections: list[BoundingBoxDetection] = []
    pothole_count: Optional[int] = None
    high_conf_count: Optional[int] = None
    max_conf: Optional[float] = None
    total_area_ratio: Optional[float] = None
    model_format: Optional[str] = None

    if pothole_detection_result is not None:
        det_status = "evaluated"
        raw_hazards = _get_attr(pothole_detection_result, "hazards") or []
        for h in raw_hazards:
            if isinstance(h, BoundingBoxDetection):
                detections.append(h)
            elif isinstance(h, Mapping):
                detections.append(BoundingBoxDetection(**h))
        raw_count = _get_attr(pothole_detection_result, "pothole_count")
        pothole_count = int(raw_count) if raw_count is not None else len(detections)
        model_format = _get_attr(pothole_detection_result, "model_format")

        confs = [d.confidence for d in detections]
        high_conf_count = sum(1 for c in confs if c >= 0.70)
        max_conf = round(max(confs), 4) if confs else None
        area_sum = sum(float(d.bbox_norm[2]) * float(d.bbox_norm[3]) for d in detections)
        total_area_ratio = round(min(1.0, area_sum), 5)

        if pothole_count > 0:
            notes.append(
                f"YOLO detector ({model_format or 'unknown'}) reported {pothole_count} pothole detection(s) "
                f"(high-conf>=0.70: {high_conf_count}, max_conf={max_conf:.2f}, area_ratio={total_area_ratio:.4f})."
            )
        else:
            notes.append(
                f"YOLO detector ({model_format or 'unknown'}) ran and found 0 potholes in this single image snapshot "
                "(does not guarantee defect-free road outside this frame)."
            )
    elif pothole_model_status == "model_unavailable":
        det_status = "model_unavailable"
        notes.append(
            pothole_model_note
            or "Pothole detector model is unavailable; no detections fabricated and pothole_count kept null."
        )
    else:
        det_status = "not_provided"
        if pothole_model_note:
            notes.append(pothole_model_note)

    # --- Optional nighttime road-user/obstacle detector ---
    night_summary: Optional[NighttimeRoadUserSummary] = None
    if nighttime_detection_result is not None:
        prov = _get_attr(nighttime_detection_result, "model_provenance")
        cc_raw = _get_attr(nighttime_detection_result, "class_counts") or {}
        cc = {str(k): int(v) for k, v in cc_raw.items()}
        det_cnt = int(_get_attr(nighttime_detection_result, "detection_count", sum(cc.values())))
        trained_acdc = _get_attr(prov, "trained_on_acdc") if prov is not None else None
        model_name = _get_attr(prov, "model_name") if prov is not None else None
        conf_th = _get_attr(nighttime_detection_result, "conf_threshold")
        n_notes: list[str] = []
        if trained_acdc is False:
            n_notes.append("Pretrained COCO baseline (trained_on_acdc=False); treat nighttime detections cautiously.")
        night_summary = NighttimeRoadUserSummary(
            detection_count=det_cnt,
            class_counts=cc,
            model_name=model_name,
            trained_on_acdc=trained_acdc,
            conf_threshold=float(conf_th) if _is_finite_number(conf_th) else None,
            notes=n_notes,
        )
        notes.append(f"Nighttime object detector reported {det_cnt} road-user/obstacle detection(s).")

    # --- Observation scope ---
    has_image_obs = (det_status == "evaluated") or (night_summary is not None) or (edge_erosion_detected is not None)
    has_field_obs = field_hazard_reports_count is not None
    if has_image_obs and has_field_obs:
        scope = HazardObservationScope.COMBINED
    elif has_image_obs:
        scope = HazardObservationScope.SINGLE_IMAGE_SNAPSHOT
    elif has_field_obs:
        scope = HazardObservationScope.FIELD_REPORTS_ONLY
    else:
        scope = HazardObservationScope.NONE

    if field_hazard_reports_count is not None:
        notes.append(f"{field_hazard_reports_count} community/field hazard report(s) linked to this segment.")

    # --- Transient hazard risk index (0-100), NEVER modifying historical road risk ---
    if scope == HazardObservationScope.NONE:
        return CurrentHazardAssessmentOutput(
            status="unknown_not_assessed",
            observation_scope=scope,
            hazard_risk_score=None,
            pothole_detector_status=det_status,  # type: ignore[arg-type]
            pothole_count=None,
            field_hazard_reports_count=None,
            field_hazard_report_types=[],
            edge_erosion_detected=None,
            notes=notes or ["No pothole detection image or field hazard report data provided."],
        )

    score_parts = 0.0
    any_detected = False

    if pothole_count is not None and pothole_count > 0:
        any_detected = True
        count_pts = min(45.0, pothole_count * 15.0)
        conf_pts = min(20.0, (max_conf or 0.0) * 20.0)
        area_pts = min(20.0, (total_area_ratio or 0.0) * 200.0)
        hc_pts = min(15.0, (high_conf_count or 0) * 7.5)
        score_parts += count_pts + conf_pts + area_pts + hc_pts

    if night_summary is not None and night_summary.detection_count > 0:
        any_detected = True
        vru_labels = {"person", "bicycle", "motorcycle", "cow", "dog", "horse", "sheep"}
        vru_hits = sum(cnt for lbl, cnt in night_summary.class_counts.items() if lbl.lower() in vru_labels)
        score_parts += min(30.0, vru_hits * 12.0 + (night_summary.detection_count - vru_hits) * 4.0)

    if field_hazard_reports_count is not None and field_hazard_reports_count > 0:
        any_detected = True
        score_parts += min(35.0, field_hazard_reports_count * 12.0)

    if edge_erosion_detected is True:
        any_detected = True
        score_parts += 20.0

    # When detector ran on an image with 0 detections and no field reports, risk is low *for that snapshot only*
    if not any_detected:
        if det_status == "evaluated" or night_summary is not None or (field_hazard_reports_count == 0 and det_status != "model_unavailable"):
            hazard_score: Optional[float] = 0.0
            status: str = "no_hazards_detected_in_observation"
        else:
            hazard_score = None
            status = "unknown_not_assessed"
    else:
        hazard_score = round(_clamp(score_parts), 2)
        status = "hazards_detected"

    notes.append("Transient snapshot only: does NOT rewrite historical passport_risk_score or road_risk_score.")

    return CurrentHazardAssessmentOutput(
        status=status,  # type: ignore[arg-type]
        observation_scope=scope,
        hazard_risk_score=hazard_score,
        pothole_detector_status=det_status,  # type: ignore[arg-type]
        pothole_count=pothole_count,
        high_confidence_pothole_count=high_conf_count,
        max_pothole_confidence=max_conf,
        total_bbox_area_ratio=total_area_ratio,
        pothole_detections=detections,
        pothole_model_format=model_format,
        nighttime_road_users=night_summary,
        field_hazard_reports_count=field_hazard_reports_count,
        field_hazard_report_types=report_types,
        edge_erosion_detected=edge_erosion_detected,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# 4. Weather Assessment (Strictly Separated from Lighting)
# ---------------------------------------------------------------------------


def calculate_weather_assessment(
    *,
    verified_weather: Optional[VerifiedWeatherInput] = None,
    weather_assessment_result: Optional[Any] = None,
    weather_model_status: Optional[str] = None,
    weather_model_note: Optional[str] = None,
) -> WeatherAssessmentOutput:
    """Assess weather strictly from verified metadata or Random Forest classifier."""
    # Priority 1: Externally verified weather metadata
    if verified_weather is not None and verified_weather.is_verified:
        w_cls = verified_weather.weather_class
        return WeatherAssessmentOutput(
            status="verified",
            weather_class=w_cls,
            is_verified=True,
            source_type=WeatherSourceType.VERIFIED_METADATA,
            model_name=None,
            confidence=1.0,
            probabilities=None,
            weather_risk_score=WEATHER_RISK_SCORES.get(w_cls),
            advisory_speed_multiplier=WEATHER_ADVISORY_MULTIPLIERS.get(w_cls),
            provenance_note=(
                f"Verified weather label '{w_cls}' from source '{verified_weather.source_reference}'."
            ),
        )

    # Priority 2: Random Forest weather classifier output (VisibilityAssessmentResult)
    if weather_assessment_result is not None:
        raw_cls = _get_attr(weather_assessment_result, "weather_class")
        w_str = raw_cls.value if hasattr(raw_cls, "value") else str(raw_cls or "unknown").strip().lower()
        if w_str == "day_clear":
            w_str = "clear"
        if w_str not in {"clear", "foggy", "rainy"}:
            w_str = "unknown"

        conf = _get_attr(weather_assessment_result, "weather_confidence")
        conf_f = round(float(conf), 4) if _is_finite_number(conf) else None
        probs_raw = _get_attr(weather_assessment_result, "weather_probabilities")
        probs = {str(k): round(float(v), 4) for k, v in probs_raw.items()} if isinstance(probs_raw, Mapping) else None
        base_risk = WEATHER_RISK_SCORES.get(w_str)
        # Scale risk index modestly by prediction confidence only when known
        risk_val = round(base_risk, 2) if base_risk is not None else None
        mult = WEATHER_ADVISORY_MULTIPLIERS.get(w_str)
        model_name = _get_attr(weather_assessment_result, "model_name") or "random_forest_weather_classifier"

        if w_str == "unknown":
            return WeatherAssessmentOutput(
                status="unavailable",
                weather_class="unknown",
                is_verified=False,
                source_type=WeatherSourceType.RANDOM_FOREST_CLASSIFIER,
                model_name=model_name,
                confidence=conf_f,
                probabilities=probs,
                weather_risk_score=None,
                advisory_speed_multiplier=None,
                provenance_note="Weather classifier returned unrecognized label; kept 'unknown'.",
            )

        return WeatherAssessmentOutput(
            status="ml_predicted_unverified",
            weather_class=w_str,  # type: ignore[arg-type]
            is_verified=False,
            source_type=WeatherSourceType.RANDOM_FOREST_CLASSIFIER,
            model_name=model_name,
            confidence=conf_f,
            probabilities=probs,
            weather_risk_score=risk_val,
            advisory_speed_multiplier=mult,
            provenance_note=(
                f"Predicted by {model_name} (confidence={conf_f if conf_f is not None else 'N/A'}); "
                "unverified ML estimate (cross-source generalization caveats apply for fog)."
            ),
        )

    # Priority 3: Unavailable (never fabricate "clear"!)
    note = weather_model_note or (
        "Weather classification model artifact is unavailable; weather kept 'unknown' and NOT assumed clear."
        if weather_model_status == "model_unavailable"
        else "No verified weather observation or weather classifier output provided; weather kept 'unknown'."
    )
    return WeatherAssessmentOutput(
        status="unavailable",
        weather_class="unknown",
        is_verified=False,
        source_type=WeatherSourceType.NONE,
        model_name=None,
        confidence=None,
        probabilities=None,
        weather_risk_score=None,
        advisory_speed_multiplier=None,
        provenance_note=note,
    )


# ---------------------------------------------------------------------------
# 5. Visibility Assessment (Lighting + OpenCV Screening + Image Indicators)
# ---------------------------------------------------------------------------


def calculate_visibility_assessment(
    *,
    lighting_input: Optional[LightingClassificationInput] = None,
    weather_assessment_result: Optional[Any] = None,
    weather_assessment: Optional[WeatherAssessmentOutput] = None,
    image_quality_features: Optional[ImageQualityFeatures] = None,
    low_light_screening_result: Optional[Any] = None,
    faded_sign_detected: Optional[bool] = None,
) -> VisibilityAssessmentOutput:
    """Combine separated lighting classification, OpenCV screening, and visibility indicators.

    OpenCV brightness/contrast metrics are strictly uncertified image-quality proxies
    and NEVER promote ``lighting_class`` to a verified ``"night"`` label.
    """
    notes: list[str] = []

    # --- A. Lighting Classification (strictly separated from OpenCV screening) ---
    if lighting_input is not None:
        l_cls = lighting_input.lighting_class
        if l_cls == "unknown":
            lighting_out = LightingAssessmentOutput(
                lighting_class="unknown",
                status="unavailable",
                is_verified=False,
                source_type=lighting_input.source_type,
                model_name=lighting_input.model_name,
                confidence=lighting_input.confidence,
                provenance_note="Lighting classification returned 'unknown'; not inferred from image brightness.",
            )
        elif lighting_input.is_verified and lighting_input.source_type == LightingSourceType.VERIFIED_METADATA:
            lighting_out = LightingAssessmentOutput(
                lighting_class=l_cls,
                status="verified",
                is_verified=True,
                source_type=LightingSourceType.VERIFIED_METADATA,
                model_name=lighting_input.model_name,
                confidence=1.0,
                provenance_note=(
                    f"Verified lighting label '{l_cls}' from source '{lighting_input.source_reference or 'metadata'}'."
                ),
            )
        else:
            lighting_out = LightingAssessmentOutput(
                lighting_class=l_cls,
                status="ml_predicted_unverified",
                is_verified=False,
                source_type=lighting_input.source_type,
                model_name=lighting_input.model_name or "day_night_classifier",
                confidence=lighting_input.confidence,
                provenance_note=(
                    f"ML day/night prediction '{l_cls}' (model={lighting_input.model_name or 'day_night_classifier'}, "
                    f"confidence={lighting_input.confidence if lighting_input.confidence is not None else 'N/A'}); "
                    "unverified estimate."
                ),
            )
    elif weather_assessment_result is not None and _get_attr(weather_assessment_result, "is_lighting_verified", False):
        raw_l = _get_attr(weather_assessment_result, "lighting")
        l_str = raw_l.value if hasattr(raw_l, "value") else str(raw_l or "unknown")
        lighting_out = LightingAssessmentOutput(
            lighting_class=l_str if l_str in {"day", "night"} else "unknown",  # type: ignore[arg-type]
            status="verified" if l_str in {"day", "night"} else "unavailable",
            is_verified=l_str in {"day", "night"},
            source_type=LightingSourceType.VERIFIED_METADATA,
            confidence=1.0 if l_str in {"day", "night"} else None,
            provenance_note=str(_get_attr(weather_assessment_result, "lighting_provenance") or "Verified source label."),
        )
    else:
        lighting_out = LightingAssessmentOutput(
            lighting_class="unknown",
            status="unavailable",
            is_verified=False,
            source_type=LightingSourceType.NONE,
            confidence=None,
            provenance_note=(
                "No verified lighting metadata or trained day/night classifier output supplied; "
                "lighting kept 'unknown' (OpenCV brightness screening does NOT substitute for verified day/night labels)."
            ),
        )

    # --- B. OpenCV Image-Quality Features ---
    features: Optional[ImageQualityFeatures] = image_quality_features
    if features is None and weather_assessment_result is not None:
        raw_f = _get_attr(weather_assessment_result, "image_quality")
        if isinstance(raw_f, ImageQualityFeatures):
            features = raw_f

    opencv_out: Optional[OpenCVVisibilityIndicators] = None
    if features is not None:
        opencv_out = OpenCVVisibilityIndicators(
            orig_width=features.orig_width,
            orig_height=features.orig_height,
            mean_luminance=features.mean_luminance,
            std_luminance=features.std_luminance,
            p5_luminance=features.p5_luminance,
            p95_luminance=features.p95_luminance,
            michelson_contrast=features.michelson_contrast,
            rms_contrast=features.rms_contrast,
            laplacian_var=features.laplacian_var,
            sobel_edge_density=features.sobel_edge_density,
            dark_channel_mean=features.dark_channel_mean,
            dark_channel_p90=features.dark_channel_p90,
            mean_saturation=features.mean_saturation,
            std_saturation=features.std_saturation,
            blue_red_ratio=features.blue_red_ratio,
            gray_world_deviation=features.gray_world_deviation,
            low_visibility_index=features.low_visibility_index,
        )

    # --- C. OpenCV Low-Light Screening ---
    raw_screen = low_light_screening_result
    if raw_screen is None and weather_assessment_result is not None:
        raw_screen = _get_attr(weather_assessment_result, "nighttime_screening")
    if raw_screen is None and features is not None:
        raw_screen = compute_nighttime_screening_assessment(features)

    if raw_screen is not None:
        screen_status = _get_attr(raw_screen, "screening_status")
        screen_risk = _get_attr(raw_screen, "nighttime_risk_score")
        screen_notes = list(_get_attr(raw_screen, "screening_notes") or [])
        low_light_out = LowLightScreeningOutput(
            status="evaluated",
            screening_status=screen_status,
            nighttime_risk_score=round(float(screen_risk), 4) if _is_finite_number(screen_risk) else None,
            screening_notes=screen_notes,
        )
        notes.extend(screen_notes)
    else:
        low_light_out = LowLightScreeningOutput(
            status="unavailable",
            screening_status=None,
            nighttime_risk_score=None,
            screening_notes=["OpenCV low-light screening not evaluated (no image supplied)."],
        )

    # --- D. Interpretable Low-Visibility Risk Score (0-100) ---
    if features is not None:
        w_cls = weather_assessment.weather_class if weather_assessment and weather_assessment.weather_class != "unknown" else None
        w_conf = weather_assessment.confidence or 0.0 if weather_assessment and w_cls is not None else 0.0
        l_for_score = lighting_out.lighting_class if lighting_out.lighting_class in {"day", "night"} else None

        vis_score_obj = compute_interpretable_low_visibility_score(
            features=features,
            weather_class=w_cls,
            weather_confidence=w_conf,
            lighting=l_for_score,
        )
        vis_risk_100 = round(_clamp(vis_score_obj.score * 100.0), 2)
        vis_tier = vis_score_obj.tier
        contribs = {
            "haze_dark_channel": vis_score_obj.haze_dark_channel_contrib,
            "low_contrast": vis_score_obj.low_contrast_contrib,
            "low_saturation": vis_score_obj.low_saturation_contrib,
            "blur_degradation": vis_score_obj.blur_degradation_contrib,
            "weather_prior": vis_score_obj.weather_prior_contrib,
            "lighting_penalty": vis_score_obj.lighting_penalty_contrib,
        }
        notes.extend(vis_score_obj.reasons)
        status_vis = "assessed" if lighting_out.lighting_class != "unknown" else "partial"
    elif lighting_out.lighting_class != "unknown":
        vis_risk_100 = 50.0 if lighting_out.lighting_class == "night" else None
        vis_tier = "poor" if lighting_out.lighting_class == "night" else "unknown"
        contribs = None
        status_vis = "partial"
        notes.append("No OpenCV image metrics provided; visibility assessment reflects lighting label only.")
    else:
        vis_risk_100 = None
        vis_tier = "unknown"
        contribs = None
        status_vis = "unavailable"
        notes.append("No image quality metrics or lighting classification available; visibility kept 'unknown'.")

    if faded_sign_detected is True:
        notes.append("Faded signage reported; visibility risk requires signage inspection.")

    return VisibilityAssessmentOutput(
        status=status_vis,  # type: ignore[arg-type]
        visibility_risk_score=vis_risk_100,
        visibility_tier=vis_tier,  # type: ignore[arg-type]
        lighting=lighting_out,
        low_light_screening=low_light_out,
        opencv_indicators=opencv_out,
        component_contributions=contribs,
        faded_sign_detected=faded_sign_detected,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# 6. Multi-Stream Data Confidence
# ---------------------------------------------------------------------------


def calculate_data_confidence(
    passport: RoadSafetyPassport,
    speed_risk: SpeedRiskScoreOutput,
    hazard_assessment: CurrentHazardAssessmentOutput,
    weather_assessment: WeatherAssessmentOutput,
    visibility_assessment: VisibilityAssessmentOutput,
) -> DataConfidenceOutput:
    """Compute transparent confidence score across all 6 Blackspot Zero evidence streams.

    Missing or unverified streams strictly reduce ``overall_score``.
    """
    dq = passport.data_quality
    stream_scores: dict[str, Optional[float]] = {}
    available: list[str] = ["road_safety_passport"]
    missing: list[str] = []
    unverified_or_proxy: list[str] = []
    notes: list[str] = list(dq.confidence_reasons)

    # Stream 1: Road Safety Passport
    stream_scores["road_safety_passport"] = round(dq.confidence_score, 4)

    # Stream 2: Speed Telemetry
    if speed_risk.dynamic_speed_available:
        available.append("speed_telemetry")
        s_score = 0.80
        if speed_risk.legal_limit_status == "VERIFIED":
            s_score += 0.10
        else:
            unverified_or_proxy.append("legal_speed_limit")
        if speed_risk.advisory_is_officially_certified:
            s_score += 0.10
        else:
            unverified_or_proxy.append("advisory_speed_estimate")
        stream_scores["speed_telemetry"] = round(min(1.0, s_score), 4)
    else:
        missing.append("speed_telemetry")
        stream_scores["speed_telemetry"] = None
        notes.append("Live GPS speed telemetry missing; lowers overall confidence.")

    # Stream 3: Pothole Detection
    if hazard_assessment.pothole_detector_status == "evaluated":
        available.append("pothole_detection")
        stream_scores["pothole_detection"] = 0.85
    elif hazard_assessment.pothole_detector_status == "model_unavailable":
        missing.append("pothole_detection")
        stream_scores["pothole_detection"] = None
        notes.append("Pothole detection model unavailable; lowers overall confidence.")
    else:
        missing.append("pothole_detection")
        stream_scores["pothole_detection"] = None
        notes.append("No pothole detection image evaluated.")

    # Stream 4: Weather Classification
    if weather_assessment.status == "verified":
        available.append("weather_classification")
        stream_scores["weather_classification"] = 1.0
    elif weather_assessment.status == "ml_predicted_unverified":
        available.append("weather_classification")
        unverified_or_proxy.append("weather_classification")
        w_conf = weather_assessment.confidence if weather_assessment.confidence is not None else 0.5
        stream_scores["weather_classification"] = round(max(0.35, min(0.85, w_conf * 0.85)), 4)
        notes.append("Weather is ML-predicted (unverified metadata).")
    else:
        missing.append("weather_classification")
        stream_scores["weather_classification"] = None
        notes.append("Weather classification unavailable; lowers overall confidence.")

    # Stream 5: Lighting Classification (Day/Night)
    if visibility_assessment.lighting.status == "verified":
        available.append("lighting_classification")
        stream_scores["lighting_classification"] = 1.0
    elif visibility_assessment.lighting.status == "ml_predicted_unverified":
        available.append("lighting_classification")
        unverified_or_proxy.append("lighting_classification")
        l_conf = visibility_assessment.lighting.confidence if visibility_assessment.lighting.confidence is not None else 0.5
        stream_scores["lighting_classification"] = round(max(0.35, min(0.85, l_conf * 0.85)), 4)
        notes.append("Day/night lighting is ML-predicted (unverified metadata).")
    else:
        missing.append("lighting_classification")
        stream_scores["lighting_classification"] = None
        notes.append("Verified lighting classification unavailable; lowers overall confidence.")

    # Stream 6: OpenCV Visibility Screening (always marked as uncertified proxy)
    if visibility_assessment.opencv_indicators is not None:
        available.append("opencv_visibility_screening")
        unverified_or_proxy.append("opencv_visibility_screening")
        stream_scores["opencv_visibility_screening"] = 0.65
        notes.append("OpenCV visibility metrics are uncertified image-quality proxies.")
    else:
        missing.append("opencv_visibility_screening")
        stream_scores["opencv_visibility_screening"] = None
        notes.append("OpenCV image-quality visibility screening not provided.")

    # Weighted confidence over ALL streams (missing streams contribute 0 to confidence!)
    total_w = sum(STREAM_CONFIDENCE_WEIGHTS.values())
    weighted_sum = sum(
        (stream_scores[k] or 0.0) * w for k, w in STREAM_CONFIDENCE_WEIGHTS.items()
    )
    overall = round(max(0.0, min(1.0, weighted_sum / total_w)), 4)

    if overall >= 0.80 and len(missing) == 0:
        level = ConfidenceLevel.HIGH
    elif overall >= 0.50:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW

    return DataConfidenceOutput(
        overall_score=overall,
        level=level,
        passport_completeness_score=round(dq.completeness_score, 4),
        stream_scores=stream_scores,
        available_streams=available,
        missing_streams=missing,
        unverified_or_proxy_streams=list(dict.fromkeys(unverified_or_proxy)),
        missing_passport_fields=list(dq.missing_fields),
        unknown_or_imputed_passport_fields=list(dq.unknown_or_imputed_fields),
        confidence_notes=notes,
    )


# ---------------------------------------------------------------------------
# 7. Explainable Recommendations via Module 4 Intervention Optimizer
# ---------------------------------------------------------------------------


def build_explainable_recommendations(
    passport: RoadSafetyPassport,
    speed_risk: SpeedRiskScoreOutput,
    hazard_assessment: CurrentHazardAssessmentOutput,
    weather_assessment: WeatherAssessmentOutput,
    visibility_assessment: VisibilityAssessmentOutput,
    data_confidence: DataConfidenceOutput,
    *,
    custom_costs: Optional[Mapping[InterventionCategory, CostScheduleEntry]] = None,
    budget_inr: Optional[float] = None,
) -> RecommendedInterventionsOutput:
    """Connect separated risk outputs to Module 4's Intervention Optimizer & flag data gaps."""
    attrs = passport.attributes

    # Only populate live sub-inputs when actually evaluated (no invented zeros!)
    speed_input: Optional[SpeedRiskInput] = None
    if speed_risk.dynamic_speed_available:
        speed_input = SpeedRiskInput(
            observed_speed_kmph=speed_risk.observed_speed_kmph,
            advisory_speed_kmph=speed_risk.active_advisory_speed_kmph,
            excess_speed_kmph=speed_risk.advisory_excess_kmph,
            compatibility_status=speed_risk.compatibility_status
            if speed_risk.compatibility_status in {"SAFE", "CAUTION", "UNSAFE_MODERATE", "UNSAFE_CRITICAL"}
            else None,
            harsh_braking_events_7d=speed_risk.harsh_braking_events_7d or 0,
            speed_warnings_count=speed_risk.high_risk_curve_approaches_count or 0,
            has_speed_geometry_mismatch=bool(
                speed_risk.has_static_design_mismatch or speed_risk.has_dynamic_speed_mismatch
            ),
        )

    vis_input: Optional[VisibilityFindingsInput] = None
    has_vis_data = (
        visibility_assessment.opencv_indicators is not None
        or visibility_assessment.lighting.lighting_class != "unknown"
        or weather_assessment.weather_class != "unknown"
        or visibility_assessment.faded_sign_detected is True
    )
    if has_vis_data:
        w_label: Optional[str] = None
        if visibility_assessment.lighting.lighting_class == "night":
            if weather_assessment.weather_class == "rainy":
                w_label = "night_rainy"
            elif weather_assessment.weather_class == "foggy":
                w_label = "night_foggy"
            else:
                w_label = "night"
        elif weather_assessment.weather_class != "unknown":
            w_label = weather_assessment.weather_class

        low_vis_idx = (
            visibility_assessment.visibility_risk_score / 100.0
            if visibility_assessment.visibility_risk_score is not None
            else None
        )
        poor_night = (
            visibility_assessment.lighting.lighting_class == "night"
            or (
                visibility_assessment.low_light_screening.screening_status == "likely_nighttime_or_low_light"
                and (visibility_assessment.low_light_screening.nighttime_risk_score or 0.0) >= 0.55
            )
        )
        vis_input = VisibilityFindingsInput(
            weather_class=w_label,
            low_visibility_index=round(low_vis_idx, 4) if low_vis_idx is not None else None,
            mean_luminance=visibility_assessment.opencv_indicators.mean_luminance
            if visibility_assessment.opencv_indicators
            else None,
            michelson_contrast=visibility_assessment.opencv_indicators.michelson_contrast
            if visibility_assessment.opencv_indicators
            else None,
            dark_channel_mean=visibility_assessment.opencv_indicators.dark_channel_mean
            if visibility_assessment.opencv_indicators
            else None,
            faded_sign_detected=bool(visibility_assessment.faded_sign_detected),
            poor_night_lighting=poor_night,
        )

    surf_input: Optional[SurfaceDamageInput] = None
    if hazard_assessment.pothole_detector_status == "evaluated" or hazard_assessment.edge_erosion_detected is not None:
        surf_input = SurfaceDamageInput(
            pothole_count=hazard_assessment.pothole_count or 0,
            high_severity_pothole_count=hazard_assessment.high_confidence_pothole_count or 0,
            max_detection_confidence=hazard_assessment.max_pothole_confidence,
            edge_erosion_detected=bool(hazard_assessment.edge_erosion_detected),
            surface_condition=attrs.surface_clean,
        )
    elif attrs.surface_clean is not None:
        surf_input = SurfaceDamageInput(surface_condition=attrs.surface_clean)

    assessment_in = RoadAssessmentInput(
        er_id=passport.identifiers.ER_ID,
        passport=passport,
        speed_risk=speed_input,
        visibility_findings=vis_input,
        surface_damage=surf_input,
        exposure=ExposureInput(
            school_zone_flag=attrs.school_zone_flag,
            edu_pmgsy_250m=attrs.edu_pmgsy_250m,
            osm_edu_150m=attrs.osm_edu_150m,
            nearest_habitation_m=attrs.nearest_habitation_m,
            habitations_250m=attrs.habitations_250m,
            pop_within_250m=attrs.pop_within_250m,
            total_facilities_250m=attrs.total_facilities_250m,
            transport_admin_250m=attrs.transport_admin_250m,
            medical_250m=attrs.medical_250m,
        ),
    )

    selected_count: Optional[int] = None
    deferred_count: Optional[int] = None
    if budget_inr is not None:
        plan = optimize_action_plan(
            [assessment_in],
            budget_inr=budget_inr,
            custom_costs=custom_costs,
            strategy=OptimizationStrategy.KNAPSACK_PRIORITY,
            allow_multiple_per_road=True,
        )
        candidates = [*plan.selected_actions, *plan.deferred_actions]
        selected_count = plan.selected_count
        deferred_count = plan.deferred_count
        has_illustrative = plan.has_illustrative_costs
        cost_disclaimer = plan.cost_disclaimer
    else:
        candidates = map_deficiencies_to_interventions(assessment_in, custom_costs=custom_costs)
        has_illustrative = any(c.estimated_cost.is_illustrative for c in candidates) if candidates else True
        cost_disclaimer = ILLUSTRATIVE_COST_DISCLAIMER

    # Explicit actions to close missing/unverified evidence gaps
    missing_actions: list[MissingEvidenceAction] = []
    if "speed_telemetry" in data_confidence.missing_streams:
        missing_actions.append(
            MissingEvidenceAction(
                stream="speed_telemetry",
                severity="medium",
                action="Collect live GPS speed observations along this segment.",
                reason="Dynamic speed-geometry compatibility cannot be verified without observed vehicle speed.",
            )
        )
    if hazard_assessment.pothole_detector_status != "evaluated":
        missing_actions.append(
            MissingEvidenceAction(
                stream="pothole_detection",
                severity="high" if hazard_assessment.pothole_detector_status == "model_unavailable" else "medium",
                action="Run field pavement inspection or supply road imagery with an active pothole detector.",
                reason=(
                    "Pothole detection model was unavailable."
                    if hazard_assessment.pothole_detector_status == "model_unavailable"
                    else "No road image was supplied for pothole detection."
                ),
            )
        )
    if weather_assessment.status == "unavailable":
        missing_actions.append(
            MissingEvidenceAction(
                stream="weather_classification",
                severity="medium",
                action="Provide verified weather metadata or run the trained weather classifier.",
                reason="Weather is unknown and is NOT assumed clear.",
            )
        )
    if visibility_assessment.lighting.status == "unavailable":
        missing_actions.append(
            MissingEvidenceAction(
                stream="lighting_classification",
                severity="medium",
                action="Record verified day/night metadata or run a validated day/night classifier.",
                reason="OpenCV brightness screening cannot substitute for verified lighting classification.",
            )
        )
    if data_confidence.missing_passport_fields or "surface_condition" in data_confidence.unknown_or_imputed_passport_fields:
        missing_actions.append(
            MissingEvidenceAction(
                stream="road_safety_passport",
                severity="medium",
                action="Complete field verification of missing or unknown Road Safety Passport fields.",
                reason=(
                    f"Missing fields: {', '.join(data_confidence.missing_passport_fields) or 'none'}; "
                    f"unknown/imputed: {', '.join(data_confidence.unknown_or_imputed_passport_fields) or 'none'}."
                ),
            )
        )

    return RecommendedInterventionsOutput(
        total_recommendations=len(candidates),
        static_passport_intervention=passport.intervention,
        items=candidates,
        missing_evidence_actions=missing_actions,
        budget_inr=budget_inr,
        selected_count=selected_count,
        deferred_count=deferred_count,
        has_illustrative_costs=has_illustrative,
        cost_disclaimer=cost_disclaimer,
    )
