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

    inf_h = r"""#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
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

struct TinyMLU1Telemetry {
    float front_mm;
    float rear_mm;
    float heading_deg;
    float vbat_volts;
    int u1_state;
};

inline const char* tinyml_action_name(TinyMLNavAction act) {
    switch (act) {
        case TINYML_FOLLOW_ROUTE:   return "FOLLOW_ROUTE";
        case TINYML_CAUTION_SLOW:   return "CAUTION_SLOW";
        case TINYML_AVOID_TURN:     return "AVOID_TURN";
        case TINYML_EMERGENCY_STOP: return "EMERGENCY_STOP";
        default:                    return "UNKNOWN";
    }
}

// Parse unified U1 telemetry lines:
//   TEL:<front_mm>,<rear_mm>,<hdg_deg>[,<vbat_v>,<state>]
// Also accepts legacy "TEL,<front_mm>,..." lines.
inline bool tinyml_parse_u1_telemetry(const char* line, TinyMLU1Telemetry& out) {
    if (!line) return false;
    if (strncmp(line, "TEL:", 4) != 0 && strncmp(line, "TEL,", 4) != 0) {
        return false;
    }
    const char* p = line + 4;
    float f = 2000.0f;
    float r = 2000.0f;
    float h = 0.0f;
    float vbat = 0.0f;
    int st = 0;
    int n = sscanf(p, "%f,%f,%f,%f,%d", &f, &r, &h, &vbat, &st);
    if (n < 3) return false;
    out.front_mm = f;
    out.rear_mm = r;
    out.heading_deg = h;
    out.vbat_volts = (n >= 4) ? vbat : 0.0f;
    out.u1_state = (n >= 5) ? st : 0;
    return true;
}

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

    app_hpp = r"""#pragma once
// ESP32-S3-DevKitC-1 TinyML ToF + Phone-Route Bridge Node (Single source of truth)
// Wiring via J_BUS: 5V<-Pin2, GND<-Pin6, TX1(GPIO17)->Pin8(R8->U1:RX2), RX1(GPIO18)<-Pin10(R9<-U1:TX2)

#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "tof_tinyml_inference.h"

constexpr int PIN_U1_TX = 17;  // ESP32-S3 GPIO17 (TX1) -> J_BUS Pin 8 -> R8 -> U1 GPIO16 (RX2)
constexpr int PIN_U1_RX = 18;  // ESP32-S3 GPIO18 (RX1) <- J_BUS Pin 10 <- R9 <- U1 GPIO17 (TX2)
constexpr uint32_t UART_BAUD = 115200;
constexpr uint32_t STEP_INTERVAL_MS = 50;   // 20 Hz TinyML inference & U1 command rate
constexpr uint32_t TELEM_STALE_MS   = 800;  // Safe stop if U1 telemetry drops > 800 ms
constexpr int MAX_WAYPOINTS = 16;

HardwareSerial U1Link(1);
WebServer server(80);

struct Waypoint {
    float target_heading_deg;
    uint32_t duration_ms;
    float speed_norm;
};

Waypoint routeQueue[MAX_WAYPOINTS];
int routeCount = 0;
int routeIdx = 0;
bool routeActive = false;
uint32_t wpStartMs = 0;
uint32_t lastStartPingMs = 0;

float g_frontMm = 2000.0f;
float g_rearMm = 2000.0f;
float g_headingDeg = 0.0f;
float g_vbatVolts = 0.0f;
int   g_u1State = 0;
float g_prevFrontMm = 2000.0f;
float g_prevRearMm = 2000.0f;
float g_frontHist[3] = { 2000.0f, 2000.0f, 2000.0f };
bool  g_hasTelem = false;
uint32_t g_lastTelemMs = 0;
TinyMLNavAction g_lastAction = TINYML_EMERGENCY_STOP;
char g_u1RxBuf[96];
uint8_t g_u1RxIdx = 0;

