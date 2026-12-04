#!/usr/bin/env python3
"""Quantize trained PyTorch TinyML MLP to symmetric INT8 and emit C++ headers + ESP32-S3 node sketch."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import numpy as np
import torch

from dataset_builder import CLASS_NAMES, FEATURE_NAMES
from train_tinyml import TinyMLToFNavNet


def quantize_tensor_int8(arr: np.ndarray) -> tuple[np.ndarray, float]:
    """Quantize float32 tensor symmetrically to int8 [-127, 127]."""
    max_abs = float(np.max(np.abs(arr)))
    scale = max(max_abs / 127.0, 1e-8)
    q = np.clip(np.round(arr / scale), -127, 127).astype(np.int8)
    return q, scale


def quantize_linear_layer(
    weight: np.ndarray, bias: np.ndarray, input_scale: float
) -> tuple[np.ndarray, np.ndarray, float, float]:
    """Quantize linear weights (int8) and bias (int32) with calibrated output activation scale."""
    q_w, w_scale = quantize_tensor_int8(weight)
    acc_scale = input_scale * w_scale
    q_b = np.round(bias / acc_scale).astype(np.int32)
    return q_w, q_b, w_scale, acc_scale


def run_int8_inference(
    x_raw: np.ndarray,
    mean: np.ndarray,
    std: np.ndarray,
    layer_params: list[tuple[np.ndarray, np.ndarray, float, float]],
) -> np.ndarray:
    """Reference integer-arithmetic inference matching the exported C++ ESP32-S3 header."""
    x_norm = (x_raw - mean) / std
    in_scale = max(float(np.max(np.abs(x_norm))) / 127.0, 1e-8) if x_norm.ndim == 1 else layer_params[0][3]
    # Use fixed calibrated input scale stored in layer 0 metadata
    in_scale = layer_params[0][3]
    act = np.clip(np.round(x_norm / in_scale), -127, 127).astype(np.int32)

    for idx, (q_w, q_b, w_scale, layer_in_scale) in enumerate(layer_params):
        acc = act @ q_w.T.astype(np.int32) + q_b
        if idx < len(layer_params) - 1:
            acc = np.maximum(acc, 0)
            next_in_scale = layer_params[idx + 1][3]
            ratio = (layer_in_scale * w_scale) / next_in_scale
            act = np.clip(np.round(acc.astype(np.float64) * ratio), -127, 127).astype(np.int32)
        else:
            out_scale = layer_in_scale * w_scale
            return acc.astype(np.float32) * out_scale
    raise RuntimeError("Empty layer list")


def format_c_array(name: str, ctype: str, arr: np.ndarray) -> str:
    flat = ", ".join(str(int(v)) for v in arr.flatten())
    return f"static const {ctype} {name}[{arr.size}] = {{ {flat} }};"


def export_esp32s3(ckpt_path: Path, dataset_path: Path, runtime_dir: Path) -> dict[str, float]:
    """Calibrate activation scales on validation data, emit C++ INT8 headers, and report parity."""
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    model = TinyMLToFNavNet(in_dim=len(FEATURE_NAMES), num_classes=len(CLASS_NAMES))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    mean = np.array(ckpt["mean"], dtype=np.float32)
    std = np.array(ckpt["std"], dtype=np.float32)

    data = np.load(dataset_path)
    x_all = data["x"].astype(np.float32)
    x_val = x_all[int(0.8 * len(x_all)):]
    x_val_n = (x_val - mean) / std

    # Calibrate symmetric activation scales per Linear layer input
    linears = [m for m in model.net if isinstance(m, torch.nn.Linear)]
    act_scales: list[float] = []
    cur = torch.from_numpy(x_val_n)
    with torch.no_grad():
        for layer_idx, mod in enumerate(model.net):
            if isinstance(mod, torch.nn.Linear):
                max_v = float(cur.abs().max().item())
                act_scales.append(max(max_v / 127.0, 1e-6))
            cur = mod(cur)

    layer_params: list[tuple[np.ndarray, np.ndarray, float, float]] = []
    for idx, lin in enumerate(linears):
        w = lin.weight.detach().numpy()
        b = lin.bias.detach().numpy()
        q_w, q_b, w_scale, _ = quantize_linear_layer(w, b, act_scales[idx])
        layer_params.append((q_w, q_b, w_scale, act_scales[idx]))

    # Compare float32 vs quantized INT8 predictions
    with torch.no_grad():
        fp_preds = model(torch.from_numpy(x_val_n)).numpy().argmax(axis=1)
    q_preds = run_int8_inference(x_val, mean, std, layer_params).argmax(axis=1)
    parity = float((fp_preds == q_preds).mean())

    runtime_dir.mkdir(parents=True, exist_ok=True)
    total_bytes = sum(qw.nbytes + qb.nbytes for qw, qb, _, _ in layer_params)

    model_h = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "// Auto-generated INT8 TinyML ToF + Phone-Route Navigation MLP (8 -> 24 -> 16 -> 4)",
        f"// Quantized weight/bias footprint: {total_bytes} bytes | FP32-vs-INT8 parity: {parity:.4f}",
        "",
        f"static constexpr int TINYML_IN_DIM = {len(FEATURE_NAMES)};",
        "static constexpr int TINYML_H1_DIM = 24;",
        "static constexpr int TINYML_H2_DIM = 16;",
        f"static constexpr int TINYML_OUT_DIM = {len(CLASS_NAMES)};",
        "",
        "static const float TINYML_FEAT_MEAN[TINYML_IN_DIM] = { " + ", ".join(f"{v:.7f}f" for v in mean) + " };",
        "static const float TINYML_FEAT_STD[TINYML_IN_DIM]  = { " + ", ".join(f"{v:.7f}f" for v in std) + " };",
        f"static constexpr float TINYML_IN_SCALE = {act_scales[0]:.9f}f;",
        f"static constexpr float TINYML_L1_REQUANT = {(act_scales[0] * layer_params[0][2]) / act_scales[1]:.9f}f;",
        f"static constexpr float TINYML_L2_REQUANT = {(act_scales[1] * layer_params[1][2]) / act_scales[2]:.9f}f;",
        f"static constexpr float TINYML_OUT_SCALE = {act_scales[2] * layer_params[2][2]:.9f}f;",
        "",
        format_c_array("TINYML_W1", "int8_t", layer_params[0][0]),
        format_c_array("TINYML_B1", "int32_t", layer_params[0][1]),
        format_c_array("TINYML_W2", "int8_t", layer_params[1][0]),
        format_c_array("TINYML_B2", "int32_t", layer_params[1][1]),
        format_c_array("TINYML_W3", "int8_t", layer_params[2][0]),
        format_c_array("TINYML_B3", "int32_t", layer_params[2][1]),
        "",
    ]
    (runtime_dir / "tinyml_tof_nav_model.h").write_text("\n".join(model_h), encoding="utf-8")

    inf_h = """#pragma once
