"""Reproducible training and ONNX export script for Blackspot Zero pothole detection."""

from __future__ import annotations

import argparse
import json
import random
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .pothole_detector import DEFAULT_CONFIG_PATH, PROJECT_ROOT, load_vision_config


def verify_split_integrity(cfg: dict[str, Any]) -> dict[str, Any]:
    """Verify video-session-grouped splits have zero session/MD5 leakage and valid data.yaml."""
    ds_cfg = cfg["dataset"]
    manifest_path = PROJECT_ROOT / ds_cfg["manifest_csv"]
    data_yaml_path = PROJECT_ROOT / ds_cfg["data_yaml"]

    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest CSV not found: {manifest_path}")
    if not data_yaml_path.exists():
        raise FileNotFoundError(f"data.yaml not found: {data_yaml_path}")

    manifest = pd.read_csv(manifest_path)
    if set(manifest["split"].unique()) != {"train", "val", "test"}:
        raise ValueError(f"Expected train/val/test splits, found {manifest['split'].unique()}")

    sessions = {sp: set(manifest.loc[manifest["split"] == sp, "video_session_id"]) for sp in ("train", "val", "test")}
    md5s = {sp: set(manifest.loc[manifest["split"] == sp, "md5"]) for sp in ("train", "val", "test")}

    if sessions["train"] & sessions["val"] or sessions["train"] & sessions["test"] or sessions["val"] & sessions["test"]:
        raise AssertionError("Video-session leakage detected across splits!")
    if md5s["train"] & md5s["val"] or md5s["train"] & md5s["test"] or md5s["val"] & md5s["test"]:
        raise AssertionError("MD5 image leakage detected across splits!")

    data_yaml = yaml.safe_load(data_yaml_path.read_text(encoding="utf-8"))
    if int(data_yaml.get("nc", -1)) != int(ds_cfg["num_classes"]):
        raise ValueError(f"data.yaml nc={data_yaml.get('nc')} does not match config num_classes={ds_cfg['num_classes']}")

    return {
        "train_images": int((manifest["split"] == "train").sum()),
        "val_images": int((manifest["split"] == "val").sum()),
        "test_images": int((manifest["split"] == "test").sum()),
        "train_sessions": len(sessions["train"]),
        "val_sessions": len(sessions["val"]),
        "test_sessions": len(sessions["test"]),
        "session_overlap": 0,
        "md5_overlap": 0,
    }


