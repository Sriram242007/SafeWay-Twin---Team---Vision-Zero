"""Audit all raw datasets in DataSet/ and document anomalies, duplicates, and out-of-scope files."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import sqlite3
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from .config import (
    BHARATPOTHOLE_DIR,
    GCC_GPKG,
    GT_DETECTION_DIR,
    INDIASCENE365_DIR,
    MORTH_DIR,
    PROCESSED_ROOT,
)


def _file_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_gcc_gpkg() -> dict:
    """Verify geographic bounding box of gcc-states.gpkg to check India overlap."""
    con = sqlite3.connect(str(GCC_GPKG))
    cur = con.cursor()
    minx, maxx, miny, maxy = 1e9, -1e9, 1e9, -1e9
    checked = 0
    for (blob,) in cur.execute("SELECT geom FROM gis_osm_roads_free"):
        if blob is None or len(blob) < 40:
            continue
        env_type = (blob[3] >> 1) & 0x07
        if env_type == 1:
            x1, x2, y1, y2 = struct.unpack("<dddd", blob[8:40])
            minx, maxx = min(minx, x1), max(maxx, x2)
            miny, maxy = min(miny, y1), max(maxy, y2)
            checked += 1
    total_roads = cur.execute("SELECT COUNT(*) FROM gis_osm_roads_free").fetchone()[0]
    con.close()

    overlaps_india = (maxx >= 68.0 and minx <= 97.5 and maxy >= 6.5 and miny <= 37.5)
    return {
        "file": str(GCC_GPKG),
        "total_roads": int(total_roads),
        "checked_envelopes": int(checked),
        "lon_range": [round(minx, 4), round(maxx, 4)],
        "lat_range": [round(miny, 4), round(maxy, 4)],
        "overlaps_india": overlaps_india,
        "status": "EXCLUDED_OUT_OF_REGION_GCC_STATES",
        "reason": "Covers Arabian Peninsula / Gulf Cooperation Council states (UAE, Saudi Arabia, Bahrain, etc.), 0 overlap with India.",
    }


def audit_gt_detection(out_dir: Path) -> dict:
    """Parse gt_detection COCO JSONs and export summary + annotation CSV."""
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {"files": {}, "status": "METADATA_ONLY_MISSING_IMAGES"}
    rows = []

    for fn in sorted(os.listdir(GT_DETECTION_DIR)):
        fp = GT_DETECTION_DIR / fn
        data = json.loads(fp.read_text(encoding="utf-8"))
        cats = {c["id"]: c["name"] for c in data.get("categories", [])}
        imgs = {im["id"]: im for im in data.get("images", [])}
        anns = data.get("annotations", [])
        cat_counts = Counter(cats.get(a["category_id"], str(a["category_id"])) for a in anns)
        prefixes = Counter(im["file_name"].split("/")[0] for im in imgs.values())

        summary["files"][fn] = {
            "num_images": len(imgs),
            "num_annotations": len(anns),
            "category_counts": dict(cat_counts),
            "path_prefixes": dict(prefixes),
        }
        split_name = "train" if "train" in fn else ("val" if "val" in fn else "test")
        for a in anns:
            im = imgs.get(a["image_id"], {})
            rows.append({
                "split": split_name,
                "image_id": a["image_id"],
                "file_name": im.get("file_name", ""),
                "width": im.get("width", 0),
                "height": im.get("height", 0),
                "category_id": a["category_id"],
                "category_name": cats.get(a["category_id"], ""),
                "bbox_x": a["bbox"][0],
                "bbox_y": a["bbox"][1],
                "bbox_w": a["bbox"][2],
                "bbox_h": a["bbox"][3],
                "area": a.get("area", 0),
            })

    (out_dir / "gt_detection_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if rows:
        with open(out_dir / "gt_detection_annotations.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    return summary


def audit_morth() -> dict:
    """Detect duplicate MoRTH CSV files by MD5 hash."""
    hashes = {}
    duplicates = []
    for fn in sorted(os.listdir(MORTH_DIR)):
        fp = MORTH_DIR / fn
        if not fp.is_file():
            continue
        md5 = _file_md5(fp)
        if md5 in hashes:
            duplicates.append({"file": fn, "duplicate_of": hashes[md5], "md5": md5})
        else:
            hashes[md5] = fn
    return {"total_files": len(hashes) + len(duplicates), "unique_files": len(hashes), "duplicates": duplicates}


def audit_bharatpothole_raw() -> dict:
    """Audit raw BharatPotHole split leakage and mixed polygon/bbox labels."""
    split_sessions = {}
    label_token_counts = Counter()
    total_images = 0
    for sp in ("train", "valid", "test"):
        imgs = os.listdir(BHARATPOTHOLE_DIR / sp / "images")
        total_images += len(imgs)
        split_sessions[sp] = {fn.split("_frame_")[0] for fn in imgs}
        for lfn in os.listdir(BHARATPOTHOLE_DIR / sp / "labels"):
            for line in (BHARATPOTHOLE_DIR / sp / "labels" / lfn).read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if parts:
                    label_token_counts["bbox_5col" if len(parts) == 5 else "polygon_gt5col"] += 1
    return {
        "total_raw_images": total_images,
        "train_valid_session_overlap": len(split_sessions["train"] & split_sessions["valid"]),
        "train_test_session_overlap": len(split_sessions["train"] & split_sessions["test"]),
        "valid_test_session_overlap": len(split_sessions["valid"] & split_sessions["test"]),
        "raw_annotation_formats": dict(label_token_counts),
    }


def audit_indiascene365_raw() -> dict:
    """Audit IndiaScene365 image duplicates and corrupted XML Day labels."""
    hashes = Counter()
    total_pngs = 0
    for rel in (
        "Day2Rainy/Day/Train A", "Day2Rainy/Day/Test A",
        "Day2Rainy/Rainy/Train B", "Day2Rainy/Rainy/Test B",
        "Day2fog/Day/Train A", "Day2fog/Day/Test A",
        "Day2fog/foggy/Train B", "Day2fog/foggy/Test B",
    ):
        d = INDIASCENE365_DIR / rel
        for fn in os.listdir(d):
            total_pngs += 1
            hashes[_file_md5(d / fn)] += 1

    day_xml_classes = Counter()
    day_xml_dir = INDIASCENE365_DIR / "XML Files" / "Day"
    for fn in os.listdir(day_xml_dir):
        tree = ET.parse(day_xml_dir / fn)
        for obj in tree.findall("object"):
            day_xml_classes[obj.findtext("name")] += 1

    return {
        "total_png_files": total_pngs,
        "unique_png_hashes": len(hashes),
        "duplicate_png_files": total_pngs - len(hashes),
        "corrupted_day_xml_class_names": dict(day_xml_classes),
    }


def run_audit() -> dict:
    out_dir = PROCESSED_ROOT / "audits"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "gcc_states_gpkg": audit_gcc_gpkg(),
        "gt_detection": audit_gt_detection(out_dir),
        "morth": audit_morth(),
        "bharatpothole_raw": audit_bharatpothole_raw(),
        "indiascene365_raw": audit_indiascene365_raw(),
    }
    (out_dir / "dataset_audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
