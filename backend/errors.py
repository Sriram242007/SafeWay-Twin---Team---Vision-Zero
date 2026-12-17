"""Consistent error envelope and FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.geospatial.passport_repository import (
    InvalidRoadIdentifierError,
    PassportDatasetSchemaError,
    RoadNotFoundError,
)


class ApiServiceError(Exception):
    """Structured domain/service exception mapped directly to the JSON error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build standard error envelope matching docs/api_contract.md and frontend/API.md."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers to the FastAPI application."""

    @app.exception_handler(ApiServiceError)
    async def _handle_api_service_error(_: Request, exc: ApiServiceError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RoadNotFoundError)
    async def _handle_road_not_found(_: Request, exc: RoadNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=error_payload("SEGMENT_NOT_FOUND", str(exc)),
        )

    @app.exception_handler(InvalidRoadIdentifierError)
    async def _handle_invalid_road_id(_: Request, exc: InvalidRoadIdentifierError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error_payload("INVALID_ROAD_ID", str(exc)),
        )

    @app.exception_handler(FileNotFoundError)
    async def _handle_missing_file(_: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=error_payload(
                "DATASET_UNAVAILABLE",
                "Required processed dataset or model artifact could not be found.",
                {"reason": str(exc)},
            ),
        )

    @app.exception_handler(PassportDatasetSchemaError)
    async def _handle_schema_error(_: Request, exc: PassportDatasetSchemaError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload("DATASET_SCHEMA_ERROR", str(exc)),
        )

    @app.exception_handler(ValueError)
    async def _handle_value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error_payload("INVALID_REQUEST", str(exc)),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = ".".join(str(p) for p in first.get("loc", []) if p not in {"body", "query"})
        msg = first.get("msg", "Request validation failed.")
        summary = f"{loc}: {msg}" if loc else msg
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=error_payload(
                "VALIDATION_ERROR",
                summary,
                {"errors": errors},
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload(
                "INTERNAL_SERVER_ERROR",
                "An unexpected internal error occurred.",
                {"type": type(exc).__name__},
            ),
        )
