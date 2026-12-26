"""Module 1: Road Safety Passport domain package for Blackspot Zero."""

from .passport_explainer import (
    INTERVENTION_CATALOG,
    assess_data_completeness_and_confidence,
    explain_contributing_features,
    explain_intervention,
    normalize_existing_risk,
)
from .passport_models import (
    ConfidenceLevel,
    ContributingFeature,
    DataCompletenessReport,
    InterventionRecommendation,
    PassportFilterResult,
    RiskTier,
    RoadAttributes,
    RoadIdentifiers,
    RoadSafetyPassport,
)
from .passport_service import RoadSafetyPassportService

_LAZY_EXPORTS: dict[str, str] = {
    "ROAD_RISK_WEIGHTS": ".risk_calculators",
    "STREAM_CONFIDENCE_WEIGHTS": ".risk_calculators",
    "build_explainable_recommendations": ".risk_calculators",
    "calculate_current_hazard_assessment": ".risk_calculators",
    "calculate_data_confidence": ".risk_calculators",
    "calculate_speed_risk": ".risk_calculators",
    "calculate_static_road_risk": ".risk_calculators",
    "calculate_visibility_assessment": ".risk_calculators",
    "calculate_weather_assessment": ".risk_calculators",
    "RiskIntelligenceEngine": ".risk_intelligence",
    "AssessmentCompletenessStatus": ".risk_models",
    "CentralRiskAssessment": ".risk_models",
    "CurrentHazardAssessmentOutput": ".risk_models",
    "DataConfidenceOutput": ".risk_models",
    "HazardObservationScope": ".risk_models",
    "LightingAssessmentOutput": ".risk_models",
    "LightingClassificationInput": ".risk_models",
    "LightingSourceType": ".risk_models",
    "LowLightScreeningOutput": ".risk_models",
    "MissingEvidenceAction": ".risk_models",
    "NighttimeRoadUserSummary": ".risk_models",
    "OpenCVVisibilityIndicators": ".risk_models",
    "RecommendedInterventionsOutput": ".risk_models",
    "RiskAssessmentInput": ".risk_models",
    "RoadRiskComponent": ".risk_models",
    "RoadRiskScoreOutput": ".risk_models",
    "SpeedEvaluationMode": ".risk_models",
    "SpeedObservationInput": ".risk_models",
    "SpeedRiskScoreOutput": ".risk_models",
    "VerifiedWeatherInput": ".risk_models",
    "VisibilityAssessmentOutput": ".risk_models",
    "WeatherAssessmentOutput": ".risk_models",
    "WeatherSourceType": ".risk_models",
}


def __getattr__(name: str):
    """Lazily import Risk Intelligence Engine exports to prevent circular imports with src.interventions."""
    if name in _LAZY_EXPORTS:
        import importlib

        mod = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "AssessmentCompletenessStatus",
    "CentralRiskAssessment",
    "ConfidenceLevel",
    "ContributingFeature",
    "CurrentHazardAssessmentOutput",
    "DataCompletenessReport",
    "DataConfidenceOutput",
    "HazardObservationScope",
    "INTERVENTION_CATALOG",
    "InterventionRecommendation",
    "LightingAssessmentOutput",
    "LightingClassificationInput",
    "LightingSourceType",
    "LowLightScreeningOutput",
    "MissingEvidenceAction",
    "NighttimeRoadUserSummary",
    "OpenCVVisibilityIndicators",
    "PassportFilterResult",
    "ROAD_RISK_WEIGHTS",
    "RecommendedInterventionsOutput",
    "RiskAssessmentInput",
    "RiskIntelligenceEngine",
    "RiskTier",
    "RoadAttributes",
    "RoadIdentifiers",
    "RoadRiskComponent",
    "RoadRiskScoreOutput",
    "RoadSafetyPassport",
    "RoadSafetyPassportService",
    "STREAM_CONFIDENCE_WEIGHTS",
    "SpeedEvaluationMode",
    "SpeedObservationInput",
    "SpeedRiskScoreOutput",
    "VerifiedWeatherInput",
    "VisibilityAssessmentOutput",
    "WeatherAssessmentOutput",
    "WeatherSourceType",
    "assess_data_completeness_and_confidence",
    "build_explainable_recommendations",
    "calculate_current_hazard_assessment",
    "calculate_data_confidence",
    "calculate_speed_risk",
    "calculate_static_road_risk",
    "calculate_visibility_assessment",
    "calculate_weather_assessment",
    "explain_contributing_features",
    "explain_intervention",
    "normalize_existing_risk",
]
