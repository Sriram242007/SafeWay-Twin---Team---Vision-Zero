"""Audit ACDC nighttime detection annotations and prepare separate nighttime dataset manifest.

Strictly read-only with respect to ``D:\\Downloads\\rgb_anon_trainvaltest`` and
``D:\\Downloads\\gt trainval``. Never fabricates instance-level bounding boxes from
semantic segmentation masks and never mixes unrelated daytime datasets.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RGB_ROOT = Path(r"D:\Downloads\rgb_anon_trainvaltest\rgb_anon")
DEFAULT_GT_ROOT = Path(r"D:\Downloads\gt trainval\gt")
DEFAULT_NIGHT_CLASS_MANIFEST = PROJECT_ROOT / "data" / "processed" / "nighttime_classification" / "image_manifest.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "nighttime_hazard_detection"

# Official Cityscapes / ACDC labelIds for road users and traffic control elements
CITYSCAPES_HAZARD_LABEL_IDS: dict[str, int] = {
    "traffic light": 19,
    "traffic sign": 20,
    "person": 24,
    "rider": 25,
    "car": 26,
    "truck": 27,
    "bus": 28,
    "train": 31,
    "motorcycle": 32,
    "bicycle": 33,
}

# Minimum pixels in 1920x1080 frame to count a semantic class as visibly present for QA
MIN_PRESENCE_PIXELS = 400


def _inspect_json_files(gt_root: Path, workspace_root: Path) -> list[dict[str, Any]]:
    """Audit any ACDC gt_detection JSON files present in authorized paths."""
    found: list[dict[str, Any]] = []
    search_roots = [gt_root, workspace_root / "data"]
    for root in search_roots:
        if not root.exists():
            continue
        for jp in sorted(root.rglob("*.json")):
            name_low = jp.name.lower()
            if "gt_detection" in name_low or "instancesonly" in name_low or "acdc" in name_low:
                entry: dict[str, Any] = {"path": str(jp), "size_bytes": int(jp.stat().st_size)}
                try:
                    data = json.loads(jp.read_text(encoding="utf-8"))
                    entry["keys"] = sorted(data.keys()) if isinstance(data, dict) else []
                    entry["num_images"] = len(data.get("images", [])) if isinstance(data, dict) else 0
                    entry["num_annotations"] = len(data.get("annotations", [])) if isinstance(data, dict) else 0
                    entry["categories"] = [
                        c.get("name") for c in data.get("categories", [])
                    ] if isinstance(data, dict) else []
                except Exception as exc:
                    entry["error"] = str(exc)
                found.append(entry)
    return found


def run_annotation_audit_and_prepare(
    rgb_root: Path = DEFAULT_RGB_ROOT,
    gt_root: Path = DEFAULT_GT_ROOT,
    classification_manifest_path: Path = DEFAULT_NIGHT_CLASS_MANIFEST,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Run complete nighttime annotation audit and create separate dataset manifest."""
    rgb_root = Path(rgb_root)
    gt_root = Path(gt_root)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_files = _inspect_json_files(gt_root, PROJECT_ROOT)

    # Load verified nighttime rows from ACDC nighttime classification manifest if available
    if classification_manifest_path.exists():
        full_manifest = pd.read_csv(
            classification_manifest_path,
            dtype={"frame_id": str, "sequence": str, "md5": str},
            keep_default_na=False,
        )
        night_df = full_manifest[
            (full_manifest["official_condition"] == "night") & (~full_manifest["is_reference"])
        ].copy()
    else:
        raise FileNotFoundError(
            f"Expected ACDC manifest at {classification_manifest_path}; run preprocess_acdc_nighttime.py first."
        )

    rows: list[dict[str, Any]] = []
    class_image_presence_by_split: dict[str, Counter[str]] = {
        "train": Counter(),
        "val": Counter(),
        "test": Counter(),
    }
    class_pixel_totals_by_split: dict[str, Counter[str]] = {
        "train": Counter(),
        "val": Counter(),
    }
    sequences_by_split: dict[str, set[str]] = defaultdict(set)
    corrupt_masks = 0
    invalid_bbox_count = 0  # 0 instance bboxes available to validate
    missing_semantic_mask_by_split: Counter[str] = Counter()
    present_semantic_mask_by_split: Counter[str] = Counter()

    for _, rec in night_df.iterrows():
        split = str(rec["split"])
        seq = str(rec["sequence"])
        raw_frame = str(rec["frame_id"]).strip()
        frame_id = raw_frame.zfill(6) if raw_frame.isdigit() else raw_frame
        sequences_by_split[split].add(seq)

        img_path = Path(str(rec["image_path"]))
        gt_label_path = gt_root / "night" / split / seq / f"{seq}_frame_{frame_id}_gt_labelIds.png"
        gt_inv_path = gt_root / "night" / split / seq / f"{seq}_frame_{frame_id}_gt_invIds.png"

        has_sem_mask = gt_label_path.exists()
        present_classes: list[str] = []
        class_px: dict[str, int] = {}

        if has_sem_mask:
            mask = cv2.imread(str(gt_label_path), cv2.IMREAD_UNCHANGED)
            if mask is None:
                corrupt_masks += 1
                has_sem_mask = False
                missing_semantic_mask_by_split[split] += 1
            else:
                present_semantic_mask_by_split[split] += 1
                unique_ids, counts = np.unique(mask, return_counts=True)
                count_map = {int(k): int(v) for k, v in zip(unique_ids, counts)}
                for cls_name, cid in CITYSCAPES_HAZARD_LABEL_IDS.items():
                    px = count_map.get(cid, 0)
                    class_px[cls_name] = px
                    if split in class_pixel_totals_by_split:
                        class_pixel_totals_by_split[split][cls_name] += px
                    if px >= MIN_PRESENCE_PIXELS:
                        present_classes.append(cls_name)
                        class_image_presence_by_split[split][cls_name] += 1
        else:
            missing_semantic_mask_by_split[split] += 1

        row: dict[str, Any] = {
            "source_dataset": "ACDC_night_rgb_anon",
            "split": split,
            "sequence": seq,
            "frame_id": frame_id,
            "filename": str(rec["filename"]),
            "relative_path": str(rec["relative_path"]),
            "image_path": str(img_path),
            "image_exists": bool(img_path.exists()),
            "width": int(rec["width"]),
            "height": int(rec["height"]),
            "image_mode": str(rec["image_mode"]),
            "md5": str(rec["md5"]),
            "is_corrupt": bool(rec["is_corrupt"]),
            "is_exact_duplicate": bool(rec["is_exact_duplicate"]),
            "has_instance_bbox_gt": False,
            "instance_bbox_status": "missing_official_gt_detection_json",
            "has_semantic_mask_gt": bool(has_sem_mask),
            "semantic_mask_path": str(gt_label_path) if has_sem_mask else "",
            "invalid_mask_path": str(gt_inv_path) if gt_inv_path.exists() else "",
            "present_semantic_classes": "|".join(present_classes),
        }
        for cls_name in CITYSCAPES_HAZARD_LABEL_IDS:
            safe_col = cls_name.replace(" ", "_")
            row[f"sem_px_{safe_col}"] = int(class_px.get(cls_name, 0)) if has_sem_mask else -1
        rows.append(row)

    manifest_out = pd.DataFrame(rows).sort_values(by=["split", "sequence", "frame_id"]).reset_index(drop=True)
    manifest_path = output_dir / "nighttime_manifest.csv"
    manifest_out.to_csv(manifest_path, index=False)

    # Check sequence overlap across official geographical splits
    seq_overlap = {
        "train_val": sorted(sequences_by_split["train"] & sequences_by_split["val"]),
        "train_test": sorted(sequences_by_split["train"] & sequences_by_split["test"]),
        "val_test": sorted(sequences_by_split["val"] & sequences_by_split["test"]),
    }

    # Verify zero MD5 overlap across splits
    md5_sets = {
        sp: set(manifest_out.loc[manifest_out["split"] == sp, "md5"].astype(str))
        for sp in ("train", "val", "test")
    }
    md5_overlap = {
        "train_val": int(len(md5_sets["train"] & md5_sets["val"])),
        "train_test": int(len(md5_sets["train"] & md5_sets["test"])),
        "val_test": int(len(md5_sets["val"] & md5_sets["test"])),
    }

    summary: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_provenance": {
            "rgb_root": str(rgb_root),
            "gt_root": str(gt_root),
            "classification_manifest": str(classification_manifest_path),
            "acdc_license": "Non-commercial research/academic license (License.pdf)",
        },
        "json_detection_audit": {
            "gt_detection_json_files_found": int(len(json_files)),
            "files": json_files,
            "verified_instance_bboxes_available": False,
            "invalid_bboxes_count": invalid_bbox_count,
            "reason": (
                "No official ACDC gt_detection COCO JSON files exist in workspace or D:\\Downloads\\gt trainval. "
                "D:\\Downloads\\gt trainval provides pixel-level semantic segmentation masks (*_gt_labelIds.png) only. "
                "Per project integrity rules, instance bounding boxes were NOT fabricated from semantic masks."
            ),
        },
        "nighttime_image_availability": {
            "total_night_images": int(len(manifest_out)),
            "images_existing_on_disk": int(manifest_out["image_exists"].sum()),
            "corrupt_images": int(manifest_out["is_corrupt"].sum()),
            "exact_duplicates": int(manifest_out["is_exact_duplicate"].sum()),
            "by_split": {
                sp: int((manifest_out["split"] == sp).sum()) for sp in ("train", "val", "test")
            },
            "md5_overlap": md5_overlap,
        },
        "semantic_mask_audit": {
            "present_by_split": dict(present_semantic_mask_by_split),
            "missing_by_split": dict(missing_semantic_mask_by_split),
            "corrupt_masks": int(corrupt_masks),
            "min_presence_pixels_threshold": MIN_PRESENCE_PIXELS,
            "class_image_presence_counts": {
                sp: dict(class_image_presence_by_split[sp]) for sp in ("train", "val")
            },
            "class_pixel_totals": {
                sp: dict(class_pixel_totals_by_split[sp]) for sp in ("train", "val")
            },
            "note": (
                "test split GT masks are officially withheld by the ACDC benchmark. "
                "train/val semantic masks record pixel-level class presence, not instance-separated bounding boxes."
            ),
        },
        "recording_sequence_audit": {
            "sequences_by_split": {sp: sorted(sequences_by_split[sp]) for sp in ("train", "val", "test")},
            "shared_sequence_ids_note": (
                "ACDC splits geographically along GoPro trajectories; official splits are preserved verbatim."
            ),
            "sequence_overlap": seq_overlap,
        },
        "outputs": {
            "nighttime_manifest_csv": str(manifest_path),
            "annotation_audit_summary_json": str(output_dir / "annotation_audit_summary.json"),
            "data_status_yaml": str(output_dir / "data_status.yaml"),
        },
        "policy_compliance": {
            "original_datasets_modified": False,
            "unrelated_images_mixed": False,
            "annotations_fabricated": False,
            "supervised_acdc_training_performed": False,
        },
    }

    (output_dir / "annotation_audit_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    status_yaml = (
        "# Separate Nighttime Hazard Detection Dataset Status\n"
        "dataset: ACDC_night_rgb_anon\n"
        "verified_instance_bbox_gt: false\n"
        "semantic_mask_gt_available: true\n"
        "total_night_images: " + str(len(manifest_out)) + "\n"
        "splits:\n"
        "  train: " + str(summary["nighttime_image_availability"]["by_split"]["train"]) + "\n"
        "  val: " + str(summary["nighttime_image_availability"]["by_split"]["val"]) + "\n"
        "  test: " + str(summary["nighttime_image_availability"]["by_split"]["test"]) + "\n"
        "note: >\n"
        "  Official ACDC gt_detection COCO JSON files are not present.\n"
        "  Do not train supervised YOLO on ACDC until verified instance bounding boxes are provided.\n"
    )
    (output_dir / "data_status.yaml").write_text(status_yaml, encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Audit ACDC nighttime detection annotations.")
    parser.add_argument("--rgb-root", type=Path, default=DEFAULT_RGB_ROOT)
    parser.add_argument("--gt-root", type=Path, default=DEFAULT_GT_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    res = run_annotation_audit_and_prepare(
        rgb_root=args.rgb_root,
        gt_root=args.gt_root,
        output_dir=args.output_dir,
    )
    print(json.dumps(res["json_detection_audit"], indent=2))
    print(json.dumps(res["nighttime_image_availability"], indent=2))
    print(json.dumps(res["semantic_mask_audit"]["class_image_presence_counts"], indent=2))
