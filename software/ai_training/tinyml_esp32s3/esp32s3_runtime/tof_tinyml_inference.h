#pragma once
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
