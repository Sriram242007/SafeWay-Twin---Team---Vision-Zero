"""Geospatial domain utilities and road dataset repositories for Blackspot Zero."""

from .geometry import DEFAULT_STORAGE_CRS, RoadGeometry, build_road_geometry, parse_geometry
from .passport_repository import (
    DEFAULT_PASSPORT_PARQUET,
    PASSPORT_COLUMNS,
    InvalidRoadIdentifierError,
    PassportDatasetSchemaError,
    PassportFilterPage,
    RoadNotFoundError,
    RoadPassportRepository,
)

__all__ = [
    "DEFAULT_PASSPORT_PARQUET",
    "DEFAULT_STORAGE_CRS",
    "InvalidRoadIdentifierError",
    "PASSPORT_COLUMNS",
    "PassportDatasetSchemaError",
    "PassportFilterPage",
    "RoadGeometry",
    "RoadNotFoundError",
    "RoadPassportRepository",
    "build_road_geometry",
    "parse_geometry",
]
