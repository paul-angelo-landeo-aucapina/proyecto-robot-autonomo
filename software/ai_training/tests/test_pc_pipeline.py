"""Offline unit tests for selective public downloaders, open-vocab autolabel, and PC pipeline orchestrator."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "software" / "ai_training" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from dataset_download import (  # noqa: E402
    OPENIMAGES_PRESETS,
    _safe_extract_zip,
    download_yolo_zip,
    parse_openimages_boxes,
    parse_openimages_shoe_boxes,
    select_coco_entries,
)
from dataset_ingest import autolabel_session  # noqa: E402
from dataset_schema import build_open_vocab_prompts, load_class_schema, load_teacher_model  # noqa: E402
from run_pc_pipeline import (  # noqa: E402
    get_pipeline_status,
    load_pipeline_config,
    run_autolabel_robot,
    run_build_and_audit,
    run_train_and_export,
)


def _write_sample_img(path: Path, seed: int) -> None:
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 255, size=(120, 160, 3), dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (100, 95), (240, 240, 240), -1)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img)


class PCPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.schema = load_class_schema()

    def test_select_coco_entries_filters_and_caps_by_rarest_class(self) -> None:
        coco_json = self.root / "coco.json"
        coco_json.write_text(
            json.dumps({
                "images": [
                    {"id": 1, "file_name": "p1.jpg", "width": 160, "height": 120},
                    {"id": 2, "file_name": "p2.jpg", "width": 160, "height": 120},
                    {"id": 3, "file_name": "b1.jpg", "width": 160, "height": 120},
                    {"id": 4, "file_name": "dog.jpg", "width": 160, "height": 120},
                    {"id": 5, "file_name": "bg.jpg", "width": 160, "height": 120},
                ],
                "categories": [
                    {"id": 0, "name": "person"},
                    {"id": 39, "name": "bottle"},
                    {"id": 16, "name": "dog"},
                ],
                "annotations": [
                    {"id": 1, "image_id": 1, "category_id": 0, "bbox": [10, 10, 40, 80], "iscrowd": 0},
                    {"id": 2, "image_id": 2, "category_id": 0, "bbox": [10, 10, 40, 80], "iscrowd": 0},
                    {"id": 3, "image_id": 3, "category_id": 39, "bbox": [50, 50, 20, 40], "iscrowd": 0},
                    {"id": 4, "image_id": 4, "category_id": 16, "bbox": [20, 20, 30, 30], "iscrowd": 0},
                ],
            }),
            encoding="utf-8",
        )
        entries_no_bg, ids_no_bg = select_coco_entries(coco_json, self.schema, max_per_class=1, bg_limit=0)
        self.assertEqual(ids_no_bg, {1, 3})  # bottle prioritized, person capped at 1, dog/bg excluded
        self.assertEqual(len(entries_no_bg), 2)

        entries, ids = select_coco_entries(coco_json, self.schema, max_per_class=1, bg_limit=1)
        self.assertIn(3, ids)
        self.assertEqual(len([i for i in ids if i in (1, 2)]), 1)
        self.assertEqual(len([i for i in ids if i in (4, 5)]), 1)  # 1 hard-negative/background selected
        self.assertEqual(len(entries), 3)

    def test_parse_openimages_boxes_for_shoe_leg_and_hand(self) -> None:
        classes_csv = self.root / "classes.csv"
        classes_csv.write_text(
            "/m/shoe,Footwear\n/m/boot,Boot\n/m/leg,Human leg\n/m/hand,Human hand\n/m/dog,Dog\n",
            encoding="utf-8",
        )
        bbox_csv = self.root / "bboxes.csv"
        bbox_csv.write_text(
            "ImageID,Source,LabelName,Confidence,XMin,XMax,YMin,YMax,IsOccluded,IsTruncated,IsGroupOf,IsDepiction,IsInside\n"
            "imgA,xclick,/m/shoe,1,0.2,0.6,0.4,0.8,0,0,0,0,0\n"
            "imgB,xclick,/m/boot,1,0.1,0.5,0.2,0.6,0,0,1,0,0\n"
            "imgL,xclick,/m/leg,1,0.1,0.3,0.2,0.9,0,0,0,0,0\n"
            "imgH,xclick,/m/hand,1,0.3,0.6,0.3,0.6,0,0,0,0,0\n"
            "imgC,xclick,/m/dog,1,0.1,0.5,0.2,0.6,0,0,0,0,0\n",
            encoding="utf-8",
        )
        boxes_shoe = parse_openimages_shoe_boxes(classes_csv, bbox_csv, target_class_id=11)
        self.assertEqual(list(boxes_shoe.keys()), ["imgA"])
        cls_id, xc, yc, bw, bh = boxes_shoe["imgA"][0]
        self.assertEqual(cls_id, 11)
        self.assertAlmostEqual(xc, 0.4)
        self.assertAlmostEqual(yc, 0.6)
        self.assertAlmostEqual(bw, 0.4)
        self.assertAlmostEqual(bh, 0.4)

        boxes_leg = parse_openimages_boxes(classes_csv, bbox_csv, target_class_id=12, target_labels=OPENIMAGES_PRESETS["leg"])
        self.assertEqual(list(boxes_leg.keys()), ["imgL"])
        self.assertEqual(boxes_leg["imgL"][0][0], 12)

        boxes_hand = parse_openimages_boxes(classes_csv, bbox_csv, target_class_id=13, target_labels=OPENIMAGES_PRESETS["hand"])
        self.assertEqual(list(boxes_hand.keys()), ["imgH"])
        self.assertEqual(boxes_hand["imgH"][0][0], 13)

    def test_download_yolo_zip_and_zip_slip_guard(self) -> None:
        src_dir = self.root / "src_zip_ds"
        _write_sample_img(src_dir / "images" / "train" / "s1.jpg", 5)
        (src_dir / "labels" / "train").mkdir(parents=True)
        (src_dir / "labels" / "train" / "s1.txt").write_text("0 0.5 0.5 0.3 0.2\n", encoding="utf-8")
        (src_dir / "data.yaml").write_text(
            yaml.safe_dump({"train": "images/train", "names": ["zapato"]}),
            encoding="utf-8",
        )

        good_zip = self.root / "shoes.zip"
        with zipfile.ZipFile(good_zip, "w") as zf:
            for p in src_dir.rglob("*"):
                if p.is_file():
                    zf.write(p, p.relative_to(src_dir))

        cur_out = self.root / "curated_shoes"
        report = download_yolo_zip(str(good_zip), self.root / "raw", cur_out, self.schema, tag="rf_shoes")
        self.assertEqual(report["saved_images"], 1)
        self.assertEqual(report["boxes_per_class"]["shoe"], 1)

        evil_zip = self.root / "evil.zip"
        with zipfile.ZipFile(evil_zip, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        with self.assertRaises(ValueError):
            _safe_extract_zip(evil_zip, self.root / "extract_target")

    def test_open_vocab_autolabel_and_orchestrator_status_build_train(self) -> None:
        cfg = load_pipeline_config()

        # Prepare raw robot session (unlabeled) + curated public source
        sess_dir = self.root / "datasets" / "raw" / "robot_captures" / "salon_01"
        _write_sample_img(sess_dir / "images" / "train" / "f1.jpg", 11)
        _write_sample_img(sess_dir / "images" / "train" / "f2.jpg", 12)

        cur_pub = self.root / "datasets" / "curated" / "openimages_shoe"
        _write_sample_img(cur_pub / "images" / "train" / "oi_val__s1.jpg", 21)
        _write_sample_img(cur_pub / "images" / "val" / "oi_test__s2.jpg", 22)
        (cur_pub / "labels" / "train").mkdir(parents=True)
        (cur_pub / "labels" / "val").mkdir(parents=True)
        (cur_pub / "labels" / "train" / "oi_val__s1.txt").write_text("11 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        (cur_pub / "labels" / "val" / "oi_test__s2.txt").write_text("11 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        (cur_pub / "ingest_meta.json").write_text(json.dumps({"source_type": "public"}), encoding="utf-8")
        # Also simulate legacy coco_indoor with ingest_train_meta.json only
        coco_cur = self.root / "datasets" / "curated" / "coco_indoor"
        _write_sample_img(coco_cur / "images" / "train" / "coco_train__c1.jpg", 25)
        (coco_cur / "labels" / "train").mkdir(parents=True)
        (coco_cur / "labels" / "train" / "coco_train__c1.txt").write_text("0 0.5 0.5 0.4 0.6\n", encoding="utf-8")
        (coco_cur / "ingest_train_meta.json").write_text(
            json.dumps({"source_type": "public", "boxes_per_class": {"person": 1}}),
            encoding="utf-8",
        )
        (coco_cur / "data.yaml").write_text(
            yaml.safe_dump({"train": "images/train", "nc": 14, "names": self.schema["names"]}),
            encoding="utf-8",
        )

        (cur_pub / "data.yaml").write_text(
            yaml.safe_dump({"train": "images/train", "val": "images/val", "nc": 14, "names": self.schema["names"]}),
            encoding="utf-8",
        )

        prompts = build_open_vocab_prompts(self.schema)
        self.assertEqual(prompts[11], "shoe")
        self.assertEqual(prompts[12], "human leg")
        self.assertEqual(prompts[13], "human hand")

        fake_box = MagicMock()
        fake_box.cls = np.array([11])
        fake_box.xyxy = np.array([[20.0, 30.0, 80.0, 90.0]])
        fake_model = MagicMock()
        fake_model.names = dict(enumerate(prompts))
        fake_model.predict.return_value = [SimpleNamespace(boxes=[fake_box])]
        world_cls = MagicMock(return_value=fake_model)

        with patch("ultralytics.YOLOWorld", world_cls):
            auto_report = run_autolabel_robot(cfg, self.schema, repo_root=self.root)
            loaded, is_ov = load_teacher_model("yolov8s-worldv2.pt", self.schema)
            self.assertTrue(is_ov)
            self.assertIs(loaded, fake_model)
        self.assertEqual(auto_report["salon_01"]["saved_images"], 2)
        self.assertEqual(auto_report["salon_01"]["boxes_per_class"]["shoe"], 2)
        self.assertGreaterEqual(fake_model.set_classes.call_count, 1)

        built = run_build_and_audit(cfg, self.schema, repo_root=self.root)
        self.assertEqual(built["audit"]["cross_split_leakage_count"], 0)
        self.assertTrue((self.root / "datasets" / "ready" / "indoor_v1" / "audit_preview.jpg").is_file())
        self.assertTrue((self.root / "dataset_indoor" / "data.yaml").is_file())

        status = get_pipeline_status(cfg, self.schema, repo_root=self.root)
        self.assertTrue(status["ready_dataset"]["built"])
        self.assertFalse(status["rpi_ncnn_model"]["is_custom_model"])
        coco_entry = next(c for c in status["curated_sources"] if c["name"] == "coco_indoor")
        self.assertEqual(coco_entry["source_type"], "public")
        self.assertEqual(coco_entry["boxes_per_class"]["person"], 1)

        # Verify train-export subprocess orchestration arguments without invoking real GPU training
        stage2_best = self.root / "entrenamiento_yolo_robot" / "detector_robot_indoor_stage2" / "weights" / "best.pt"
        stage2_best.parent.mkdir(parents=True, exist_ok=True)
        stage2_best.write_bytes(b"weights")
        with patch("run_pc_pipeline.subprocess.run") as mock_run:
            run_train_and_export(cfg, repo_root=self.root)
        self.assertEqual(mock_run.call_count, 2)
        self.assertIn("--two-stage", mock_run.call_args_list[0].args[0])
        self.assertIn("--format", mock_run.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