static const char PHONE_UI_HTML[] PROGMEM = R"HTML(<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AJV TinyML Robot</title><style>body{font-family:system-ui,sans-serif;max-width:520px;margin:16px auto;padding:0 12px;background:#0f172a;color:#e2e8f0}button,input{padding:10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#f8fafc;width:100%;box-sizing:border-box;margin:4px 0}button{cursor:pointer;font-weight:700}.go{background:#0284c7;border-color:#0369a1}.stop{background:#dc2626;border-color:#b91c1c}.card{background:#1e293b;padding:12px;border-radius:10px;margin:10px 0}</style></head><body><h2>AJV Robot (ESP32-S3 TinyML)</h2><div class="card"><div id="st">Waiting telemetry...</div></div><div class="card"><label>Waypoints (heading_deg:duration_ms:speed;...)</label><input id="wps" value="0:3000:0.65;90:2500:0.60;0:2500:0.65"><button class="go" onclick="sendRoute()">Start Route</button><button class="stop" onclick="stopBot()">EMERGENCY STOP</button></div><script>async function sendRoute(){const w=encodeURIComponent(document.getElementById('wps').value);await fetch('/route?waypoints='+w,{method:'POST'});}async function stopBot(){await fetch('/stop',{method:'POST'});}setInterval(async()=>{try{const r=await fetch('/status');const j=await r.json();document.getElementById('st').innerText=`Front:${j.front_mm}mm Rear:${j.rear_mm}mm Hdg:${j.heading_deg.toFixed(1)}deg Bat:${j.vbat_v.toFixed(2)}V\nActive:${j.route_active} WP:${j.waypoint}/${j.total_waypoints} TinyML:${j.tinyml_action}`;}catch(e){}},400);</script></body></html>)HTML";

inline int parseWaypointsArg(const String& raw) {
    int count = 0;
    int pos = 0;
    while (pos < (int)raw.length() && count < MAX_WAYPOINTS) {
        int semi = raw.indexOf(';', pos);
        if (semi < 0) semi = raw.length();
        String item = raw.substring(pos, semi);
        item.trim();
        if (item.length() > 0) {
            int c1 = item.indexOf(':');
            int c2 = (c1 >= 0) ? item.indexOf(':', c1 + 1) : -1;
            if (c1 > 0) {
                float hdg = item.substring(0, c1).toFloat();
                uint32_t dur = (c2 > c1)
                    ? (uint32_t)max(200L, item.substring(c1 + 1, c2).toInt())
                    : (uint32_t)max(200L, item.substring(c1 + 1).toInt());
                float spd = (c2 > c1) ? item.substring(c2 + 1).toFloat() : 0.65f;
                spd = constrain(spd, 0.15f, 1.0f);
                routeQueue[count++] = { hdg, dur, spd };
            }
        }
        pos = semi + 1;
    }
    return count;
}

inline void handleRoot() {
    server.send_P(200, "text/html", PHONE_UI_HTML);
}

inline void handleSetRoute() {
    int newCount = 0;
    if (server.hasArg("waypoints")) {
        newCount = parseWaypointsArg(server.arg("waypoints"));
    } else if (server.hasArg("heading_deg")) {
        float spd = server.hasArg("speed") ? constrain(server.arg("speed").toFloat(), 0.15f, 1.0f) : 0.65f;
        uint32_t dur = static_cast<uint32_t>(server.hasArg("duration_ms") ? max(200L, server.arg("duration_ms").toInt()) : 3000L);
        routeQueue[0] = { server.arg("heading_deg").toFloat(), dur, spd };
        newCount = 1;
    }

    if (newCount <= 0) {
        server.send(400, "application/json", "{\"error\":\"provide waypoints or heading_deg\"}");
        return;
    }

    routeCount = newCount;
    routeIdx = 0;
    routeActive = true;
    wpStartMs = millis();

    if (!server.hasArg("no_reset")) {
        U1Link.print("CMD:RESET_HDG\n");
    }
    U1Link.print("CMD:START\n");
    lastStartPingMs = millis();

    char resp[64];
    snprintf(resp, sizeof(resp), "{\"ok\":true,\"waypoints\":%d}", routeCount);
    server.send(200, "application/json", resp);
}

