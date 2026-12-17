"""Budget-aware candidate action plan optimization for Module 4."""

from __future__ import annotations

import math
from typing import Mapping

from .catalog import ILLUSTRATIVE_COST_DISCLAIMER
from .mapper import detect_road_deficiencies, map_deficiencies_to_interventions
from .models import (
    ActionPlanResult,
    CandidateIntervention,
    CostScheduleEntry,
    InterventionCategory,
    OptimizationStrategy,
    RoadAssessmentInput,
    RoadOptimizationSummary,
)


def _select_branch_and_bound(
    candidates: list[CandidateIntervention],
    budget_inr: float,
    *,
    allow_multiple_per_road: bool,
) -> set[int]:
    """Exact 0-1 priority-maximizing selection within budget for <= 28 candidates."""
    # Order by priority-to-cost efficiency (0-cost items first) for fast pruning
    indexed = list(enumerate(candidates))
    indexed.sort(
        key=lambda pair: (
            -(pair[1].safety_priority.priority_score / max(1.0, pair[1].estimated_cost.estimated_cost_inr)),
            -pair[1].safety_priority.priority_score,
            pair[1].er_id,
        )
    )

    n = len(indexed)
    best_value = -1.0
    best_cost = float("inf")
    best_indices: set[int] = set()
    chosen: list[int] = []
    used_roads: set[int] = set()

    def _upper_bound(pos: int, rem_budget: float, cur_val: float, cur_roads: set[int]) -> float:
        ub = cur_val
        rem = rem_budget
        seen_roads = set(cur_roads)
        for i in range(pos, n):
            _, item = indexed[i]
            if not allow_multiple_per_road and item.er_id in seen_roads:
                continue
            cost = item.estimated_cost.estimated_cost_inr
            val = item.safety_priority.priority_score
            if cost <= rem:
                ub += val
                rem -= cost
                if not allow_multiple_per_road:
                    seen_roads.add(item.er_id)
            else:
                if rem > 0.0 and cost > 0.0:
                    ub += val * (rem / cost)
                break
        return ub

    def _dfs(pos: int, cur_cost: float, cur_val: float) -> None:
        nonlocal best_value, best_cost, best_indices
        if cur_val > best_value + 1e-9 or (abs(cur_val - best_value) <= 1e-9 and cur_cost < best_cost):
            best_value = cur_val
            best_cost = cur_cost
            best_indices = set(chosen)
        if pos >= n:
            return
        rem_budget = budget_inr - cur_cost
        if _upper_bound(pos, rem_budget, cur_val, used_roads) <= best_value + 1e-9:
            return

        orig_idx, item = indexed[pos]
        item_cost = item.estimated_cost.estimated_cost_inr
        item_val = item.safety_priority.priority_score

        can_take = (cur_cost + item_cost <= budget_inr + 1e-9) and (
            allow_multiple_per_road or item.er_id not in used_roads
        )
        if can_take:
            chosen.append(orig_idx)
            added_road = False
            if not allow_multiple_per_road:
                used_roads.add(item.er_id)
                added_road = True
            _dfs(pos + 1, cur_cost + item_cost, cur_val + item_val)
            chosen.pop()
            if added_road:
                used_roads.remove(item.er_id)

        _dfs(pos + 1, cur_cost, cur_val)

    _dfs(0, 0.0, 0.0)
    return best_indices


def _select_greedy_priority(
    candidates: list[CandidateIntervention],
    budget_inr: float,
    *,
    allow_multiple_per_road: bool,
) -> set[int]:
    """Strict safety-priority-first greedy selection within budget."""
    selected: set[int] = set()
    used_roads: set[int] = set()
    spent = 0.0
    for idx, item in enumerate(candidates):
        if not allow_multiple_per_road and item.er_id in used_roads:
            continue
        cost = item.estimated_cost.estimated_cost_inr
        if spent + cost <= budget_inr + 1e-9:
            selected.add(idx)
            used_roads.add(item.er_id)
            spent += cost
    return selected


def _select_efficiency_greedy(
    candidates: list[CandidateIntervention],
    budget_inr: float,
    *,
    allow_multiple_per_road: bool,
) -> set[int]:
    """Fallback priority-per-rupee greedy selection for large candidate sets (> 28 items)."""
    ranked = sorted(
        enumerate(candidates),
        key=lambda pair: (
            -(pair[1].safety_priority.priority_score / max(1.0, pair[1].estimated_cost.estimated_cost_inr)),
            -pair[1].safety_priority.priority_score,
            pair[1].er_id,
        ),
    )
    selected: set[int] = set()
    used_roads: set[int] = set()
    spent = 0.0
    for orig_idx, item in ranked:
        if not allow_multiple_per_road and item.er_id in used_roads:
            continue
        cost = item.estimated_cost.estimated_cost_inr
        if spent + cost <= budget_inr + 1e-9:
            selected.add(orig_idx)
            used_roads.add(item.er_id)
            spent += cost
    return selected


