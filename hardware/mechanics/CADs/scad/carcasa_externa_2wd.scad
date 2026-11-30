// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - CARCASA EXTERNA (MDF 14.9 cm + PCB AJV 9x15 cm)
// Integración: 2x VL53L0X (±20° yaw, +3° pitch), 2x SSD1306 OLED I2C, Mic INMP441,
//              acceso trasero USB-C/antena ESP32-S3-DevKitC y anclajes para plato M3.
// Origen unificado: X=0 borde trasero, +X adelante (150 mm), Y=0 línea central.
// ==============================================================================

$fn = 40;

// Parámetros principales (mm)
L_carc = 152.0;         // Cubre chasis 149 mm y PCB AJV 150 mm
W_cuerpo = 104.0;       // Envuelve cintura de 100 mm (PCB 90 mm interior)
H_cuerpo = 74.0;        // Z=19..93 mm (aloja separadores 28mm + PCB + ESP32-S3)
t_pared = 2.4;

// Eje motriz y pasaruedas (rueda d=66 mm, w=26 mm, centro en Z=33 -> local Z=14)
x_eje_motriz = 65.0;
r_arco_rueda = 37.5;
w_arco_rueda = 22.0;

// Plato superior (centroide en X = 85 mm)
x_centro_plato = 85.0;

// Sensores ToF VL53L0X (PCB 25.0 x 13.0 mm, M2.5 a 20.0 mm)
z_tof = 30.0;           // Z mundo = 19 + 30 = 49 mm
pitch_tof = 3.0;

// Displays OLED SSD1306 0.96" I2C (PCB ~27.0 x 27.0 mm, ventana activa 22.5 x 11.5 mm)
z_oled = 53.0;          // Z mundo = 19 + 53 = 72 mm
tilt_oled = 28.0;       // Inclinación frontal-superior hacia el usuario
cantidad_oled = 1;      // 2 para AJV v2.0 (ESP32-S3), 1 centrado para AJV-PiZero v3.1
config_tof = "frontal_trasero"; // ["dual_frontal", "frontal_trasero"]
habilitar_torreta_camara = true; // Anclajes M3 frontales y ranura para cinta flex CSI-2

module cuna_tof_positivo() {
    rotate([0, -pitch_tof, 0])
        cube([12.0, 30.0, 18.0], center=true);
}

module cuna_tof_negativo() {
    rotate([0, -pitch_tof, 0]) {
        // Asiento PCB VL53L0X
        translate([1.5, 0, 0])
            cube([2.8, 25.6, 13.6], center=true);
        // Tronera abocinada anti-crosstalk
        translate([5.5, 0, 0])
            hull() {
                translate([-2.5, 0, 0]) cube([1.0, 10.0, 6.0], center=true);
                translate([3.5, 0, 0]) cube([1.0, 18.0, 12.0], center=true);
            }
        // Taladros guía M2.5 (separación 20 mm)
        for (sy = [-1, 1]) {
            translate([0, sy * 10.0, 0])
                rotate([0, 90, 0])
                cylinder(d=2.3, h=16.0, center=true);
        }
        // Canal posterior cables
        translate([-5.5, 0, 0])
            cube([10.0, 16.0, 12.0], center=true);
    }
}

module alojamiento_oled_negativo() {
    rotate([0, tilt_oled, 0]) {
        // Ventana activa de visualización (23 x 12 mm)
        cube([12.0, 23.0, 12.0], center=true);
        // Alojamiento interior para módulo PCB SSD1306 (27.6 x 27.6 mm)
        translate([-3.5, 0, 0])
            cube([5.0, 27.6, 27.6], center=true);
        // 4 taladros M2 para fijación del módulo (23.5 x 23.5 mm aprox)
        for (sy = [-1, 1]) {
            for (sz = [-1, 1]) {
                translate([-2.0, sy * 11.5, sz * 11.5])
                    rotate([0, 90, 0])
                    cylinder(d=2.1, h=8.0, center=true);
            }
        }
    }
}