inline void handleStopRoute() {
    routeActive = false;
    routeCount = 0;
    routeIdx = 0;
    g_lastAction = TINYML_EMERGENCY_STOP;
    U1Link.print("CMD:STOP\n");
    server.send(200, "application/json", "{\"stopped\":true}");
}

inline void handleStatus() {
    uint32_t now = millis();
    uint32_t ageMs = g_hasTelem ? (now - g_lastTelemMs) : 99999UL;
    char json[256];
    snprintf(
        json,
        sizeof(json),
        "{\"route_active\":%s,\"waypoint\":%d,\"total_waypoints\":%d,\"front_mm\":%.0f,\"rear_mm\":%.0f,"
        "\"heading_deg\":%.1f,\"vbat_v\":%.2f,\"u1_state\":%d,\"tinyml_action\":\"%s\",\"telem_age_ms\":%lu}",
        routeActive ? "true" : "false",
        routeIdx,
        routeCount,
        g_frontMm,
        g_rearMm,
        g_headingDeg,
        g_vbatVolts,
        g_u1State,
        tinyml_action_name(g_lastAction),
        (unsigned long)ageMs
    );
    server.send(200, "application/json", json);
}

inline void parseU1TelemetryLine(const char* line) {
    TinyMLU1Telemetry parsed{};
    if (!tinyml_parse_u1_telemetry(line, parsed)) {
        return;
    }
    g_prevFrontMm = g_frontMm;
    g_prevRearMm = g_rearMm;
    g_frontMm = parsed.front_mm;
    g_rearMm = parsed.rear_mm;
    g_headingDeg = parsed.heading_deg;
    g_vbatVolts = parsed.vbat_volts;
    g_u1State = parsed.u1_state;
    g_frontHist[0] = g_frontHist[1];
    g_frontHist[1] = g_frontHist[2];
    g_frontHist[2] = parsed.front_mm;
    g_hasTelem = true;
    g_lastTelemMs = millis();
}

inline void pollU1Link() {
    while (U1Link.available()) {
        char c = static_cast<char>(U1Link.read());
        if (c == '\n' || c == '\r') {
            if (g_u1RxIdx > 0) {
                g_u1RxBuf[g_u1RxIdx] = '\0';
                parseU1TelemetryLine(g_u1RxBuf);
                g_u1RxIdx = 0;
            }
        } else if (g_u1RxIdx < sizeof(g_u1RxBuf) - 1) {
            g_u1RxBuf[g_u1RxIdx++] = c;
        }
    }
}

inline void tinyml_node_setup() {
    Serial.begin(115200);
    U1Link.begin(UART_BAUD, SERIAL_8N1, PIN_U1_RX, PIN_U1_TX);
    WiFi.softAP("AJV_ROBOT_TINYML", "ajv12345");
    server.on("/", HTTP_GET, handleRoot);
    server.on("/route", HTTP_POST, handleSetRoute);
    server.on("/stop", HTTP_POST, handleStopRoute);
    server.on("/stop", HTTP_GET, handleStopRoute);
    server.on("/status", HTTP_GET, handleStatus);
    server.begin();
    Serial.println("[ESP32-S3] TinyML Route Node ready | SoftAP: AJV_ROBOT_TINYML (192.168.4.1)");
}

