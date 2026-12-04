// PlatformIO entry point for U_S3 (ESP32-S3-DevKitC-1 TinyML + Phone Route Node).
// Canonical Arduino IDE sketch & headers live in software/firmware/u_s3_tinyml/.

#include "tinyml_route_node_app.hpp"

void setup() {
    tinyml_node_setup();
}

void loop() {
    tinyml_node_loop();
}
