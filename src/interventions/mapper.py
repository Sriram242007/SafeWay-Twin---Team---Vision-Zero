"""Deficiency extraction and engineering inspection mapping for Module 4."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from src.risk_engine.passport_models import ConfidenceLevel, RiskTier

from .catalog import (
    DEFAULT_INTERVENTION_CATALOG,
    build_cost_estimate,
    build_feasibility_assessment,
)
from .models import (
    CandidateIntervention,
    CostScheduleEntry,
    DesignRiskInput,
    ExposureInput,
    InterventionCategory,
    InterventionDataConfidence,
    PriorityTier,
    RoadAssessmentInput,
    RoadDeficiency,
    SafetyPriorityAssessment,
    SpeedRiskInput,
    SurfaceDamageInput,
    VisibilityFindingsInput,
)


def speed_input_from_evaluation(eval_result: Any) -> SpeedRiskInput:
    """Adapt a Module 2 ``SegmentEvaluationResult`` (or compatible dict) into ``SpeedRiskInput``."""
    if isinstance(eval_result, dict):
        comp = eval_result.get("speed_comparison", eval_result)
        mismatch = eval_result.get("speed_geometry_mismatch", {})
        warnings = eval_result.get("warnings", [])
        compat = eval_result.get("overall_compatibility") or comp.get("compatibility_status")
    else:
        comp = getattr(eval_result, "speed_comparison", eval_result)
        mismatch = getattr(eval_result, "speed_geometry_mismatch", None)
        warnings = getattr(eval_result, "warnings", [])
        compat = getattr(eval_result, "overall_compatibility", None)

    def _get(obj: Any, attr: str, default: Any = None) -> Any:
        return obj.get(attr, default) if isinstance(obj, dict) else getattr(obj, attr, default)

    compat_val = compat.value if hasattr(compat, "value") else (str(compat) if compat else None)
    return SpeedRiskInput(
        observed_speed_kmph=_get(comp, "observed_speed_kmph"),
        advisory_speed_kmph=_get(comp, "compared_advisory_speed_kmph") or _get(comp, "advisory_speed_kmph"),
        excess_speed_kmph=_get(comp, "weather_adjusted_excess_kmph") or _get(comp, "advisory_excess_kmph"),
        compatibility_status=compat_val,
        speed_warnings_count=len(warnings) if warnings is not None else 0,
        has_speed_geometry_mismatch=_get(mismatch, "has_static_design_mismatch")
        or _get(mismatch, "has_dynamic_speed_mismatch")
        if mismatch is not None
        else None,
    )


def surface_input_from_pothole_detection(
    detection_result: Any,
    *,
    surface_condition: Optional[str] = None,
    edge_erosion_detected: bool = False,
) -> SurfaceDamageInput:
    """Adapt a Module 3 ``PotholeDetectionResult`` (or dict) into ``SurfaceDamageInput``."""
    if isinstance(detection_result, dict):
        count = int(detection_result.get("pothole_count", 0))
        hazards = detection_result.get("hazards", [])
    else:
        count = int(getattr(detection_result, "pothole_count", 0))
        hazards = getattr(detection_result, "hazards", [])

    confs: list[float] = []
    high_sev = 0
    for h in hazards:
        c = float(h.get("confidence", 0.0) if isinstance(h, dict) else getattr(h, "confidence", 0.0))
        confs.append(c)
        if c >= 0.75:
            high_sev += 1

    return SurfaceDamageInput(
        pothole_count=count,
        high_severity_pothole_count=high_sev,
        max_detection_confidence=max(confs) if confs else None,
        edge_erosion_detected=edge_erosion_detected,
        surface_condition=surface_condition,
    )


def detect_road_deficiencies(assessment: RoadAssessmentInput) -> list[RoadDeficiency]:
    """Identify explicit safety deficiencies across all available evidence streams."""
    deficiencies: list[RoadDeficiency] = []
    design = assessment.design_risk or DesignRiskInput()
    speed = assessment.speed_risk or SpeedRiskInput()
    vis = assessment.visibility_findings or VisibilityFindingsInput()
    surf = assessment.surface_damage or SurfaceDamageInput()
    exp = assessment.exposure or ExposureInput()

    # 1. Horizontal alignment & curve deficiencies
    hairpins = design.hairpin_count or 0
    sharps = design.sharp_curve_count or 0
    min_r = design.min_curve_radius_m
    sinuosity = design.sinuosity or 1.0
    if hairpins > 0 or sharps >= 5 or (min_r is not None and min_r < 35.0):
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="SEVERE_CURVE_OR_HAIRPIN",
                domain="Design Geometry",
                severity="critical" if (hairpins > 0 and sharps >= 5) or (min_r is not None and min_r < 20.0) else "high",
                evidence_summary=(
                    f"{sharps} sharp curve(s), {hairpins} hairpin(s)"
                    + (f", min curve radius {min_r:.1f} m" if min_r is not None else "")
                    + "."
                ),
            )
        )
    elif sharps > 0 or (min_r is not None and min_r < 80.0) or sinuosity >= 1.25:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="MODERATE_CURVE_DEFICIENCY",
                domain="Design Geometry",
                severity="moderate",
                evidence_summary=(
                    f"{sharps} sharp curve(s), sinuosity {sinuosity:.2f}"
                    + (f", min curve radius {min_r:.1f} m" if min_r is not None else "")
                    + "."
                ),
            )
        )

    # 2. Static speed-geometry mismatch
    gap = design.speed_geometry_gap_kmph or 0.0
    ratio = design.speed_incompatibility_ratio or 0.0
    if gap >= 10.0 or ratio >= 0.20 or speed.has_speed_geometry_mismatch:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="STATIC_SPEED_GEOMETRY_MISMATCH",
                domain="Speed-Geometry Design",
                severity="critical" if gap >= 25.0 else "high",
                evidence_summary=(
                    f"Speed-geometry gap {gap:.1f} km/h (incompatibility ratio {ratio:.2f})."
                ),
            )
        )

    # 3. Dynamic speed risk / harsh braking
    compat = (speed.compatibility_status or "").strip().upper()
    excess = speed.excess_speed_kmph or 0.0
    if compat in {"UNSAFE_CRITICAL", "UNSAFE_MODERATE", "CAUTION"} or excess > 0.0 or speed.harsh_braking_events_7d >= 2:
        sev = "critical" if compat == "UNSAFE_CRITICAL" or excess >= 18.0 else ("high" if compat == "UNSAFE_MODERATE" or excess >= 8.0 else "moderate")
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="DYNAMIC_SPEED_EXCESS",
                domain="Speed Risk",
                severity=sev,
                evidence_summary=(
                    f"Compatibility='{compat or 'observed_excess'}', excess={excess:.1f} km/h, "
                    f"harsh_braking_7d={speed.harsh_braking_events_7d}."
                ),
            )
        )

    # 4. Visibility & low-light findings
    lvi = vis.low_visibility_index or 0.0
    w_cls = (vis.weather_class or "").strip().lower()
    if (
        lvi >= 0.45
        or w_cls in {"foggy", "night", "night_rainy", "night_foggy", "rainy"}
        or vis.poor_night_lighting
        or vis.faded_sign_detected
    ):
        sev = "critical" if lvi >= 0.70 or w_cls in {"night_foggy", "night_rainy"} else "high"
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="LOW_VISIBILITY_OR_NIGHT_HAZARD",
                domain="Visibility Findings",
                severity=sev,
                evidence_summary=(
                    f"weather='{vis.weather_class or 'unspecified'}', "
                    f"low_visibility_index={lvi:.2f}, poor_night_lighting={vis.poor_night_lighting}, "
                    f"faded_sign_detected={vis.faded_sign_detected}."
                ),
            )
        )

    # 5. Surface damage detections & unpaved surface risk
    if surf.pothole_count > 0 or surf.edge_erosion_detected:
        sev = "critical" if surf.high_severity_pothole_count >= 2 or surf.pothole_count >= 5 else "high"
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="POTHOLE_OR_SURFACE_DAMAGE",
                domain="Surface Damage",
                severity=sev,
                evidence_summary=(
                    f"{surf.pothole_count} pothole detection(s) "
                    f"(high_severity={surf.high_severity_pothole_count}), "
                    f"edge_erosion={surf.edge_erosion_detected}."
                ),
            )
        )

    surface_str = (surf.surface_condition or design.surface_clean or "").strip().lower()
    if surface_str == "unpaved":
        road_cat = (design.road_category or "").strip().upper()
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="UNPAVED_SURFACE_RISK",
                domain="Surface Condition",
                severity="high" if road_cat in {"NH", "SH", "MDR", "RR(ODR)"} else "moderate",
                evidence_summary=f"Road surface is unpaved (category='{design.road_category or 'unspecified'}').",
            )
        )
    elif surface_str in {"unknown", ""}:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="UNKNOWN_SURFACE_CONDITION",
                domain="Data & Surface Gap",
                severity="unknown_risk",
                evidence_summary="Surface condition is unknown/unmatched; field verification needed rather than assuming paved.",
            )
        )

    # 6. Habitation & school exposure
    school_active = (exp.school_zone_flag == 1) or ((exp.edu_pmgsy_250m or 0) > 0) or ((exp.osm_edu_150m or 0) > 0)
    if school_active:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="SCHOOL_ZONE_VRU_EXPOSURE",
                domain="Exposure",
                severity="high",
                evidence_summary=(
                    f"School zone active (PMGSY edu_250m={exp.edu_pmgsy_250m or 0}, "
                    f"HOTOSM edu_150m={exp.osm_edu_150m or 0})."
                ),
            )
        )

    pop = exp.pop_within_250m or 0.0
    habs = exp.habitations_250m or 0
    if pop >= 300.0 or habs >= 2 or (exp.nearest_habitation_m is not None and exp.nearest_habitation_m <= 50.0):
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="HABITATION_VRU_EXPOSURE",
                domain="Exposure",
                severity="high" if pop >= 1000.0 else "moderate",
                evidence_summary=(
                    f"Population within 250m={int(round(pop))}, habitations_250m={habs}, "
                    f"nearest_habitation_m={exp.nearest_habitation_m}."
                ),
            )
        )

    fac_total = exp.total_facilities_250m or 0
    trans_fac = exp.transport_admin_250m or 0
    if fac_total >= 2 or trans_fac >= 1:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="FACILITY_AND_JUNCTION_ACTIVITY",
                domain="Exposure & Access",
                severity="moderate",
                evidence_summary=f"{fac_total} facility/access points within 250m (Transport/Admin={trans_fac}).",
            )
        )

    # 7. Baseline passport risk tier (including unknown tier never classified as safe)
    if design.risk_tier in {RiskTier.CRITICAL, RiskTier.HIGH, RiskTier.UNKNOWN}:
        deficiencies.append(
            RoadDeficiency(
                deficiency_code="ELEVATED_OR_UNKNOWN_PASSPORT_RISK",
                domain="Road Safety Passport",
                severity="critical" if design.risk_tier == RiskTier.CRITICAL else ("unknown_risk" if design.risk_tier == RiskTier.UNKNOWN else "high"),
                evidence_summary=(
                    f"Passport risk_tier='{design.risk_tier.value}'"
                    + (f", score={design.passport_risk_score:.2f}" if design.passport_risk_score is not None else ", score missing")
                    + "."
                ),
            )
        )

    return deficiencies


def assess_intervention_data_confidence(assessment: RoadAssessmentInput) -> InterventionDataConfidence:
    """Compute Dimension 4 (Data Confidence) independently from safety priority and cost."""
    available_streams: list[str] = []
    missing_or_unknown: list[str] = []
    notes: list[str] = []

    if assessment.passport is not None:
        available_streams.append("road_safety_passport")
        dq = assessment.passport.data_quality
        base_conf = dq.confidence_score
        missing_or_unknown.extend(dq.missing_fields)
        missing_or_unknown.extend(dq.unknown_or_imputed_fields)
        notes.extend(dq.confidence_reasons)
    else:
        missing_or_unknown.append("road_safety_passport")
        base_conf = 0.50
        notes.append("Full Road Safety Passport object not attached; using supplied partial inputs.")

    if assessment.design_risk is not None:
        available_streams.append("design_risk")
        if assessment.design_risk.passport_risk_score is None:
            missing_or_unknown.append("passport_risk_score")
        if assessment.design_risk.risk_tier in {None, RiskTier.UNKNOWN}:
            missing_or_unknown.append("risk_tier")
    else:
        missing_or_unknown.append("design_risk")

    if assessment.speed_risk is not None:
        available_streams.append("speed_risk")
    else:
        missing_or_unknown.append("speed_risk_telemetry")
        notes.append("Dynamic speed telemetry not provided; relying on static design/advisory gap.")

    if assessment.visibility_findings is not None:
        available_streams.append("visibility_findings")
    else:
        missing_or_unknown.append("visibility_findings")
        notes.append("Camera/weather visibility findings not provided.")

    if assessment.surface_damage is not None:
        available_streams.append("surface_damage")
        surf_cond = (assessment.surface_damage.surface_condition or "").strip().lower()
        if surf_cond in {"unknown", ""}:
            if "surface_clean" not in missing_or_unknown:
                missing_or_unknown.append("surface_condition")
    else:
        missing_or_unknown.append("surface_damage_detections")

    if assessment.exposure is not None:
        available_streams.append("habitation_school_exposure")
    else:
        missing_or_unknown.append("habitation_school_exposure")

    # Combine passport confidence with multi-stream evidence availability
    stream_bonus = 0.04 * sum(
        1 for s in ("speed_risk", "visibility_findings", "surface_damage") if s in available_streams
    )
    stream_penalty = 0.05 * sum(
        1
        for s in ("design_risk", "habitation_school_exposure")
        if s not in available_streams
    )
    score = round(max(0.0, min(1.0, base_conf + stream_bonus - stream_penalty)), 4)

    if score >= 0.80:
        level = ConfidenceLevel.HIGH
    elif score >= 0.55:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW

    # Deduplicate missing_or_unknown while preserving order
    dedup_missing = list(dict.fromkeys(missing_or_unknown))
    return InterventionDataConfidence(
        confidence_score=score,
        confidence_level=level,
        available_input_streams=available_streams,
        missing_or_unknown_inputs=dedup_missing,
        confidence_notes=notes,
    )


def _compute_category_priority(
    category: InterventionCategory,
    assessment: RoadAssessmentInput,
    relevant_deficiencies: list[RoadDeficiency],
) -> SafetyPriorityAssessment:
    """Compute Dimension 1 (Safety Priority) purely from risk/deficiency signals (cost-independent)."""
    design = assessment.design_risk or DesignRiskInput()
    speed = assessment.speed_risk or SpeedRiskInput()
    vis = assessment.visibility_findings or VisibilityFindingsInput()
    surf = assessment.surface_damage or SurfaceDamageInput()
    exp = assessment.exposure or ExposureInput()

    base = (design.passport_risk_score or 30.0) * 0.45
    if design.risk_tier == RiskTier.UNKNOWN:
        # Unknown risk tier is never treated as safe; keeps elevated inspection priority
        base = max(base, 25.0)

    sev_pts = 0.0
    for d in relevant_deficiencies:
        if d.severity == "critical":
            sev_pts += 16.0
        elif d.severity == "high":
            sev_pts += 11.0
        elif d.severity == "unknown_risk":
            sev_pts += 7.0
        else:
            sev_pts += 6.0

    # Category-specific urgency weighting from observed signals
    cat_boost = 0.0
    if category == InterventionCategory.SPEED_MANAGEMENT_MEASURES:
        cat_boost += min(18.0, (speed.excess_speed_kmph or 0.0) * 0.6 + (design.speed_geometry_gap_kmph or 0.0) * 0.3)
        if exp.school_zone_flag == 1:
            cat_boost += 8.0
    elif category == InterventionCategory.SIGNAGE_IMPROVEMENTS:
        cat_boost += min(14.0, (design.sharp_curve_count or 0) * 1.5 + (design.speed_geometry_gap_kmph or 0.0) * 0.25)
        if vis.faded_sign_detected:
            cat_boost += 10.0
    elif category == InterventionCategory.REFLECTIVE_ROAD_STUDS:
        cat_boost += min(16.0, (vis.low_visibility_index or 0.0) * 15.0 + (design.hairpin_count or 0) * 4.0)
    elif category == InterventionCategory.LIGHTING_ASSESSMENT:
        cat_boost += min(18.0, (vis.low_visibility_index or 0.0) * 14.0 + (8.0 if vis.poor_night_lighting else 0.0))
        if (exp.pop_within_250m or 0.0) >= 500.0 or exp.school_zone_flag == 1:
            cat_boost += 7.0
    elif category == InterventionCategory.SHOULDER_IMPROVEMENT_ASSESSMENT:
        cat_boost += min(16.0, (exp.pop_within_250m or 0.0) / 250.0 + (6.0 if exp.school_zone_flag == 1 else 0.0))
        if surf.edge_erosion_detected:
            cat_boost += 8.0
    elif category == InterventionCategory.JUNCTION_AND_CURVE_SAFETY_REVIEW:
        cat_boost += min(18.0, (design.hairpin_count or 0) * 6.0 + (design.sharp_curve_count or 0) * 1.5 + (exp.total_facilities_250m or 0) * 2.0)
    elif category == InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT:
        cat_boost += min(22.0, surf.pothole_count * 4.0 + surf.high_severity_pothole_count * 4.0)
        if (surf.surface_condition or design.surface_clean or "").lower() == "unpaved":
            cat_boost += 8.0

    score = round(max(0.0, min(100.0, base + min(35.0, sev_pts) + cat_boost)), 2)

    if score >= 70.0:
        tier = PriorityTier.CRITICAL
    elif score >= 50.0:
        tier = PriorityTier.HIGH
    elif score >= 30.0:
        tier = PriorityTier.MEDIUM
    else:
        tier = PriorityTier.LOW

    codes = ", ".join(d.deficiency_code for d in relevant_deficiencies)
    rationale = (
        f"Priority score {score:.2f} ({tier.value}) driven by deficiencies: {codes}."
        if codes
        else f"Priority score {score:.2f} ({tier.value}) from baseline Passport risk context."
    )
    return SafetyPriorityAssessment(
        priority_score=score,
        priority_tier=tier,
        priority_rank=1,
        driving_deficiencies=relevant_deficiencies,
        priority_rationale=rationale,
    )


def map_deficiencies_to_interventions(
    assessment: RoadAssessmentInput,
    *,
    custom_costs: Mapping[InterventionCategory, CostScheduleEntry] | None = None,
) -> list[CandidateIntervention]:
    """Map deficiencies on a road segment to candidate engineering interventions."""
    deficiencies = detect_road_deficiencies(assessment)
    by_code = {d.deficiency_code: d for d in deficiencies}
    design = assessment.design_risk or DesignRiskInput()
    surf = assessment.surface_damage or SurfaceDamageInput()
    vis = assessment.visibility_findings or VisibilityFindingsInput()
    exp = assessment.exposure or ExposureInput()

    category_triggers: dict[InterventionCategory, list[RoadDeficiency]] = {}

    def _attach(cat: InterventionCategory, codes: list[str]) -> None:
        matched = [by_code[c] for c in codes if c in by_code]
        if matched:
            existing = category_triggers.setdefault(cat, [])
            seen = {d.deficiency_code for d in existing}
            for item in matched:
                if item.deficiency_code not in seen:
                    existing.append(item)
                    seen.add(item.deficiency_code)

    # Map deficiencies to Requirements 2-7 + surface damage repair
    _attach(
        InterventionCategory.SIGNAGE_IMPROVEMENTS,
        [
            "SEVERE_CURVE_OR_HAIRPIN",
            "MODERATE_CURVE_DEFICIENCY",
            "STATIC_SPEED_GEOMETRY_MISMATCH",
            "SCHOOL_ZONE_VRU_EXPOSURE",
            "ELEVATED_OR_UNKNOWN_PASSPORT_RISK",
        ],
    )
    if vis.faded_sign_detected and "LOW_VISIBILITY_OR_NIGHT_HAZARD" in by_code:
        _attach(InterventionCategory.SIGNAGE_IMPROVEMENTS, ["LOW_VISIBILITY_OR_NIGHT_HAZARD"])

    _attach(
        InterventionCategory.REFLECTIVE_ROAD_STUDS,
        [
            "SEVERE_CURVE_OR_HAIRPIN",
            "LOW_VISIBILITY_OR_NIGHT_HAZARD",
            "STATIC_SPEED_GEOMETRY_MISMATCH",
        ],
    )
    if (design.sinuosity or 1.0) >= 1.25 and "MODERATE_CURVE_DEFICIENCY" in by_code:
        _attach(InterventionCategory.REFLECTIVE_ROAD_STUDS, ["MODERATE_CURVE_DEFICIENCY"])

    # Lighting assessment when low visibility/night OR high VRU/school exposure
    if "LOW_VISIBILITY_OR_NIGHT_HAZARD" in by_code or "SCHOOL_ZONE_VRU_EXPOSURE" in by_code or (exp.pop_within_250m or 0.0) >= 500.0:
        _attach(
            InterventionCategory.LIGHTING_ASSESSMENT,
            [
                "LOW_VISIBILITY_OR_NIGHT_HAZARD",
                "SCHOOL_ZONE_VRU_EXPOSURE",
                "HABITATION_VRU_EXPOSURE",
            ],
        )

    # Shoulder improvement assessment when VRU exposure + surface/edge/risk issues
    if "HABITATION_VRU_EXPOSURE" in by_code or "SCHOOL_ZONE_VRU_EXPOSURE" in by_code or surf.edge_erosion_detected:
        _attach(
            InterventionCategory.SHOULDER_IMPROVEMENT_ASSESSMENT,
            [
                "HABITATION_VRU_EXPOSURE",
                "SCHOOL_ZONE_VRU_EXPOSURE",
                "POTHOLE_OR_SURFACE_DAMAGE",
                "UNPAVED_SURFACE_RISK",
                "FACILITY_AND_JUNCTION_ACTIVITY",
            ],
        )

    # Junction and curve safety review
    _attach(
        InterventionCategory.JUNCTION_AND_CURVE_SAFETY_REVIEW,
        [
            "SEVERE_CURVE_OR_HAIRPIN",
            "MODERATE_CURVE_DEFICIENCY",
            "FACILITY_AND_JUNCTION_ACTIVITY",
            "STATIC_SPEED_GEOMETRY_MISMATCH",
        ],
    )

    # Speed-management measures
    _attach(
        InterventionCategory.SPEED_MANAGEMENT_MEASURES,
        [
            "DYNAMIC_SPEED_EXCESS",
            "STATIC_SPEED_GEOMETRY_MISMATCH",
            "SCHOOL_ZONE_VRU_EXPOSURE",
        ],
    )

    # Surface damage repair assessment
    _attach(
        InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT,
        [
            "POTHOLE_OR_SURFACE_DAMAGE",
            "UNPAVED_SURFACE_RISK",
        ],
    )
    if "UNKNOWN_SURFACE_CONDITION" in by_code and "ELEVATED_OR_UNKNOWN_PASSPORT_RISK" in by_code:
        _attach(
            InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT,
            ["UNKNOWN_SURFACE_CONDITION", "ELEVATED_OR_UNKNOWN_PASSPORT_RISK"],
        )

    # Ensure even a low-deficiency road with an unknown risk tier gets an engineering inspection
    if not category_triggers and deficiencies:
        category_triggers[InterventionCategory.SIGNAGE_IMPROVEMENTS] = list(deficiencies)

    data_confidence = assess_intervention_data_confidence(assessment)
    candidates: list[CandidateIntervention] = []

    for category, matched_defs in category_triggers.items():
        spec = DEFAULT_INTERVENTION_CATALOG[category]
        safety_priority = _compute_category_priority(category, assessment, matched_defs)
        estimated_cost = build_cost_estimate(
            category,
            length_m=design.length_m,
            custom_costs=custom_costs,
        )
        feasibility = build_feasibility_assessment(
            category,
            surface_clean=surf.surface_condition or design.surface_clean,
            road_category=design.road_category,
            pothole_count=surf.pothole_count,
        )
        candidates.append(
            CandidateIntervention(
                er_id=assessment.er_id,
                drrp_road_id=assessment.drrp_road_id,
                road_name=assessment.road_name,
                district_id=assessment.district_id,
                category=category,
                title=spec.title,
                inspection_recommendation=spec.inspection_recommendation,
                proposed_countermeasure_scope=spec.proposed_countermeasure_scope,
                safety_priority=safety_priority,
                estimated_cost=estimated_cost,
                engineering_feasibility=feasibility,
                data_confidence=data_confidence,
            )
        )

    candidates.sort(
        key=lambda c: (-c.safety_priority.priority_score, c.er_id, c.category.value)
    )
    for idx, cand in enumerate(candidates, start=1):
        cand.safety_priority.priority_rank = idx

    return candidates
