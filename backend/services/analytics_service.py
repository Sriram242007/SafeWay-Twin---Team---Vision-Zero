"""Speed and visibility analytics built only from stored observations and passport data."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any, Optional

from backend.db.observation_store import ObservationStore
from backend.db.road_store import RoadDataStore
from backend.schemas.observations import (
    CountItem,
    PhotoCheckRow,
    SpeedAnalyticsResponse,
    SpeedGapOverview,
    SpeedHotspot,
    SpeedPeriod,
    SpeedSource,
    VisibilityAnalyticsResponse,
    VisibilityRoad,
)
from src.geospatial.passport_repository import RoadNotFoundError, _normalize_risk_tier_value

# Below this a road's speeds are listed but not called a hotspot.
MIN_READINGS = 30


def road_brief(road_store: RoadDataStore, er_id: int) -> dict[str, Any]:
    """Name, district and tier for a stored ER_ID; tolerant of a road that has left the dataset."""
    try:
        rec = road_store.get_by_er_id(int(er_id))
    except RoadNotFoundError:
        return {"road_name": None, "district_id": None, "risk_tier": "unknown", "passport_risk_score": None}
    return {
        "road_name": rec.get("RoadName"),
        "district_id": rec.get("district_id"),
        "risk_tier": _normalize_risk_tier_value(rec.get("risk_tier")),
        "passport_risk_score": rec.get("passport_risk_score"),
    }


def percentile_85(values: list[float]) -> float:
    """Nearest-rank 85th percentile, the usual traffic-engineering operating speed."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.85 * len(ordered)) - 1)]


def is_over(row: dict[str, Any]) -> bool:
    return row["observed_speed_kmph"] > row["adjusted_advisory_kmph"]


def speed_period(rows: list[dict[str, Any]], *, minimum: int = MIN_READINGS) -> SpeedPeriod:
    """Summary of one period; the rates stay blank until there are enough readings to mean something."""
    if len(rows) < minimum:
        return SpeedPeriod(readings=len(rows))
    return SpeedPeriod(
        readings=len(rows),
        over_advisory_share=round(sum(map(is_over, rows)) / len(rows), 4),
        p85_speed_kmph=round(percentile_85([r["observed_speed_kmph"] for r in rows]), 1),
    )


def _counts(rows: list[dict[str, Any]], field: str) -> list[CountItem]:
    found = Counter(r[field] if r[field] is not None else "not_checked" for r in rows)
    return [CountItem(key=k, count=n) for k, n in found.most_common()]


class AnalyticsApiService:
    def __init__(self, road_store: RoadDataStore, observations: ObservationStore) -> None:
        self._road_store = road_store
        self._observations = observations

    def speed(self, *, source: SpeedSource, limit: int) -> SpeedAnalyticsResponse:
        by_road: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in self._observations.speed_rows(source=source):
            by_road[row["er_id"]].append(row)

        ranked = []
        for er_id, rows in by_road.items():
            speeds = [r["observed_speed_kmph"] for r in rows]
            ranked.append(
                {
                    "er_id": er_id,
                    "readings": len(rows),
                    "over_advisory_share": round(sum(map(is_over, rows)) / len(rows), 4),
                    "mean_speed_kmph": round(sum(speeds) / len(speeds), 1),
                    "p85_speed_kmph": round(percentile_85(speeds), 1),
                    "max_speed_kmph": round(max(speeds), 1),
                    "mean_excess_kmph": round(
                        sum(r["observed_speed_kmph"] - r["adjusted_advisory_kmph"] for r in rows) / len(rows), 1
                    ),
                    "enough_readings": len(rows) >= MIN_READINGS,
                }
            )
        ranked.sort(key=lambda r: (not r["enough_readings"], -r["over_advisory_share"], -r["mean_excess_kmph"]))
        hotspots = []
        for r in ranked[:limit]:
            brief = road_brief(self._road_store, r["er_id"])
            brief.pop("passport_risk_score")
            hotspots.append(SpeedHotspot(**r, **brief))

        gap = self._road_store.speed_gap_overview(limit=limit)
        return SpeedAnalyticsResponse(
            source=source,
            readings_by_source=self._observations.speed_counts(),
            min_readings_for_hotspot=MIN_READINGS,
            hotspots=hotspots,
            design_gap=SpeedGapOverview(**gap) if gap else None,
        )

    def visibility(self, *, limit: int) -> VisibilityAnalyticsResponse:
        rows = self._observations.photo_rows()
        by_road: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            if row["er_id"] is not None:
                by_road[row["er_id"]].append(row)
        names = {er_id: road_brief(self._road_store, er_id)["road_name"] for er_id in by_road}

        roads = []
        for er_id, checks in by_road.items():
            indices = [c["low_visibility_index"] for c in checks if c["low_visibility_index"] is not None]
            roads.append(
                VisibilityRoad(
                    er_id=er_id,
                    road_name=names[er_id],
                    photos=len(checks),
                    mean_low_visibility_index=round(sum(indices) / len(indices), 4) if indices else None,
                    low_light_photos=sum(c["screening_status"] == "likely_nighttime_or_low_light" for c in checks),
                    potholes_found=sum(c["pothole_count"] or 0 for c in checks),
                )
            )
        roads.sort(key=lambda r: -(r.mean_low_visibility_index if r.mean_low_visibility_index is not None else -1.0))

        return VisibilityAnalyticsResponse(
            total_photos=len(rows),
            by_day_night=_counts(rows, "day_night"),
            by_weather=_counts(rows, "weather_class"),
            by_visibility=_counts(rows, "visibility_tier"),
            by_screening=_counts(rows, "screening_status"),
            roads=roads[:limit],
            recent=[self._row(r, names.get(r["er_id"])) for r in rows[:limit]],
        )

    @staticmethod
    def _row(row: dict[str, Any], road_name: Optional[str]) -> PhotoCheckRow:
        return PhotoCheckRow(road_name=road_name, **{k: v for k, v in row.items() if k in PhotoCheckRow.model_fields})