#include <math.h>
#include <stdint.h>
#include "tinyml_tof_nav_model.h"

enum TinyMLNavAction : uint8_t {
    TINYML_FOLLOW_ROUTE = 0,
    TINYML_CAUTION_SLOW = 1,
    TINYML_AVOID_TURN = 2,
    TINYML_EMERGENCY_STOP = 3
};

struct TinyMLTelemetryInput {
    float tof_front_mm;
    float tof_rear_mm;
    float d_front_mms;
    float d_rear_mms;
    float tof_front_min3_mm;
    float heading_err_deg;
    float route_speed_norm;
};

inline int8_t tinyml_clamp_i8(float v) {
    long r = lroundf(v);
    if (r > 127) return 127;
    if (r < -127) return -127;
    return static_cast<int8_t>(r);
}

inline TinyMLNavAction tinyml_infer_action(const TinyMLTelemetryInput& in, float* out_logits = nullptr) {
    // Deterministic safety guard before TinyML
    float eff_front = (in.tof_front_mm < in.tof_front_min3_mm) ? in.tof_front_mm : in.tof_front_min3_mm;
    if (eff_front < 85.0f) {
        return TINYML_EMERGENCY_STOP;
    }

    float f0 = fminf(fmaxf(in.tof_front_mm, 20.0f), 2000.0f) / 2000.0f;
    float f1 = fminf(fmaxf(in.tof_rear_mm, 20.0f), 2000.0f) / 2000.0f;
    float f2 = fminf(fmaxf(in.d_front_mms, -1200.0f), 1200.0f) / 1200.0f;
    float f3 = fminf(fmaxf(in.d_rear_mms, -1200.0f), 1200.0f) / 1200.0f;
    float f4 = fminf(fmaxf(in.tof_front_min3_mm, 20.0f), 2000.0f) / 2000.0f;
    float rad = in.heading_err_deg * 0.0174532925f;
    float f5 = sinf(rad);
    float f6 = cosf(rad);
    float f7 = fminf(fmaxf(in.route_speed_norm, 0.0f), 1.0f);
    float raw[TINYML_IN_DIM] = { f0, f1, f2, f3, f4, f5, f6, f7 };

    int8_t x_q[TINYML_IN_DIM];
    for (int i = 0; i < TINYML_IN_DIM; ++i) {
        float norm = (raw[i] - TINYML_FEAT_MEAN[i]) / TINYML_FEAT_STD[i];
        x_q[i] = tinyml_clamp_i8(norm / TINYML_IN_SCALE);
    }

    int8_t h1[TINYML_H1_DIM];
    for (int o = 0; o < TINYML_H1_DIM; ++o) {
        int32_t acc = TINYML_B1[o];
        for (int i = 0; i < TINYML_IN_DIM; ++i) {
            acc += static_cast<int32_t>(x_q[i]) * static_cast<int32_t>(TINYML_W1[o * TINYML_IN_DIM + i]);
        }
        if (acc < 0) acc = 0;
        h1[o] = tinyml_clamp_i8(static_cast<float>(acc) * TINYML_L1_REQUANT);
    }

    int8_t h2[TINYML_H2_DIM];
    for (int o = 0; o < TINYML_H2_DIM; ++o) {
        int32_t acc = TINYML_B2[o];
        for (int i = 0; i < TINYML_H1_DIM; ++i) {
            acc += static_cast<int32_t>(h1[i]) * static_cast<int32_t>(TINYML_W2[o * TINYML_H1_DIM + i]);
        }
        if (acc < 0) acc = 0;
        h2[o] = tinyml_clamp_i8(static_cast<float>(acc) * TINYML_L2_REQUANT);
    }

    int best_idx = 0;
    float best_val = -1e9f;
    for (int o = 0; o < TINYML_OUT_DIM; ++o) {
        int32_t acc = TINYML_B3[o];
        for (int i = 0; i < TINYML_H2_DIM; ++i) {
            acc += static_cast<int32_t>(h2[i]) * static_cast<int32_t>(TINYML_W3[o * TINYML_H2_DIM + i]);
        }
        float val = static_cast<float>(acc) * TINYML_OUT_SCALE;
        if (out_logits) out_logits[o] = val;
        if (val > best_val) {
            best_val = val;
            best_idx = o;
        }
    }
    return static_cast<TinyMLNavAction>(best_idx);
}
"""
    (runtime_dir / "tof_tinyml_inference.h").write_text(inf_h, encoding="utf-8")

    ino_sketch = """// ESP32-S3-DevKitC-1 TinyML ToF + Phone-Route Bridge Node
