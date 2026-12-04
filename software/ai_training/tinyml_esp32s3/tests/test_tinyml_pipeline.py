#!/usr/bin/env python3
"""End-to-end tests for the ESP32-S3 TinyML ToF + phone-route pipeline."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PKG_DIR = Path(__file__).resolve().parents[1]
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

from dataset_builder import encode_features, generate_synthetic_dataset
from export_esp32s3_int8 import export_esp32s3
from train_tinyml import train_model


class TinyMLPipelineTests(unittest.TestCase):
    def test_end_to_end_train_export_and_cpp_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ds_path = root / "dataset.npz"
            art_dir = root / "artifacts"
            rt_dir = root / "runtime"

            x, y = generate_synthetic_dataset(samples=4000, seed=7)
            self.assertEqual(x.shape, (4000, 8))
            self.assertEqual(set(np.unique(y).tolist()), {0, 1, 2, 3})
            np.savez_compressed(ds_path, x=x, y=y)

            metrics = train_model(ds_path, art_dir, epochs=35)
            self.assertGreaterEqual(metrics["val_accuracy"], 0.94)
            self.assertGreaterEqual(metrics["emergency_stop_recall"], 0.95)

            exp = export_esp32s3(art_dir / "tinyml_tof_nav.pt", ds_path, rt_dir)
            self.assertGreaterEqual(exp["quant_parity"], 0.96)
            self.assertLess(exp["model_bytes"], 4096)

            # Verify exported C++ header compiles and respects deterministic safety stop
            gpp = shutil.which("g++")
            if gpp:
                test_cpp = root / "host_test.cpp"
                test_bin = root / "host_test"
                test_cpp.write_text(
                    """
#include <cassert>
#include "tof_tinyml_inference.h"
int main() {
    TinyMLTelemetryInput stop_in{60.0f, 800.0f, -200.0f, 0.0f, 60.0f, 10.0f, 0.7f};
    assert(tinyml_infer_action(stop_in) == TINYML_EMERGENCY_STOP);

    TinyMLTelemetryInput clear_in{1500.0f, 1500.0f, 0.0f, 0.0f, 1500.0f, 5.0f, 0.7f};
    assert(tinyml_infer_action(clear_in) == TINYML_FOLLOW_ROUTE);

    TinyMLU1Telemetry tel{};
    assert(tinyml_parse_u1_telemetry("TEL:642,1205,12.4,7.92,1", tel));
    assert(tel.front_mm == 642.0f && tel.rear_mm == 1205.0f && tel.u1_state == 1);
    assert(tinyml_parse_u1_telemetry("TEL,300,900,-15.0", tel));
    assert(tel.front_mm == 300.0f && tel.rear_mm == 900.0f);
    assert(!tinyml_parse_u1_telemetry("NOISE:1,2,3", tel));
    return 0;
}
""",
                    encoding="utf-8",
                )
                subprocess.run([gpp, "-std=c++17", f"-I{rt_dir}", str(test_cpp), "-o", str(test_bin)], check=True)
                subprocess.run([str(test_bin)], check=True)


if __name__ == "__main__":
    unittest.main()