module carcasa_externa_2wd(
    n_oled = cantidad_oled,
    tof_cfg = config_tof,
    con_soporte_cam = habilitar_torreta_camara
) {
    color([0.22, 0.52, 0.84])
    difference() {
        union() {
            // 1. Sólido exterior aerodinámico
            hull() {
                // Base inferior (envuelve cintura 100 mm y proa 149 mm)
                translate([8,  -(W_cuerpo/2 - 8), 0]) cylinder(r=8, h=5);
                translate([8,   (W_cuerpo/2 - 8), 0]) cylinder(r=8, h=5);
                translate([126, -(W_cuerpo/2 - 12), 0]) cylinder(r=12, h=5);
                translate([126,  (W_cuerpo/2 - 12), 0]) cylinder(r=12, h=5);
                translate([L_carc - 14, 0, 0]) resize([28, 72, 5]) cylinder(d=28, h=5);

                // Techo superior (panel inclinado frontal para OLEDs)
                translate([12, -(W_cuerpo/2 - 10), H_cuerpo - 4]) cylinder(r=8, h=4);
                translate([12,  (W_cuerpo/2 - 10), H_cuerpo - 4]) cylinder(r=8, h=4);
                translate([112, -(W_cuerpo/2 - 14), H_cuerpo - 4]) cylinder(r=8, h=4);
                translate([112,  (W_cuerpo/2 - 14), H_cuerpo - 4]) cylinder(r=8, h=4);
            }

            // Cunas ToF según topología seleccionada
            if (tof_cfg == "dual_frontal") {
                translate([L_carc - 13.0, -24.0, z_tof])
                    rotate([0, 0, -20])
                    cuna_tof_positivo();
                translate([L_carc - 13.0,  24.0, z_tof])
                    rotate([0, 0,  20])
                    cuna_tof_positivo();
            } else {
                // Frontal centrado (0° yaw) y Trasero centrado (180° yaw sobre ventana USB)
                translate([L_carc - 14.0, 0.0, 28.0])
                    cuna_tof_positivo();
                translate([8.0, 0.0, 58.0])
                    rotate([0, 0, 180])
                    cuna_tof_positivo();
            }
        }

        // 2. Vaciado interior (aloja PCB AJV 90 x 150 mm, ESP32-S3 y cables)
        translate([0, 0, -1])
        hull() {
            translate([8 + t_pared,  -(W_cuerpo/2 - 8 - t_pared), 0]) cylinder(r=8 - t_pared, h=H_cuerpo - t_pared);
            translate([8 + t_pared,   (W_cuerpo/2 - 8 - t_pared), 0]) cylinder(r=8 - t_pared, h=H_cuerpo - t_pared);
            translate([126 - t_pared, -(W_cuerpo/2 - 12 - t_pared), 0]) cylinder(r=12 - t_pared, h=H_cuerpo - t_pared);
            translate([126 - t_pared,  (W_cuerpo/2 - 12 - t_pared), 0]) cylinder(r=12 - t_pared, h=H_cuerpo - t_pared);
            translate([L_carc - 14 - t_pared, 0, 0]) resize([28 - 2*t_pared, 72 - 2*t_pared, H_cuerpo - t_pared]) cylinder(d=20, h=H_cuerpo - t_pared);

            translate([12 + t_pared, -(W_cuerpo/2 - 10 - t_pared), H_cuerpo - 4 - t_pared]) cylinder(r=8 - t_pared, h=4);
            translate([12 + t_pared,  (W_cuerpo/2 - 10 - t_pared), H_cuerpo - 4 - t_pared]) cylinder(r=8 - t_pared, h=4);
            translate([112 - t_pared, -(W_cuerpo/2 - 14 - t_pared), H_cuerpo - 4 - t_pared]) cylinder(r=8 - t_pared, h=4);
            translate([112 - t_pared,  (W_cuerpo/2 - 14 - t_pared), H_cuerpo - 4 - t_pared]) cylinder(r=8 - t_pared, h=4);
        }

        // 3. Pasaruedas laterales (despejan rueda Ø 66 mm centrada en X=65, local Z=14)
        translate([x_eje_motriz, -(W_cuerpo/2 + 2), 14.0])
            rotate([-90, 0, 0])
            cylinder(r=r_arco_rueda, h=w_arco_rueda);
        translate([x_eje_motriz,  (W_cuerpo/2 - w_arco_rueda + 2), 14.0])
            rotate([-90, 0, 0])
            cylinder(r=r_arco_rueda, h=w_arco_rueda);

        // 4. Vaciados de los 2x ToF VL53L0X
        if (tof_cfg == "dual_frontal") {
            translate([L_carc - 13.0, -24.0, z_tof])
                rotate([0, 0, -20])
                cuna_tof_negativo();
            translate([L_carc - 13.0,  24.0, z_tof])
                rotate([0, 0,  20])
                cuna_tof_negativo();
        } else {
            // ToF Frontal (0°) en nariz + ToF Trasero (180°) sobre ventana USB/antena
            translate([L_carc - 14.0, 0.0, 28.0])
                cuna_tof_negativo();
            translate([8.0, 0.0, 58.0])
                rotate([0, 0, 180])
                cuna_tof_negativo();
        }

        // 5. Ventanas frontales-superiores para Pantallas OLED SSD1306 I2C (2 laterales o 1 centrada)
        if (n_oled >= 2) {
            translate([125.0, -20.0, z_oled])
                alojamiento_oled_negativo();
            translate([125.0,  20.0, z_oled])
                alojamiento_oled_negativo();
        } else {
            translate([125.0,  0.0, z_oled])
                alojamiento_oled_negativo();
        }

        // 5b. Anclajes M3 frontales en techo para soporte fijo de cámara (X=108, Y=±22) y ranura flex CSI-2
        if (con_soporte_cam) {
            for (sy = [-1, 1]) {
                translate([108.0, sy * 22.0, H_cuerpo - 10.0])
                    cylinder(d=3.3, h=15.0);
            }
            translate([96.0, 0, H_cuerpo - 2.0])
                cube([4.0, 18.0, 10.0], center=true);
        }

        // 6. Puerto acústico para micrófono I2S INMP441 (superior derecho)
        translate([106.0, -28.0, H_cuerpo - 5.0])
            cylinder(d=4.0, h=12.0);
        for (a = [0:60:300]) {
            translate([106.0 + 4.0*cos(a), -28.0 + 4.0*sin(a), H_cuerpo - 5.0])
                cylinder(d=2.0, h=12.0);
        }

        // 7. Ventana trasera libre de obstáculos (antena ESP32-S3 y acceso USB/interruptor)
        translate([2.0, 0, 34.0])
            cube([12.0, 36.0, 26.0], center=true);

        // 8. Rejillas de ventilación superiores
        for (i = [-2:2]) {
            translate([32.0 + i * 7.0, 0, H_cuerpo - 2.0])
                cube([3.0, 36.0, 10.0], center=true);
        }

        // 9. Taladros superiores para anclaje del plato porta-objetos (4x M3)
        for (sx = [-1, 1]) {
            for (sy = [-1, 1]) {
                translate([x_centro_plato + sx * 35.0, sy * 28.0, H_cuerpo - 10.0])
                    cylinder(d=3.4, h=15.0);
            }
        }
    }

    // Orejetas integradas a las paredes laterales para anclaje M3 a la base MDF (4x M3)
    for (pt = [[24.0, -44.0], [24.0, 44.0], [102.0, -44.0], [102.0, 44.0]]) {
        sy = pt[1] > 0 ? 1 : -1;
        difference() {
            hull() {
                translate([pt[0], pt[1], 0]) cylinder(d=8.0, h=10.0);
                translate([pt[0], sy * (W_cuerpo/2 - t_pared/2), 0])
                    cylinder(d=6.0, h=10.0);
            }
            translate([pt[0], pt[1], -1]) cylinder(d=2.8, h=12.0);
        }
    }
}

carcasa_externa_2wd();
