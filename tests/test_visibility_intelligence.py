"""Unit and integration tests for Blackspot Zero Visibility Intelligence."""

from __future__ import annotations

import json
from pathlib import Path

from src.speed import PassportSpeedRepository, SpeedAnalyzer, WeatherCondition as SpeedWeatherCondition
from src.vision.image_quality import (
    FEATURE_COLUMNS,
    compute_interpretable_low_visibility_score,
    extract_image_quality_features,
)
from src.vision.inference import VisibilityInferenceService
from src.vision.visibility_classifier import (
    DEFAULT_REPORT_DIR,
    GT_DETECTION_SUMMARY,
    INDIASCENE_DIR,
    LightingCondition,
    WeatherClass,
    resolve_verified_source_labels,
    verify_indiascene_leakage,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_verified_source_labels_and_acdc_metadata() -> None:
    """Verify day/night separation using verified source metadata without fabricating missing labels."""
    day_clear = resolve_verified_source_labels("indiascene365", "Day2Rainy/Day/Train A")
    assert day_clear.lighting == LightingCondition.DAY
    assert day_clear.weather == "clear"
    assert day_clear.is_lighting_verified is True

    acdc_night = resolve_verified_source_labels("acdc", "night/val_ref/GOPR0356_frame_000100.png")
    assert acdc_night.lighting == LightingCondition.NIGHT
    assert acdc_night.is_lighting_verified is True
    assert acdc_night.is_weather_verified is False

    local_unlabeled = resolve_verified_source_labels("bharatpothole", "20250430190719_0060_frame.jpg")
    assert local_unlabeled.lighting == LightingCondition.UNKNOWN
    assert local_unlabeled.weather is None
    assert local_unlabeled.is_lighting_verified is False
    assert local_unlabeled.is_weather_verified is False

    acdc_summary = json.loads(GT_DETECTION_SUMMARY.read_text(encoding="utf-8"))
    assert acdc_summary["status"] == "METADATA_ONLY_MISSING_IMAGES"


def test_indiascene365_zero_leakage_and_evaluation_report() -> None:
    """Verify 0 MD5 leakage and presence of macro-F1, per-class recall, and cross-source eval."""
    leak = verify_indiascene_leakage()
    assert leak["md5_overlap"] == 0
    assert leak["train_rows"] == 515
    assert leak["val_rows"] == 110
    assert leak["test_rows"] == 111

    report_path = DEFAULT_REPORT_DIR / "visibility_evaluation_report.json"
    assert report_path.exists()
    report = json.loads(report_path.read_text(encoding="utf-8"))

    test_eval = report["test_split_evaluation"]
    assert 0.0 <= test_eval["macro_f1"] <= 1.0
    assert test_eval["macro_f1"] >= 0.70
    for cls in ("clear", "foggy", "rainy"):
        assert cls in test_eval["per_class_recall"]
        assert 0.0 <= test_eval["per_class_recall"][cls] <= 1.0

    assert report["cross_source_evaluation"]["macro_f1"] > 0.50
    assert Path(PROJECT_ROOT / test_eval["confusion_matrix"]["plot_path"]).exists()


def test_opencv_features_and_interpretable_score_disclaimer() -> None:
    """Verify OpenCV feature extraction, interpretable breakdown, and uncertified brightness disclaimer."""
    fog_imgs = sorted((INDIASCENE_DIR / "test" / "foggy").glob("*.png"))
    assert len(fog_imgs) > 0

    feats = extract_image_quality_features(fog_imgs[0])
    assert len(feats.to_feature_vector()) == len(FEATURE_COLUMNS)
    assert feats.is_brightness_certified_visibility is False

    score = compute_interpretable_low_visibility_score(
        features=feats,
        weather_class="foggy",
        weather_confidence=0.90,
        lighting="day",
    )
    assert 0.0 <= score.score <= 1.0
    assert score.is_certified_visibility_measurement is False
    assert "NOT a certified measure" in score.certification_disclaimer
    assert len(score.reasons) >= 1


def test_cpu_inference_and_road_segment_integration() -> None:
    """Verify CPU inference on IndiaScene365 + BharatPotHole images and Module 2 integration."""
    svc = VisibilityInferenceService()

    # 1. IndiaScene365 test foggy image with verified day source label
    fog_img = sorted((INDIASCENE_DIR / "test" / "foggy").glob("*.png"))[0]
    vis_res = svc.assess_image(
        fog_img,
        verified_dataset="indiascene365",
        verified_source_id="Day2fog/foggy/Test B",
    )
    assert vis_res.device == "cpu"
    assert vis_res.lighting == LightingCondition.DAY
    assert vis_res.is_lighting_verified is True
    assert vis_res.weather_class in (WeatherClass.CLEAR, WeatherClass.FOGGY, WeatherClass.RAINY)
    assert vis_res.is_brightness_certified_visibility is False
    assert vis_res.inference_latency_ms > 0.0

    # 2. Local Indian dashcam image (BharatPotHole test split) without fabricated lighting label
    local_img = sorted((PROJECT_ROOT / "data" / "processed" / "bharatpothole_yolo" / "test" / "images").glob("*.jpg"))[0]
    local_res = svc.assess_image(local_img)
    assert local_res.lighting == LightingCondition.UNKNOWN
    assert local_res.is_lighting_verified is False
    assert local_res.nighttime_screening.is_verified_night_label is False
    assert local_res.nighttime_screening.is_certified_visibility_measurement is False

    # 2b. Actual evening/nighttime dashcam image triggers nighttime screening without fabricating verified label
    night_imgs = sorted(
        (PROJECT_ROOT / "data" / "processed" / "bharatpothole_yolo" / "test" / "images").glob("20250430190719_*.jpg")
    )
    if night_imgs:
        night_res = svc.assess_image(night_imgs[0])
        assert night_res.lighting == LightingCondition.UNKNOWN
        assert night_res.nighttime_screening.screening_status == "likely_nighttime_or_low_light"
        assert night_res.nighttime_screening.is_verified_night_label is False
        assert night_res.nighttime_screening.is_certified_visibility_measurement is False

    # 3. Road segment integration with Module 2 SpeedAnalyzer (ER_ID=1044404)
    repo = PassportSpeedRepository.from_er_ids([1044404])
    analyzer = SpeedAnalyzer(repository=repo)
    profile = analyzer.get_road_geometry_profile(1044404)
    pt = profile.coordinates_wgs84[0]

    integrated = svc.assess_and_evaluate_segment(
        image_input=fog_img,
        lat=pt[1],
        lon=pt[0],
        observed_speed_kmph=45.0,
        er_id=1044404,
        speed_analyzer=analyzer,
        verified_dataset="indiascene365",
        verified_source_id="Day2fog/foggy/Test B",
    )
    assert integrated.er_id == 1044404
    assert integrated.speed_evaluation.matched_er_id == 1044404
    assert integrated.speed_evaluation.weather_condition in (
        SpeedWeatherCondition.FOGGY,
        SpeedWeatherCondition.RAINY,
        SpeedWeatherCondition.DAY_CLEAR,
    )
    assert len(integrated.speed_evaluation.warnings) >= 1
