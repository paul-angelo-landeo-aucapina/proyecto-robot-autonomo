"""Native inference and provisioning regressions; never contact robot hardware."""

import builtins
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from vision_detector import VisionDetector


class NativeInferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.model = Path(self.tmp.name)
        (self.model / "metadata.yaml").write_text(
            "task: detect\nimgsz: [256, 256]\nend2end: false\n"
            "names: {0: person, 1: chair, 2: car}\n"
        )
        for name in ("model.ncnn.param", "model.ncnn.bin"):
            (self.model / name).touch()
        self.output = np.zeros((7, 4), dtype=np.float32)
        self.output[:4] = np.array([[160, 161, 160, 80], [128]*4, [64]*4, [64]*4])
        self.output[4:] = [[.9, .8, .1, .7], [.1, .1, .85, .1], [.1, .1, .1, .95]]
        self.net = MagicMock()
        self.net.load_param.return_value = self.net.load_model.return_value = 0
        self.ex = self.net.create_extractor.return_value
        self.ex.input.return_value = 0
        self.ex.extract.side_effect = lambda name: (0, self.output)
        self.fake = SimpleNamespace(Net=lambda: self.net, Mat=lambda x: x)

    def detector(self, **kwargs):
        with patch.dict(sys.modules, {"ncnn": self.fake, "ultralytics": None, "torch": None}):
            return VisionDetector(str(self.model), **kwargs)

    def test_native_detection_preserves_geometry_classes_and_nms(self):
        det = self.detector()
        frame = np.full((160, 320, 3), (10, 20, 30), dtype=np.uint8)
        with patch.dict(sys.modules, {"ncnn": self.fake}):
            detections = det.detect(frame)
        # Same-class duplicate suppressed, overlapping different class retained;
        # car wins the fourth candidate, so it must not become a person.
        self.assertEqual([d.label for d in detections], ["person", "chair"])
        self.assertEqual([d.bbox for d in detections], [(160, 40, 240, 120)] * 2)
        self.assertAlmostEqual(detections[0].conf, .9, places=6)
        self.assertLess(detections[0].bearing_rad, 0)
        self.assertTrue(.25 <= detections[0].dist_est_m <= 6)
        tensor = self.ex.input.call_args.args[1]
        self.assertEqual(tensor.shape, (3, 256, 256))
        np.testing.assert_allclose(tensor[:, 128, 128], np.array([30, 20, 10]) / 255, atol=1e-7)
        np.testing.assert_allclose(tensor[:, 0, 0], 114 / 255, atol=1e-7)
        self.assertEqual(det.detect(None), [])

    def test_static_size_and_extraction_failures_are_not_silent(self):
        with self.assertRaisesRegex(ValueError, "256"):
            self.detector(imgsz=320)
        det = self.detector()
        self.ex.extract.side_effect = lambda name: (-1, None)
        with patch.dict(sys.modules, {"ncnn": self.fake}), self.assertRaises(RuntimeError):
            det.detect(np.zeros((256, 256, 3), np.uint8))

    def test_odd_resize_restores_actual_gain_per_axis(self):
        self.output[:] = 0
        self.output[:, 0] = [128, 143, 64, 94, .9, .1, .1]
        det = self.detector()
        with patch.dict(sys.modules, {"ncnn": self.fake}):
            detections = det.detect(np.zeros((241, 319, 3), np.uint8))
        # Resize rounds to 256x193 with top padding 31. The actual
        # vertical gain is 193/241, not the nominal horizontal 256/319.
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0].bbox, (120, 81, 199, 199))
        from vision_detector import estimate_monocular_distance
        focal = (319 * .5) / np.tan(np.radians(62.2) * .5)
        self.assertAlmostEqual(
            detections[0].dist_est_m, estimate_monocular_distance("person", 118, 241, focal),
        )

    def test_native_empty_predictions_and_load_failure(self):
        det = self.detector()
        self.output[:] = 0
        with patch.dict(sys.modules, {"ncnn": self.fake}):
            self.assertEqual(det.detect(np.zeros((256, 256, 3), np.uint8)), [])
        self.net.load_model.return_value = -1
        with self.assertRaises(RuntimeError):
            self.detector()

    def test_optional_pc_backend_and_mock_keep_previous_behavior(self):
        model = MagicMock()
        model.names = {0: "person"}
        box = MagicMock()
        box.cls = np.array([0])
        box.conf = np.array([.8])
        box.xyxy = np.array([[10., 20., 50., 100.]])
        model.predict.return_value = [SimpleNamespace(boxes=[box])]
        yolo = MagicMock(return_value=model)
        with patch.dict(sys.modules, {"ultralytics": SimpleNamespace(YOLO=yolo)}):
            det = VisionDetector("optional.pt")
            self.assertEqual(det.detect(np.zeros((120, 160, 3), np.uint8))[0].bbox, (10, 20, 50, 100))
            yolo.assert_called_once_with("optional.pt", task="detect")
        with patch.dict(sys.modules, {"ultralytics": None, "ncnn": None}):
            self.assertEqual(VisionDetector(mock=True).detect(None), [])

    def test_bundled_model_runs_without_torch_or_ultralytics(self):
        real_import = builtins.__import__

        def lightweight_import(name, *args, **kwargs):
            if name.split(".")[0] in {"torch", "ultralytics"}:
                raise AssertionError(f"Heavy runtime import: {name}")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=lightweight_import):
            det = VisionDetector(str(CORE / "models/yolo11n_ncnn_model"))
            self.assertEqual(det.detect(np.zeros((240, 320, 3), np.uint8)), [])


