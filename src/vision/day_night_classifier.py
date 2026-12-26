"""Leak-free Day/Night ML classifier trained on preprocessed ACDC OpenCV features.

Strict data-hygiene guarantees:
- Trains strictly on ``data/processed/nighttime_classification/acdc_features_train.csv``.
- Selects model strictly on ``acdc_features_val.csv``.
- Evaluates once on ``acdc_features_test.csv``.
- Verifies 0 MD5 overlap and 0 pair_key overlap across splits.
- Outputs ``LightingClassificationInput`` with ``is_verified=False`` and
  ``source_type=LightingSourceType.DAY_NIGHT_CLASSIFIER`` (never masquerades as
  externally verified ground-truth metadata).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.risk_engine.risk_models import LightingClassificationInput, LightingSourceType
from src.vision.image_quality import FEATURE_COLUMNS, ImageQualityFeatures, extract_image_quality_features

PROJECT_ROOT = Path(__file__).resolve().parents[2]
NIGHT_DATA_DIR = PROJECT_ROOT / "data" / "processed" / "nighttime_classification"
DEFAULT_DAY_NIGHT_MODEL_PATH = PROJECT_ROOT / "models" / "visibility" / "day_night_classifier.joblib"
DEFAULT_DAY_NIGHT_META_PATH = PROJECT_ROOT / "models" / "visibility" / "day_night_model_metadata.json"
DEFAULT_DAY_NIGHT_REPORT_PATH = PROJECT_ROOT / "reports" / "visibility" / "day_night_evaluation_report.md"

DAY_NIGHT_CLASSES = ["day", "night"]


def _verify_split_integrity(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> dict[str, int]:
    """Assert zero MD5 and zero scene-pair overlap across train/val/test."""
    tr_md5 = set(train_df["md5"].astype(str))
    va_md5 = set(val_df["md5"].astype(str))
    te_md5 = set(test_df["md5"].astype(str))

    tr_pk = set(train_df["pair_key"].astype(str))
    va_pk = set(val_df["pair_key"].astype(str))
    te_pk = set(test_df["pair_key"].astype(str))

    overlaps = {
        "md5_train_val": len(tr_md5 & va_md5),
        "md5_train_test": len(tr_md5 & te_md5),
        "md5_val_test": len(va_md5 & te_md5),
        "pair_train_val": len(tr_pk & va_pk),
        "pair_train_test": len(tr_pk & te_pk),
        "pair_val_test": len(va_pk & te_pk),
    }
    if any(v > 0 for v in overlaps.values()):
        raise ValueError(f"Data leakage detected in ACDC splits: {overlaps}")
    return overlaps


def train_and_evaluate_day_night(
    *,
    data_dir: Path | str = NIGHT_DATA_DIR,
    model_path: Path | str = DEFAULT_DAY_NIGHT_MODEL_PATH,
    meta_path: Path | str = DEFAULT_DAY_NIGHT_META_PATH,
    report_path: Path | str = DEFAULT_DAY_NIGHT_REPORT_PATH,
    seed: int = 42,
) -> dict[str, Any]:
    """Train candidate classifiers on ACDC train, select on val, evaluate once on test."""
    d_dir = Path(data_dir)
    train_df = pd.read_csv(d_dir / "acdc_features_train.csv")
    val_df = pd.read_csv(d_dir / "acdc_features_val.csv")
    test_df = pd.read_csv(d_dir / "acdc_features_test.csv")

    overlaps = _verify_split_integrity(train_df, val_df, test_df)

    X_train = train_df[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    y_train = train_df["binary_label"].astype(str).to_numpy()
    X_val = val_df[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    y_val = val_df["binary_label"].astype(str).to_numpy()
    X_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    y_test = test_df["binary_label"].astype(str).to_numpy()

    candidates: dict[str, Pipeline] = {
        "logistic_regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed)),
            ]
        ),
        "random_forest": Pipeline(
            [
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=200,
                        max_depth=12,
                        class_weight="balanced",
                        random_state=seed,
                        n_jobs=-1,
                    ),
                )
            ]
        ),
        "gradient_boosting": Pipeline(
            [
                (
                    "clf",
                    GradientBoostingClassifier(
                        n_estimators=150,
                        max_depth=3,
                        learning_rate=0.08,
                        random_state=seed,
                    ),
                )
            ]
        ),
    }

    val_leaderboard: dict[str, dict[str, float]] = {}
    best_name = ""
    best_score = (-1.0, -1.0)
    best_pipeline: Pipeline | None = None

    for name, pipe in candidates.items():
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        macro_f1 = float(f1_score(y_val, val_pred, average="macro"))
        acc = float(accuracy_score(y_val, val_pred))
        night_rec = float(recall_score(y_val, val_pred, pos_label="night"))
        val_leaderboard[name] = {
            "val_accuracy": round(acc, 4),
            "val_macro_f1": round(macro_f1, 4),
            "val_night_recall": round(night_rec, 4),
        }
        key = (round(macro_f1, 6), round(night_rec, 6))
        if key > best_score:
            best_score = key
            best_name = name
            best_pipeline = pipe

    assert best_pipeline is not None

    # Single held-out test evaluation
    test_pred = best_pipeline.predict(X_test)
    test_acc = float(accuracy_score(y_test, test_pred))
    test_macro_f1 = float(f1_score(y_test, test_pred, average="macro"))
    test_night_recall = float(recall_score(y_test, test_pred, pos_label="night"))
    test_day_recall = float(recall_score(y_test, test_pred, pos_label="day"))
    cm = confusion_matrix(y_test, test_pred, labels=DAY_NIGHT_CLASSES).tolist()
    cls_report = classification_report(y_test, test_pred, labels=DAY_NIGHT_CLASSES, output_dict=True)

    m_path = Path(model_path)
    m_path.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "pipeline": best_pipeline,
        "model_name": best_name,
        "feature_columns": list(FEATURE_COLUMNS),
        "classes": list(best_pipeline.classes_),
        "seed": seed,
        "dataset": "ACDC (rgb_anon_trainvaltest, MD5 & pair_key verified)",
    }
    joblib.dump(bundle, m_path)

    timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    metadata = {
        "timestamp_utc": timestamp,
        "selected_model": best_name,
        "feature_columns": list(FEATURE_COLUMNS),
        "classes": list(best_pipeline.classes_),
        "seed": seed,
        "dataset": "ACDC (rgb_anon_trainvaltest)",
        "split_sizes": {
            "train": int(len(train_df)),
            "val": int(len(val_df)),
            "test": int(len(test_df)),
        },
        "leakage_audit": overlaps,
        "val_leaderboard": val_leaderboard,
        "test_metrics": {
            "accuracy": round(test_acc, 4),
            "macro_f1": round(test_macro_f1, 4),
            "day_recall": round(test_day_recall, 4),
            "night_recall": round(test_night_recall, 4),
            "confusion_matrix_labels": DAY_NIGHT_CLASSES,
            "confusion_matrix": cm,
        },
    }
    meta_out = Path(meta_path)
    meta_out.parent.mkdir(parents=True, exist_ok=True)
    meta_out.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    report_out = Path(report_path)
    report_out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Blackspot Zero — Day/Night Classifier Evaluation Report",
        "",
        f"**Timestamp (UTC):** `{timestamp}`  ",
        "**Dataset:** `ACDC (rgb_anon_trainvaltest)` (`1,992` train / `511` val / `2,496` test, `0` MD5 overlap, `0` scene-pair overlap)  ",
        f"**Selected Model:** `{best_name}` (`seed={seed}`)  ",
        f"**Artifact:** `{m_path.as_posix()}`",
        "",
        "---",
        "",
        "## 1. Validation Leaderboard",
        "",
        "| Model | Val Accuracy | Val Macro-F1 | Val Night Recall |",
        "|---|---:|---:|---:|",
    ]
    for m_name, metrics in val_leaderboard.items():
        lines.append(
            f"| `{m_name}` | {metrics['val_accuracy']:.4f} | {metrics['val_macro_f1']:.4f} | {metrics['val_night_recall']:.4f} |"
        )
    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Held-Out Test Set Evaluation (`2,496` images: `1,996` day / `500` night)",
            "",
            f"- **Accuracy:** `{test_acc:.4f}` (`{test_acc * 100:.2f}%`)",
            f"- **Macro-F1:** `{test_macro_f1:.4f}`",
            f"- **Day Recall:** `{test_day_recall:.4f}` | **Night Recall:** `{test_night_recall:.4f}`",
            f"- **Confusion Matrix (`rows=true, cols=pred [day, night]`):** `{cm}`",
            f"- **Day Precision/F1:** `{cls_report['day']['precision']:.4f}` / `{cls_report['day']['f1-score']:.4f}`",
            f"- **Night Precision/F1:** `{cls_report['night']['precision']:.4f}` / `{cls_report['night']['f1-score']:.4f}`",
            "",
            "---",
            "",
            "## 3. Domain & Provenance Guardrails",
            "",
            "- Trained on European (Swiss) ACDC road imagery; predictions are tagged `is_verified=False` (`source_type=day_night_classifier`) in the Risk Intelligence Engine.",
            "- Strictly separated from weather classification and from uncertified OpenCV physical sight-distance claims.",
        ]
    )
    report_out.write_text("\n".join(lines), encoding="utf-8")
    return metadata


class DayNightClassifierService:
    """CPU-only Day/Night classifier wrapper returning ``LightingClassificationInput``."""

    def __init__(self, model_path: Path | str = DEFAULT_DAY_NIGHT_MODEL_PATH) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Day/Night classifier artifact not found at {self.model_path}. "
                "Run python -m src.vision.day_night_classifier first."
            )
        bundle = joblib.load(self.model_path)
        self.pipeline = bundle["pipeline"]
        self.model_name: str = str(bundle["model_name"])
        self.classes: list[str] = list(bundle["classes"])

    def classify_features(self, features: ImageQualityFeatures) -> LightingClassificationInput:
        """Predict day/night lighting from pre-extracted 15 OpenCV features."""
        vec = np.asarray([features.to_feature_vector()], dtype=np.float32)
        probs = self.pipeline.predict_proba(vec)[0]
        best_idx = int(np.argmax(probs))
        pred_label = str(self.classes[best_idx]).lower()
        conf = round(float(probs[best_idx]), 4)
        lighting_cls = pred_label if pred_label in {"day", "night"} else "unknown"
        return LightingClassificationInput(
            lighting_class=lighting_cls,  # type: ignore[arg-type]
            source_type=LightingSourceType.DAY_NIGHT_CLASSIFIER,
            is_verified=False,
            confidence=conf,
            model_name=f"day_night_{self.model_name}",
            source_reference=str(self.model_path.name),
        )

    def classify_image(self, image_input: Union[str, Path, bytes, np.ndarray]) -> LightingClassificationInput:
        """Extract OpenCV features and predict day/night lighting."""
        features = extract_image_quality_features(image_input)
        return self.classify_features(features)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train & evaluate the ACDC Day/Night classifier.")
    parser.add_argument("--data-dir", default=str(NIGHT_DATA_DIR))
    parser.add_argument("--model-path", default=str(DEFAULT_DAY_NIGHT_MODEL_PATH))
    parser.add_argument("--meta-path", default=str(DEFAULT_DAY_NIGHT_META_PATH))
    parser.add_argument("--report-path", default=str(DEFAULT_DAY_NIGHT_REPORT_PATH))
    args = parser.parse_args()

    res = train_and_evaluate_day_night(
        data_dir=args.data_dir,
        model_path=args.model_path,
        meta_path=args.meta_path,
        report_path=args.report_path,
    )
    print(json.dumps(res, indent=2))