def _set_deterministic_seed(seed: int) -> None:
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def train_and_export(
    mode: str = "baseline",
    config_path: Path | str = DEFAULT_CONFIG_PATH,
    epochs: int | None = None,
    imgsz: int | None = None,
    batch: int | None = None,
    fraction: float | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Train YOLOv8n strictly on train split (val for checkpoint selection) and export ONNX."""
    from ultralytics import YOLO

    cfg = load_vision_config(config_path)
    split_stats = verify_split_integrity(cfg)

    exp_key = "dev_experiment" if mode == "dev" else mode
    if exp_key not in cfg["experiments"]:
        raise ValueError(f"Unknown experiment mode '{mode}'. Available: {list(cfg['experiments'].keys())}")
    exp_cfg = cfg["experiments"][exp_key]
    model_cfg = cfg["model"]
    exp_out_cfg = cfg["export"]

    run_seed = int(seed if seed is not None else cfg["random_seed"])
    run_epochs = int(epochs if epochs is not None else exp_cfg["epochs"])
    run_imgsz = int(imgsz if imgsz is not None else exp_cfg["imgsz"])
    run_batch = int(batch if batch is not None else exp_cfg["batch"])
    run_fraction = float(fraction if fraction is not None else exp_cfg["fraction"])
    device = str(model_cfg["device"])

    _set_deterministic_seed(run_seed)

    data_yaml_path = PROJECT_ROOT / cfg["dataset"]["data_yaml"]
    runs_dir = PROJECT_ROOT / "runs" / "pothole"
    run_name = f"yolov8n_{mode}_e{run_epochs}_sz{run_imgsz}"

    model = YOLO(str(model_cfg["pretrained_weights"]))
    train_results = model.train(
        data=str(data_yaml_path),
        epochs=run_epochs,
        imgsz=run_imgsz,
        batch=run_batch,
        fraction=run_fraction,
        lr0=float(exp_cfg["lr0"]),
        warmup_epochs=float(exp_cfg.get("warmup_epochs", 3.0)),
        cos_lr=bool(exp_cfg.get("cos_lr", False)),
        mosaic=float(exp_cfg.get("mosaic", 1.0)),
        close_mosaic=int(exp_cfg.get("close_mosaic", 10)),
        scale=float(exp_cfg.get("scale", 0.5)),
        patience=int(exp_cfg["patience"]),
        seed=run_seed,
        deterministic=True,
        device=device,
        workers=int(model_cfg["workers"]),
        project=str(runs_dir),
        name=run_name,
        exist_ok=True,
        val=True,
        plots=False,
        verbose=True,
    )

    save_dir = Path(train_results.save_dir)
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.exists():
        best_pt = save_dir / "weights" / "last.pt"
    if not best_pt.exists():
        raise FileNotFoundError(f"Trained weights not found in {save_dir / 'weights'}")

    if mode in ("dev", "baseline"):
        out_pt = PROJECT_ROOT / exp_out_cfg["exported_pt_path"]
        out_onnx = PROJECT_ROOT / exp_out_cfg["exported_onnx_path"]
        out_meta = PROJECT_ROOT / exp_out_cfg["metadata_path"]
    else:
        cand_dir = PROJECT_ROOT / "models" / "pothole" / "candidates" / run_name
        out_pt = cand_dir / "pothole_detector.pt"
        out_onnx = cand_dir / "pothole_detector.onnx"
        out_meta = cand_dir / "candidate_metadata.json"
    out_pt.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, out_pt)

    # Export deployable ONNX model for CPU inference
    export_imgsz = int(exp_out_cfg.get("imgsz", run_imgsz)) if mode == "baseline" else run_imgsz
    best_model = YOLO(str(out_pt))
    exported_path = Path(
        best_model.export(
            format="onnx",
            imgsz=export_imgsz,
            opset=int(exp_out_cfg.get("opset", 12)),
            simplify=bool(exp_out_cfg.get("simplify", False)),
            dynamic=bool(exp_out_cfg.get("dynamic", False)),
        )
    )
    if exported_path.resolve() != out_onnx.resolve():
        shutil.move(str(exported_path), str(out_onnx))

    metadata = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "mode": mode,
        "architecture": model_cfg["architecture"],
        "pretrained_weights": model_cfg["pretrained_weights"],
        "model_license": model_cfg["license"],
        "dataset_name": cfg["dataset"]["name"],
        "dataset_license": cfg["dataset"]["license"],
        "split_integrity": split_stats,
        "hyperparameters": {
            "epochs": run_epochs,
            "imgsz": run_imgsz,
            "export_imgsz": export_imgsz,
            "batch": run_batch,
            "fraction": run_fraction,
            "seed": run_seed,
            "device": device,
        },
        "artifacts": {
            "pt_path": str(out_pt.relative_to(PROJECT_ROOT)),
            "onnx_path": str(out_onnx.relative_to(PROJECT_ROOT)),
            "onnx_size_mb": round(out_onnx.stat().st_size / (1024 * 1024), 2),
        },
    }
    out_meta.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and export Blackspot Zero pothole detector.")
    parser.add_argument(
        "--mode",
        choices=["dev", "baseline", "improved_cpu_320", "improved_cpu_640", "improved_gpu_640"],
        default="baseline",
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--imgsz", type=int, default=None)
    parser.add_argument("--batch", type=int, default=None)
    parser.add_argument("--fraction", type=float, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    meta = train_and_export(
        mode=args.mode,
        config_path=args.config,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        fraction=args.fraction,
        seed=args.seed,
    )
    print(json.dumps(meta, indent=2))