inline void tinyml_node_loop() {
    server.handleClient();
    pollU1Link();

    static uint32_t lastStepMs = 0;
    uint32_t now = millis();
    if (now - lastStepMs < STEP_INTERVAL_MS) return;
    float dt = (now - lastStepMs) / 1000.0f;
    lastStepMs = now;

    if (!routeActive || routeCount == 0 || routeIdx >= routeCount) {
        return;
    }

    // Ensure U1 stays armed while route is active
    if (g_hasTelem && g_u1State == 0 && (now - lastStartPingMs > 250)) {
        U1Link.print("CMD:START\n");
        lastStartPingMs = now;
    }

    // Fail-safe hold if telemetry from U1 stops arriving
    if (!g_hasTelem || (now - g_lastTelemMs > TELEM_STALE_MS)) {
        g_lastAction = TINYML_EMERGENCY_STOP;
        U1Link.printf("$TINYML,0,0,%d\n", TINYML_EMERGENCY_STOP);
        return;
    }

    const Waypoint* wp = &routeQueue[routeIdx];
    if (now - wpStartMs >= wp->duration_ms) {
        routeIdx++;
        wpStartMs = now;
        if (routeIdx >= routeCount) {
            routeActive = false;
            g_lastAction = TINYML_EMERGENCY_STOP;
            U1Link.print("CMD:STOP\n");
            return;
        }
        wp = &routeQueue[routeIdx];
    }

    float min3 = fminf(g_frontHist[0], fminf(g_frontHist[1], g_frontHist[2]));
    float err = wp->target_heading_deg - g_headingDeg;
    while (err > 180.0f) err -= 360.0f;
    while (err < -180.0f) err += 360.0f;

    TinyMLTelemetryInput in{
        g_frontMm,
        g_rearMm,
        (g_frontMm - g_prevFrontMm) / fmaxf(dt, 0.01f),
        (g_rearMm - g_prevRearMm) / fmaxf(dt, 0.01f),
        min3,
        err,
        wp->speed_norm
    };

    TinyMLNavAction act = tinyml_infer_action(in);
    g_lastAction = act;
    int lin = 0;
    int steer = 0;
    if (act == TINYML_FOLLOW_ROUTE) {
        lin = static_cast<int>(wp->speed_norm * 165.0f);
        steer = static_cast<int>(constrain(err * 2.2f, -110.0f, 110.0f));
    } else if (act == TINYML_CAUTION_SLOW) {
        lin = static_cast<int>(wp->speed_norm * 90.0f);
        steer = static_cast<int>(constrain(err * 2.5f, -110.0f, 110.0f));
    } else if (act == TINYML_AVOID_TURN) {
        lin = (g_rearMm > 140.0f) ? -60 : 0;
        steer = 135;
    }
    U1Link.printf("$TINYML,%d,%d,%d\n", lin, steer, static_cast<int>(act));
}
"""
    (runtime_dir / "tinyml_route_node_app.hpp").write_text(app_hpp, encoding="utf-8")

    ino_sketch = r"""// ESP32-S3-DevKitC-1 TinyML ToF + Phone-Route Bridge Node
// Wiring via J_BUS: 5V<-Pin2, GND<-Pin6, TX1(GPIO17)->Pin8(R8->U1:RX2), RX1(GPIO18)<-Pin10(R9<-U1:TX2)

#include "tinyml_route_node_app.hpp"

void setup() {
    tinyml_node_setup();
}

void loop() {
    tinyml_node_loop();
}
"""
    (runtime_dir / f"{runtime_dir.name}.ino").write_text(ino_sketch, encoding="utf-8")
    print(f"[OK] Exported INT8 TinyML C++ headers ({total_bytes} bytes) | FP32/INT8 parity={parity:.4f}")
    return {"model_bytes": float(total_bytes), "quant_parity": round(parity, 4)}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ckpt", type=Path, default=base / "artifacts" / "tinyml_tof_nav.pt")
    parser.add_argument("--dataset", type=Path, default=base / "data" / "tof_route_dataset.npz")
    parser.add_argument("--out-dir", type=Path, default=base.parents[1] / "firmware" / "u_s3_tinyml")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    export_esp32s3(ckpt_path=args.ckpt, dataset_path=args.dataset, runtime_dir=args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
