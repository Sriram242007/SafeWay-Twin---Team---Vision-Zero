"""FastAPI route modules."""

from .analytics import router as analytics_router
from .auth import router as auth_router
from .driver import router as driver_router
from .hazards import router as hazards_router
from .health import router as health_router
from .improvements import router as improvements_router
from .interventions import router as interventions_router
from .risk import router as risk_router
from .roads import router as roads_router
from .speed import router as speed_router
from .vision import router as vision_router

__all__ = [
    "analytics_router",
    "auth_router",
    "driver_router",
    "hazards_router",
    "health_router",
    "improvements_router",
    "interventions_router",
    "risk_router",
    "roads_router",
    "speed_router",
    "vision_router",
]
