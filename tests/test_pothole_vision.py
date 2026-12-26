"""Unit and integration tests for Blackspot Zero pothole detection (Module 3: Vision)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.vision.pothole_detector import (
    DEFAULT_CONFIG_PATH,
    PROJECT_ROOT,
    PotholeDetectorService,
    load_vision_config,
)
from src.vision.train_pothole import verify_split_integrity


def test_vision_config_and_licenses() -> None:
    """Verify model/dataset configuration and explicit license documentation."""
    cfg = load_vision_config(DEFAULT_CONFIG_PATH)
    assert cfg["dataset"]["name"] == "BharatPotHole"
    assert cfg["dataset"]["license"] == "CC BY 4.0"
    assert cfg["dataset"]["num_classes"] == 1
    assert cfg["dataset"]["class_names"] == ["pothole"]
    assert "AGPL-3.0" in cfg["model"]["license"]
    assert cfg["inference"]["device"] == "cpu"


def test_bharatpothole_split_integrity_preserved() -> None:
    """Verify video-session-grouped splits remain leak-free and untouched."""
    cfg = load_vision_config(DEFAULT_CONFIG_PATH)
    stats = verify_split_integrity(cfg)
    assert stats["session_overlap"] == 0
    assert stats["md5_overlap"] == 0
    assert stats["train_images"] == 4735
    assert stats["val_images"] == 1068
    assert stats["test_images"] == 1185


def test_exported_onnx_cpu_inference_and_latency(tmp_path: Path) -> None:
    """Verify deployable ONNX model runs on CPU, measures latency, and annotates a real road image."""
    cfg = load_vision_config(DEFAULT_CONFIG_PATH)
    onnx_path = PROJECT_ROOT / cfg["export"]["exported_onnx_path"]
    if not onnx_path.exists():
        pytest.skip("Exported ONNX model not yet generated.")

    detector = PotholeDetectorService(model_path=onnx_path)
    assert detector.model_format == "onnx"
    assert detector.model_path == onnx_path

    test_img_dir = PROJECT_ROOT / cfg["dataset"]["root_dir"] / "test" / "images"
    sample_images = sorted(test_img_dir.glob("*.jpg"))[:5]
    assert len(sample_images) == 5

    res = detector.detect_image(sample_images[0])
    assert res.device == "cpu"
    assert res.model_format == "onnx"
    assert res.inference_latency_ms > 0.0
    assert res.image_width == 640 and res.image_height == 640
    for det in res.hazards:
        assert det.label == "pothole"
        assert 0.0 <= det.confidence <= 1.0
        assert all(0.0 <= v <= 1.0 for v in det.bbox_norm)

    out_img = detector.annotate_image(sample_images[0], res, tmp_path / "annotated_demo.jpg")
    assert out_img.exists() and out_img.stat().st_size > 0

    bench = detector.benchmark_latency(sample_images, warmup_runs=1)
    assert bench.num_images == 5
    assert bench.mean_ms > 0.0
    assert bench.fps > 0.0


def test_synthetic_ndarray_inference() -> None:
    """Verify PotholeDetectorService accepts raw numpy image arrays cleanly on CPU."""
    cfg = load_vision_config(DEFAULT_CONFIG_PATH)
    onnx_path = PROJECT_ROOT / cfg["export"]["exported_onnx_path"]
    if not onnx_path.exists():
        pytest.skip("Exported ONNX model not yet generated.")

    detector = PotholeDetectorService(model_path=onnx_path)
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    res = detector.detect_image(blank)
    assert res.image_source == "<ndarray>"
    assert res.image_width == 640 and res.image_height == 480
    assert res.inference_latency_ms > 0.0


def test_evaluation_report_metrics_present() -> None:
    """Verify untouched test-split evaluation report contains all required metrics & confusion matrix."""
    cfg = load_vision_config(DEFAULT_CONFIG_PATH)
    report_path = PROJECT_ROOT / cfg["evaluation"]["report_json"]
    if not report_path.exists():
        pytest.skip("Test evaluation report not yet generated.")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["dataset"]["split_evaluated"] == "test"
    assert report["dataset"]["split_integrity"]["session_overlap"] == 0
    for key in ("precision", "recall", "mAP50", "mAP50_95"):
        assert key in report["metrics"]
        assert 0.0 <= report["metrics"][key] <= 1.0
    assert "matrix" in report["confusion_matrix"]
    assert Path(PROJECT_ROOT / report["confusion_matrix"]["plot_path"]).exists()
    assert report["cpu_inference_latency"]["mean_ms"] > 0.0
