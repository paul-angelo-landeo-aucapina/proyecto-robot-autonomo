// ESP32-S3-DevKitC-1 TinyML ToF + Phone-Route Bridge Node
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
        server.send(200, "application/json", "{\"ok\":true,\"waypoints\":1}");
        return;
    }
    server.send(400, "application/json", "{\"error\":\"missing heading_deg\"}");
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
        server.send(200, "application/json", "{\"stopped\":true}");
    });
    server.begin();
}

void loop() {
    server.handleClient();
    while (U1Link.available()) {
        String line = U1Link.readStringUntil('\n');
        line.trim();
        parseU1Telemetry(line);
    }

    static uint32_t lastStepMs = 0;
    uint32_t now = millis();
    if (now - lastStepMs < 50) return;
    float dt = (now - lastStepMs) / 1000.0f;
    lastStepMs = now;

    if (routeCount == 0 || routeIdx >= routeCount) {
        U1Link.printf("$TINYML,0,0,%d\n", TINYML_EMERGENCY_STOP);
        return;
    }

    const Waypoint& wp = routeQueue[routeIdx];
    if (now - wpStartMs >= wp.duration_ms) {
        routeIdx++;
        wpStartMs = now;
        if (routeIdx >= routeCount) {
            U1Link.printf("$TINYML,0,0,%d\n", TINYML_EMERGENCY_STOP);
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
    U1Link.printf("$TINYML,%d,%d,%d\n", lin, steer, static_cast<int>(act));
}
