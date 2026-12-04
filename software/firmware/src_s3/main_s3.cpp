// PlatformIO entry point for U_S3 (ESP32-S3-DevKitC-1 TinyML + Phone Route Node).
// Implementation lives in software/ai_training/tinyml_esp32s3/esp32s3_runtime/tinyml_route_node_app.hpp.

#include "tinyml_route_node_app.hpp"

void setup() {
    tinyml_node_setup();
}

void loop() {
    tinyml_node_loop();
}