// Wiring via J_BUS: 5V<-Pin2, GND<-Pin6, TX1(GPIO17)->Pin8(R8->U1:RX2), RX1(GPIO18)<-Pin10(R9<-U1:TX2)

#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "tof_tinyml_inference.h"

constexpr int PIN_U1_TX = 17;  // J_BUS Pin 8
constexpr int PIN_U1_RX = 18;  // J_BUS Pin 10
constexpr uint32_t UART_BAUD = 115200;

HardwareSerial U1Link(1);
WebServer server(80);

struct Waypoint {
    float target_heading_deg;
    uint32_t duration_ms;
    float speed_norm;
};

constexpr int MAX_WAYPOINTS = 16;
Waypoint routeQueue[MAX_WAYPOINTS];
int routeCount = 0;
int routeIdx = 0;
uint32_t wpStartMs = 0;

float g_frontMm = 2000.0f;
float g_rearMm = 2000.0f;
float g_headingDeg = 0.0f;
float g_prevFrontMm = 2000.0f;
float g_prevRearMm = 2000.0f;
float g_frontHist[3] = { 2000.0f, 2000.0f, 2000.0f };
uint32_t g_lastTelemMs = 0;

void handleSetRoute() {
    // Expect query/body args: heading_deg, duration_ms, speed (simple phone HTTP/App endpoint)
    if (server.hasArg("heading_deg")) {
        routeQueue[0] = {
            server.arg("heading_deg").toFloat(),
            static_cast<uint32_t>(server.hasArg("duration_ms") ? server.arg("duration_ms").toInt() : 3000),
            server.hasArg("speed") ? server.arg("speed").toFloat() : 0.65f
        };
        routeCount = 1;
        routeIdx = 0;
        wpStartMs = millis();
        server.send(200, "application/json", "{\\"ok\\":true,\\"waypoints\\":1}");
        return;
    }
    server.send(400, "application/json", "{\\"error\\":\\"missing heading_deg\\"}");
}

