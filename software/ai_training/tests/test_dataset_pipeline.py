"""Unit tests for hybrid dataset ingestion, session-safe splitting, auditing, and training config."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "software" / "ai_training" / "training"
CORE_DIR = REPO_ROOT / "software" / "core_control"

if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from dataset_ingest import ingest_coco, ingest_yolo  # noqa: E402
from dataset_manager import audit_dataset, build_dataset, parse_source_spec  # noqa: E402
from dataset_schema import load_class_schema  # noqa: E402
from vision_detector import CLASS_HEIGHT_M, VisionDetector  # noqa: E402


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def _make_distinct_image(path: Path, seed: int, width: int = 160, height: int = 120) -> None:
    """Generate a structured synthetic image with a distinct gradient/shape for dHash uniqueness."""
    rng = np.random.default_rng(seed)
    y_grad = np.linspace(20, 220, height, dtype=np.int32)[:, None]
    x_grad = np.linspace(10, 200, width, dtype=np.int32)[None, :]
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :, 0] = ((y_grad + seed * 17) % 255).astype(np.uint8)
    img[:, :, 1] = ((x_grad + seed * 31) % 255).astype(np.uint8)
    img[:, :, 2] = rng.integers(0, 255, size=(height, width), dtype=np.uint8)
    cv2.rectangle(
        img,
        (10 + (seed * 13) % 60, 10 + (seed * 7) % 40),
        (90 + (seed * 11) % 60, 70 + (seed * 9) % 40),
        (255, 255, 255),
        -1,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img)


class DatasetPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.schema = load_class_schema()

    def test_ingest_coco_remaps_caps_and_keeps_background(self) -> None:
        coco_imgs = self.root / "coco_imgs"
        _make_distinct_image(coco_imgs / "a.jpg", 1)
        _make_distinct_image(coco_imgs / "b.jpg", 2)
        _make_distinct_image(coco_imgs / "bg.jpg", 3)

        coco_json = self.root / "instances.json"
        coco_json.write_text(
            json.dumps({
                "images": [
                    {"id": 1, "file_name": "a.jpg", "width": 160, "height": 120},
                    {"id": 2, "file_name": "b.jpg", "width": 160, "height": 120},
                    {"id": 3, "file_name": "bg.jpg", "width": 160, "height": 120},
                ],
                "categories": [
                    {"id": 0, "name": "person"},
                    {"id": 56, "name": "chair"},
                    {"id": 16, "name": "dog"},
                ],
                "annotations": [
                    {"id": 1, "image_id": 1, "category_id": 0, "bbox": [10, 10, 40, 80], "iscrowd": 0},
                    {"id": 2, "image_id": 1, "category_id": 56, "bbox": [80, 20, 40, 60], "iscrowd": 0},
                    {"id": 3, "image_id": 1, "category_id": 16, "bbox": [20, 20, 30, 30], "iscrowd": 0},
                    {"id": 4, "image_id": 2, "category_id": 0, "bbox": [20, 10, 40, 80], "iscrowd": 0},
                ],
            }),
            encoding="utf-8",
        )

        out = self.root / "curated_coco"
        report = ingest_coco(
            coco_json, coco_imgs, out, self.schema, split="train", max_per_class=1, bg_limit=1
        )
        self.assertEqual(report["saved_positive_images"], 1)
        self.assertEqual(report["saved_background_images"], 1)

        lbl_a = (out / "labels" / "train" / "coco_train__a.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lbl_a), 2)
        cls_ids = sorted(int(line.split()[0]) for line in lbl_a)
        self.assertEqual(cls_ids, [0, 4])  # person=0, chair=4; dog excluded

        lbl_bg = (out / "labels" / "train" / "coco_train__bg_bg.txt").read_text(encoding="utf-8")
        self.assertEqual(lbl_bg, "")

    def test_ingest_yolo_roboflow_layout_maps_shoe_and_drops_unmapped(self) -> None:
        src = self.root / "rf_shoes"
        _make_distinct_image(src / "train" / "images" / "shoe1.jpg", 10)
        _make_distinct_image(src / "train" / "images" / "other.jpg", 11)
        _make_distinct_image(src / "train" / "images" / "empty.jpg", 12)
        (src / "train" / "labels").mkdir(parents=True, exist_ok=True)
        (src / "train" / "labels" / "shoe1.txt").write_text(
            "0 0.5 0.5 0.2 0.2\n1 0.3 0.5 0.2 0.6\n2 0.7 0.5 0.2 0.3\n3 0.5 0.2 0.4 0.2\n",
            encoding="utf-8",
        )
        (src / "train" / "labels" / "other.txt").write_text("4 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        (src / "train" / "labels" / "empty.txt").write_text("", encoding="utf-8")
        (src / "data.yaml").write_text(
            yaml.safe_dump({
                "train": "train/images",
                "names": ["zapato", "persona_suelo", "silla_pata", "dining table", "unknown_item"],
            }),
            encoding="utf-8",
        )

        out = self.root / "curated_rf"
        report = ingest_yolo(src / "data.yaml", out, self.schema, source_tag="rf", source_type="public")
        self.assertEqual(report["saved_images"], 2)  # shoe1 + intentional empty background
        self.assertEqual(report["skipped_unmapped_only"], 1)  # other.jpg dropped

        remapped = (out / "labels" / "train" / "rf_train__shoe1.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual([int(ln.split()[0]) for ln in remapped], [11, 0, 4, 8])

    def test_build_preserves_session_isolation_and_train_only_repeat(self) -> None:
        src = self.root / "curated_robot"
        (src / "images" / "train").mkdir(parents=True)
        (src / "labels" / "train").mkdir(parents=True)
        (src / "ingest_meta.json").write_text(json.dumps({"source_type": "robot"}), encoding="utf-8")
        (src / "data.yaml").write_text(
            yaml.safe_dump({"path": ".", "train": "images/train", "nc": 14, "names": self.schema["names"]}),
            encoding="utf-8",
        )

        seed = 20
        for sess in ("sessA", "sessB", "sessC", "sessD"):
            for idx in range(2):
                seed += 1
                stem = f"{sess}__f{idx}"
                _make_distinct_image(src / "images" / "train" / f"{stem}.jpg", seed)
                (src / "labels" / "train" / f"{stem}.txt").write_text("11 0.5 0.5 0.2 0.2\n", encoding="utf-8")

        ready = self.root / "ready"
        manifest = build_dataset(
            [parse_source_spec(f"{src}:3")],
            ready,
            self.schema,
            val_ratio=0.25,
            test_ratio=0.25,
            seed=7,
        )

        train_sessions = set(manifest["sessions_per_split"]["train"])
        val_sessions = set(manifest["sessions_per_split"]["val"])
        test_sessions = set(manifest["sessions_per_split"]["test"])
        self.assertTrue(train_sessions.isdisjoint(val_sessions))
        self.assertTrue(train_sessions.isdisjoint(test_sessions))
        self.assertTrue(val_sessions.isdisjoint(test_sessions))
        # Val and test are never oversampled (2 images per session); train gets 3x repeat.
        self.assertEqual(manifest["images_per_split"]["val"], 2)
        self.assertEqual(manifest["images_per_split"]["test"], 2)
        self.assertEqual(manifest["images_per_split"]["train"], len(train_sessions) * 2 * 3)

    def test_audit_detects_corrupt_oob_and_cross_split_leakage(self) -> None:
        ds = self.root / "audit_ds"
        (ds / "images" / "train").mkdir(parents=True)
        (ds / "labels" / "train").mkdir(parents=True)
        (ds / "images" / "val").mkdir(parents=True)
        (ds / "labels" / "val").mkdir(parents=True)
        (ds / "data.yaml").write_text(
            yaml.safe_dump({"path": ".", "train": "images/train", "val": "images/val", "nc": 14, "names": self.schema["names"]}),
            encoding="utf-8",
        )

        _make_distinct_image(ds / "images" / "train" / "dup.jpg", 99)
        (ds / "labels" / "train" / "dup.txt").write_text("11 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        _make_distinct_image(ds / "images" / "val" / "dup_val.jpg", 99)
        (ds / "labels" / "val" / "dup_val.txt").write_text("11 0.5 0.5 0.2 0.2\n", encoding="utf-8")

        _make_distinct_image(ds / "images" / "train" / "bad_lbl.jpg", 100)
        (ds / "labels" / "train" / "bad_lbl.txt").write_text("99 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        _make_distinct_image(ds / "images" / "train" / "bg.jpg", 101)
        (ds / "labels" / "train" / "bg.txt").write_text("", encoding="utf-8")
        (ds / "images" / "train" / "corrupt.jpg").write_bytes(b"not-an-image")
        (ds / "labels" / "train" / "corrupt.txt").write_text("", encoding="utf-8")

        preview = ds / "preview.jpg"
        report = audit_dataset(ds, preview_path=preview)
        self.assertEqual(report["cross_split_leakage_count"], 1)
        self.assertEqual(report["splits"]["train"]["corrupt_images"], ["corrupt.jpg"])
        self.assertEqual(report["splits"]["train"]["background_images"], 1)
        self.assertTrue(any("class_oob=99" in msg for msg in report["splits"]["train"]["invalid_label_lines"]))
        self.assertTrue(preview.is_file())

    def test_collector_dedup_trainer_classes_and_vision_detector_shoe(self) -> None:
        collector = _load_module("collector_mod", TRAINING_DIR / "01_dataset_collector.py")
        trainer = _load_module("trainer_mod", TRAINING_DIR / "02_train_yolo_person.py")

        frame_a = np.full((120, 160, 3), 40, dtype=np.uint8)
        frame_b = np.full((120, 160, 3), 120, dtype=np.uint8)
        self.assertFalse(collector.should_keep_frame(frame_a, frame_a.copy(), min_frame_diff=4.0))
        self.assertTrue(collector.should_keep_frame(frame_b, frame_a, min_frame_diff=4.0))

        yaml_path = self.root / "data.yaml"
        yaml_path.write_text(yaml.safe_dump({"nc": 14, "names": self.schema["names"]}), encoding="utf-8")
        self.assertEqual(trainer.resolve_class_filter(["person", "chair", "shoe", "leg", "hand"], yaml_path), [0, 4, 11, 12, 13])
        with self.assertRaises(ValueError):
            trainer.resolve_class_filter(["56"], yaml_path)

        det = VisionDetector(mock=True)
        resolved = det._resolve_model_classes({0: "person", 11: "shoe", 12: "leg", 13: "hand", 8: "dining table"})
        self.assertEqual(resolved, {0: "person", 11: "shoe", 12: "leg", 13: "hand", 8: "dining_table"})
        for key in ("shoe", "leg", "hand"):
            self.assertIn(key, CLASS_HEIGHT_M)


if __name__ == "__main__":
    unittest.main()