def optimize_action_plan(
    assessments: list[RoadAssessmentInput],
    budget_inr: float,
    *,
    custom_costs: Mapping[InterventionCategory, CostScheduleEntry] | None = None,
    strategy: OptimizationStrategy = OptimizationStrategy.KNAPSACK_PRIORITY,
    allow_multiple_per_road: bool = True,
) -> ActionPlanResult:
    """Rank road deficiencies and select a budget-aware candidate action plan."""
    if math.isnan(budget_inr) or math.isinf(budget_inr) or budget_inr < 0.0:
        raise ValueError(f"budget_inr must be a finite non-negative number, got {budget_inr!r}.")
    if not assessments:
        raise ValueError("At least one RoadAssessmentInput is required to build an action plan.")

    seen_er_ids: set[int] = set()
    all_candidates: list[CandidateIntervention] = []
    road_deficiency_map: dict[int, list[str]] = {}

    for assessment in assessments:
        if assessment.er_id in seen_er_ids:
            raise ValueError(
                f"Duplicate RoadAssessmentInput for ER_ID={assessment.er_id}; pass one assessment per road."
            )
        seen_er_ids.add(assessment.er_id)
        road_deficiency_map[assessment.er_id] = [
            d.deficiency_code for d in detect_road_deficiencies(assessment)
        ]
        all_candidates.extend(
            map_deficiencies_to_interventions(assessment, custom_costs=custom_costs)
        )

    # Sort globally by safety priority (cost-independent)
    all_candidates.sort(
        key=lambda c: (-c.safety_priority.priority_score, c.er_id, c.category.value)
    )
    for rank, cand in enumerate(all_candidates, start=1):
        cand.safety_priority.priority_rank = rank

    if strategy == OptimizationStrategy.PRIORITY_GREEDY:
        selected_idx = _select_greedy_priority(
            all_candidates, budget_inr, allow_multiple_per_road=allow_multiple_per_road
        )
    elif len(all_candidates) <= 28:
        selected_idx = _select_branch_and_bound(
            all_candidates, budget_inr, allow_multiple_per_road=allow_multiple_per_road
        )
    else:
        selected_idx = _select_efficiency_greedy(
            all_candidates, budget_inr, allow_multiple_per_road=allow_multiple_per_road
        )

    selected_actions: list[CandidateIntervention] = []
    deferred_actions: list[CandidateIntervention] = []
    selected_roads: set[int] = set()

    for idx, cand in enumerate(all_candidates):
        if idx in selected_idx:
            cand.selected_for_action_plan = True
            cand.deferral_reason = None
            selected_actions.append(cand)
            selected_roads.add(cand.er_id)
        else:
            cand.selected_for_action_plan = False
            if not allow_multiple_per_road and cand.er_id in selected_roads:
                cand.deferral_reason = "deferred_by_one_package_per_road_policy"
            elif cand.estimated_cost.estimated_cost_inr > budget_inr:
                cand.deferral_reason = "exceeds_total_budget"
            else:
                cand.deferral_reason = "exceeds_remaining_budget_or_outprioritized"
            deferred_actions.append(cand)

    allocated_inr = round(sum(c.estimated_cost.estimated_cost_inr for c in selected_actions), 2)
    remaining_inr = round(max(0.0, budget_inr - allocated_inr), 2)
    util_pct = round((allocated_inr / budget_inr) * 100.0, 2) if budget_inr > 0.0 else 0.0

    has_illustrative = any(c.estimated_cost.is_illustrative for c in all_candidates)
    cost_disclaimer = (
        ILLUSTRATIVE_COST_DISCLAIMER
        if has_illustrative
        else "All intervention costs in this plan reflect verified local estimates supplied by the user."
    )

    # Build per-road summary rollups
    road_summaries: list[RoadOptimizationSummary] = []
    for assessment in assessments:
        road_cands = [c for c in all_candidates if c.er_id == assessment.er_id]
        sel_cands = [c for c in selected_actions if c.er_id == assessment.er_id]
        def_cands = [c for c in deferred_actions if c.er_id == assessment.er_id]
        design = assessment.design_risk
        highest_prio = max((c.safety_priority.priority_score for c in road_cands), default=0.0)
        conf_level = road_cands[0].data_confidence.confidence_level if road_cands else (
            assessment.passport.data_quality.confidence_level if assessment.passport else "low"
        )
        road_summaries.append(
            RoadOptimizationSummary(
                er_id=assessment.er_id,
                drrp_road_id=assessment.drrp_road_id,
                road_name=assessment.road_name,
                district_id=assessment.district_id,
                passport_risk_score=design.passport_risk_score if design else None,
                passport_risk_tier=design.risk_tier if design else None,
                highest_priority_score=highest_prio,
                data_confidence_level=conf_level,
                identified_deficiencies=road_deficiency_map.get(assessment.er_id, []),
                selected_categories=[c.category for c in sel_cands],
                deferred_categories=[c.category for c in def_cands],
                allocated_cost_inr=round(sum(c.estimated_cost.estimated_cost_inr for c in sel_cands), 2),
            )
        )
    road_summaries.sort(key=lambda r: (-r.highest_priority_score, r.er_id))

    notes = [
        f"Evaluated {len(all_candidates)} candidate engineering interventions across {len(assessments)} road(s).",
        f"Budget constraint INR {budget_inr:,.2f}: selected {len(selected_actions)}, deferred {len(deferred_actions)}.",
        "Safety priority, estimated cost, engineering feasibility, and data confidence are kept strictly separate.",
        "No official engineering standards, supplier prices, or crash-reduction percentages are fabricated.",
    ]

    return ActionPlanResult(
        budget_inr=round(float(budget_inr), 2),
        allocated_inr=allocated_inr,
        remaining_budget_inr=remaining_inr,
        budget_utilization_pct=util_pct,
        strategy=strategy,
        allow_multiple_per_road=allow_multiple_per_road,
        total_candidates_evaluated=len(all_candidates),
        selected_count=len(selected_actions),
        deferred_count=len(deferred_actions),
        has_illustrative_costs=has_illustrative,
        cost_disclaimer=cost_disclaimer,
        selected_actions=selected_actions,
        deferred_actions=deferred_actions,
        road_summaries=road_summaries,
        optimization_notes=notes,
    )
