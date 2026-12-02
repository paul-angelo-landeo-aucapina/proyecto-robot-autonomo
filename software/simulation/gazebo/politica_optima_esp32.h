// ==========================================================
// TABLA DE DECISION ENTRENADA PARA ESP32 (AUTOGENERADA)
// Proyecto Robotica: Evasion Reactiva + Heading Hold
// ==========================================================

#ifndef POLITICA_OPTIMA_ESP32_H
#define POLITICA_OPTIMA_ESP32_H

// Accion Optima = policy_lut[dist_izq_bin][dist_der_bin][heading_bin]
// 0: AVANZAR_RECTO (Heading Hold PI)
// 1: GIRO_PIVOTE_IZQ (+90 deg)
// 2: GIRO_PIVOTE_DER (-90 deg)
// 3: FRENADO_ACTIVO (Active Braking)
// 4: RETROCESO_SEGURIDAD (250 ms)

const uint8_t POLICY_LUT[3][3][3] = {
    { // Distancia Izquierda: <80mm
        {0, 0, 0}, // Der: 0
        {0, 0, 0}, // Der: 1
        {0, 0, 0}, // Der: 2
    },
    { // Distancia Izquierda: <180mm
        {0, 0, 0}, // Der: 0
        {0, 0, 0}, // Der: 1
        {0, 4, 0}, // Der: 2
    },
    { // Distancia Izquierda: >180mm
        {0, 0, 0}, // Der: 0
        {0, 4, 0}, // Der: 1
        {2, 0, 0}, // Der: 2
    },
};

#endif // POLITICA_OPTIMA_ESP32_H
