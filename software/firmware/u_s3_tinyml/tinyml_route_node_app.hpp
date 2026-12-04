#pragma once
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