class ProvisioningTests(unittest.TestCase):
    def test_pi_requirements_do_not_pull_training_stack(self):
        requirements = (CORE / "requirements_rpi.txt").read_text().lower()
        packages = [line.split(">")[0].strip() for line in requirements.splitlines()
                    if line.strip() and not line.startswith("#")]
        self.assertNotIn("ultralytics", packages)
        self.assertNotIn("torch", packages)
        self.assertIn("pyyaml", packages)

    def test_setup_keeps_pip_temporaries_off_ram_and_cleans_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "robot"
            tools = root / "tools"
            tools.mkdir()
            log = root / "calls"
            # Stub privileged actions and venv creation: no packages or host
            # configuration are changed by this public-script test.
            (tools / "sudo").write_text("#!/bin/sh\nexit 0\n")
            (tools / "python3").write_text(
                "#!/bin/sh\nfor arg do target=\"$arg\"; done\n"
                "mkdir -p \"$target/bin\"\n"
                "cat > \"$target/bin/pip\" <<'STUB'\n"
                "#!/bin/sh\n"
                "printf '%s|%s|%s\\n' \"$TMPDIR\" \"$PIP_NO_CACHE_DIR\" \"$*\" >> \"$CALL_LOG\"\n"
                "STUB\n"
                "cp \"$target/bin/pip\" \"$target/bin/python\"\n"
                "chmod +x \"$target/bin/\"*\n"
            )
            for tool in tools.iterdir():
                tool.chmod(0o755)
            env = dict(os.environ, APP_DIR=str(app), CALL_LOG=str(log),
                       PATH=f"{tools}:{os.environ['PATH']}")
            result = subprocess.run(["bash", str(CORE / "deploy/setup_rpi.sh")],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            pip_calls = [line.split("|") for line in log.read_text().splitlines()]
            self.assertGreaterEqual(len(pip_calls), 2)
            for tempdir, nocache, _ in pip_calls:
                self.assertTrue(Path(tempdir).is_relative_to(app), tempdir)
                self.assertEqual(nocache, "1")
                self.assertFalse(Path(tempdir).exists())


if __name__ == "__main__":
    unittest.main()
