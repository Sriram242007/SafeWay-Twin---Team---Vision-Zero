"""FastAPI route modules."""

from .hazards import router as hazards_router
from .health import router as health_router
from .interventions import router as interventions_router
from .roads import router as roads_router
from .speed import router as speed_router
from .vision import router as vision_router

__all__ = [
    "hazards_router",
    "health_router",
    "interventions_router",
    "roads_router",
    "speed_router",
    "vision_router",
]
