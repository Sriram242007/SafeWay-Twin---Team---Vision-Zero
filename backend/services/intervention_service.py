"""Intervention listing and Module 4 budget-aware optimization service."""

from __future__ import annotations

from backend.db.road_store import RoadDataStore
from backend.schemas.interventions import (
    DeferredInterventionItem,
    InterventionOptimizeRequest,
    InterventionOptimizeResponse,
    SelectedInterventionItem,
)
from backend.schemas.roads import RoadListResponse
from backend.services.road_service import _record_to_list_item
from src.interventions import InterventionOptimizerService, RoadAssessmentInput
from src.risk_engine.passport_service import _record_to_passport


class InterventionApiService:
    """Connects RoadDataStore segments to Module 4's InterventionOptimizerService."""

    def __init__(self, road_store: RoadDataStore) -> None:
        self._road_store = road_store
        self._optimizer = InterventionOptimizerService()

    def list_interventions(
        self,
        *,
        district_id: int | None = None,
        risk_tier: str | None = None,
        limit: int = 50,
        offset: int = 0,
        include_geometry: bool = False,
    ) -> RoadListResponse:
        page = self._road_store.query_roads(
            district_id=district_id,
            risk_tier=risk_tier,
            exclude_routine_monitoring=True,
            limit=limit,
            offset=offset,
            include_geometry=include_geometry,
        )
        items = [_record_to_list_item(rec, include_geometry=include_geometry) for rec in page.records]
        return RoadListResponse(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            items=items,
        )

    def optimize(self, req: InterventionOptimizeRequest) -> InterventionOptimizeResponse:
        records = []
        if req.er_ids:
            seen: set[int] = set()
            for er_id in req.er_ids[: req.max_segments]:
                if er_id in seen:
                    continue
                seen.add(er_id)
                records.append(self._road_store.get_by_er_id(int(er_id)))
        else:
            # Query candidate segments sorted highest risk score first
            if req.prioritize_school_zones:
                school_page = self._road_store.query_roads(
                    district_id=req.district_id,
                    school_zone_only=True,
                    exclude_routine_monitoring=True,
                    limit=req.max_segments,
                    offset=0,
                    include_geometry=True,
                )
                records.extend(school_page.records)
            if len(records) < req.max_segments:
                general_page = self._road_store.query_roads(
                    district_id=req.district_id,
                    exclude_routine_monitoring=True,
                    limit=req.max_segments,
                    offset=0,
                    include_geometry=True,
                )
                seen_ids = {int(r["ER_ID"]) for r in records}
                for rec in general_page.records:
                    if int(rec["ER_ID"]) in seen_ids:
                        continue
                    records.append(rec)
                    seen_ids.add(int(rec["ER_ID"]))
                    if len(records) >= req.max_segments:
                        break

        if not records:
            raise ValueError("No eligible road segments matched the optimization filter criteria.")

        assessments: list[RoadAssessmentInput] = []
        passport_by_er_id = {}
        for rec in records:
            passport = _record_to_passport(rec, include_geometry=True)
            passport_by_er_id[passport.identifiers.ER_ID] = passport
            assessments.append(RoadAssessmentInput(er_id=passport.identifiers.ER_ID, passport=passport))

        plan = self._optimizer.optimize_budget(
            assessments,
            req.budget_inr,
            custom_costs=req.custom_costs,
            strategy=req.strategy,
            allow_multiple_per_road=req.allow_multiple_per_road,
        )

        selected_items: list[SelectedInterventionItem] = []
        for idx, action in enumerate(plan.selected_actions, start=1):
            p = passport_by_er_id[action.er_id]
            selected_items.append(
                SelectedInterventionItem(
                    priority_rank=idx,
                    er_id=action.er_id,
                    drrp_road_id=action.drrp_road_id,
                    road_name=action.road_name,
                    district_id=action.district_id,
                    risk_tier=p.risk_tier.value,
                    passport_risk_score=p.passport_risk_score,
                    intervention_type=action.category.value,
                    category=action.category,
                    title=action.title,
                    inspection_recommendation=action.inspection_recommendation,
                    estimated_cost_inr=action.estimated_cost.estimated_cost_inr,
                    expected_risk_reduction=None,
                    benefit_cost_ratio=None,
                    safety_priority=action.safety_priority,
                    estimated_cost=action.estimated_cost,
                    engineering_feasibility=action.engineering_feasibility,
                    data_confidence=action.data_confidence,
                )
            )

        deferred_items = [
            DeferredInterventionItem(
                priority_rank=d.safety_priority.priority_rank,
                er_id=d.er_id,
                road_name=d.road_name,
                category=d.category,
                title=d.title,
                priority_score=d.safety_priority.priority_score,
                estimated_cost_inr=d.estimated_cost.estimated_cost_inr,
                is_illustrative=d.estimated_cost.is_illustrative,
                deferral_reason=d.deferral_reason or "deferred_by_budget",
            )
            for d in plan.deferred_actions
        ]

        return InterventionOptimizeResponse(
            budget_inr=plan.budget_inr,
            allocated_inr=plan.allocated_inr,
            remaining_budget_inr=plan.remaining_budget_inr,
            budget_utilization_pct=plan.budget_utilization_pct,
            strategy=plan.strategy,
            allow_multiple_per_road=plan.allow_multiple_per_road,
            has_illustrative_costs=plan.has_illustrative_costs,
            cost_disclaimer=plan.cost_disclaimer,
            expected_risk_reduction_total=None,
            selected_interventions=selected_items,
            deferred_interventions=deferred_items,
            road_summaries=plan.road_summaries,
            optimization_notes=plan.optimization_notes,
        )