void parseU1Telemetry(const String& line) {
    // Expected from U1: TEL,<front_mm>,<rear_mm>,<heading_deg>
    if (!line.startsWith("TEL,")) return;
    int c1 = line.indexOf(',', 4);
    int c2 = line.indexOf(',', c1 + 1);
    if (c1 < 0 || c2 < 0) return;

    float f = line.substring(4, c1).toFloat();
    float r = line.substring(c1 + 1, c2).toFloat();
    float h = line.substring(c2 + 1).toFloat();

    g_prevFrontMm = g_frontMm;
    g_prevRearMm = g_rearMm;
    g_frontMm = f;
    g_rearMm = r;
    g_headingDeg = h;
    g_frontHist[0] = g_frontHist[1];
    g_frontHist[1] = g_frontHist[2];
    g_frontHist[2] = f;
    g_lastTelemMs = millis();
}

void setup() {
    Serial.begin(115200);
    U1Link.begin(UART_BAUD, SERIAL_8N1, PIN_U1_RX, PIN_U1_TX);
    WiFi.softAP("AJV_ROBOT_TINYML", "ajv12345");
    server.on("/route", HTTP_POST, handleSetRoute);
    server.on("/stop", HTTP_POST, []() {
        routeCount = 0;
        server.send(200, "application/json", "{\\"stopped\\":true}");
    });
    server.begin();
}

void loop() {
    server.handleClient();
    while (U1Link.available()) {
        String line = U1Link.readStringUntil('\\n');
        line.trim();
        parseU1Telemetry(line);
    }

    static uint32_t lastStepMs = 0;
    uint32_t now = millis();
    if (now - lastStepMs < 50) return;
    float dt = (now - lastStepMs) / 1000.0f;
    lastStepMs = now;

    if (routeCount == 0 || routeIdx >= routeCount) {
        U1Link.printf("$TINYML,0,0,%d\\n", TINYML_EMERGENCY_STOP);
        return;
    }

    const Waypoint& wp = routeQueue[routeIdx];
    if (now - wpStartMs >= wp.duration_ms) {
        routeIdx++;
        wpStartMs = now;
        if (routeIdx >= routeCount) {
            U1Link.printf("$TINYML,0,0,%d\\n", TINYML_EMERGENCY_STOP);
            return;
        }
    }

    float min3 = fminf(g_frontHist[0], fminf(g_frontHist[1], g_frontHist[2]));
    float err = wp.target_heading_deg - g_headingDeg;
    while (err > 180.0f) err -= 360.0f;
    while (err < -180.0f) err += 360.0f;

    TinyMLTelemetryInput in{
        g_frontMm,
        g_rearMm,
        (g_frontMm - g_prevFrontMm) / fmaxf(dt, 0.01f),
        (g_rearMm - g_prevRearMm) / fmaxf(dt, 0.01f),
        min3,
        err,
        wp.speed_norm
    };

    TinyMLNavAction act = tinyml_infer_action(in);
    int lin = 0;
    int steer = 0;
    if (act == TINYML_FOLLOW_ROUTE) {
        lin = static_cast<int>(wp.speed_norm * 165.0f);
        steer = static_cast<int>(constrain(err * 2.2f, -110.0f, 110.0f));
    } else if (act == TINYML_CAUTION_SLOW) {
        lin = static_cast<int>(wp.speed_norm * 90.0f);
        steer = static_cast<int>(constrain(err * 2.5f, -110.0f, 110.0f));
    } else if (act == TINYML_AVOID_TURN) {
        lin = (g_rearMm > 140.0f) ? -60 : 0;
        steer = 135;
    }
    U1Link.printf("$TINYML,%d,%d,%d\\n", lin, steer, static_cast<int>(act));
}
"""
    (runtime_dir / "tinyml_route_node.ino").write_text(ino_sketch, encoding="utf-8")
    print(f"[OK] Exported INT8 TinyML C++ headers ({total_bytes} bytes) | FP32/INT8 parity={parity:.4f}")
    return {"model_bytes": float(total_bytes), "quant_parity": round(parity, 4)}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ckpt", type=Path, default=base / "artifacts" / "tinyml_tof_nav.pt")
    parser.add_argument("--dataset", type=Path, default=base / "data" / "tof_route_dataset.npz")
    parser.add_argument("--out-dir", type=Path, default=base / "esp32s3_runtime")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    export_esp32s3(ckpt_path=args.ckpt, dataset_path=args.dataset, runtime_dir=args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
