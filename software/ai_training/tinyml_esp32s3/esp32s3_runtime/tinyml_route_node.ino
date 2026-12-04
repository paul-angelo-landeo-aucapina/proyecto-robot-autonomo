// ESP32-S3-DevKitC-1 TinyML ToF + Phone-Route Bridge Node
// Wiring via J_BUS: 5V<-Pin2, GND<-Pin6, TX1(GPIO17)->Pin8(R8->U1:RX2), RX1(GPIO18)<-Pin10(R9<-U1:TX2)

#include "tinyml_route_node_app.hpp"

void setup() {
    tinyml_node_setup();
}

void loop() {
    tinyml_node_loop();
}
