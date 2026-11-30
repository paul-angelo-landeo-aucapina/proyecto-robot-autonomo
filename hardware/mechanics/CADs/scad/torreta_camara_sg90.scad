// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - TORRETA PANORAMICA SG90 PARA CAMARA CSI-2 (RPi Zero 2W)
// Compatible con impresión 3D FDM (PLA/PETG) y anclaje M3 frontal sobre carcasa_externa_2wd.
// Incluye:
//   1. Base puente para microservo SG90 (fijación 2x M3 a carcasa, paso de cinta flex CSI)
//   2. Horquilla giratoria (Pan ±90°) para Raspberry Pi Camera v1.3 / v2 / v3 (25 x 24 mm)
// Selección de pieza por CLI: -D 'modo_pieza="base"' o -D 'modo_pieza="horquilla"'
// ==============================================================================

$fn = 44;

modo_pieza = "ensamblaje"; // ["ensamblaje", "base", "horquilla"]

// Cotas del microservo SG90 (mm)
sg90_l = 23.2;          // Largo de cavidad cuerpo SG90 (nominal 22.8 mm + holgura)
sg90_w = 12.6;          // Ancho de cavidad cuerpo SG90 (nominal 12.2 mm + holgura)
sg90_d_tornillos = 27.5;// Distancia entre centros de orejetas M2 del SG90
sg90_offset_eje = 5.4;  // Desplazamiento del eje de salida respecto al centro de la caja

// Cotas de anclaje M3 a techo frontal de carcasa_externa_2wd
span_m3_carcasa = 44.0; // Tornillos M3 en Y = ±22.0 mm (X = 108.0 mm en carcasa)
h_torreta_base = 18.0;  // Altura del puente para alojar cuerpo inferior del SG90

// Cotas de Raspberry Pi Camera CSI-2 (25.0 x 24.0 mm, patrón M2: 21.0 x 12.5 mm)
cam_w = 25.4;
cam_h = 24.4;
cam_dx_m2 = 21.0;
cam_dy_m2 = 12.5;

// ------------------------------------------------------------------------------
// 1. PIEZA INFERIOR: BASE PUENTE FIJA PARA SERVO SG90 (Impresión 3D sin soportes)
// ------------------------------------------------------------------------------
module torreta_base_sg90() {
    color([0.20, 0.24, 0.30])
    difference() {
        union() {
            // Placa puente principal y columnas laterales M3
            hull() {
                translate([0, -span_m3_carcasa/2, h_torreta_base - 4.0])
                    cylinder(d=11.0, h=4.0);
                translate([0,  span_m3_carcasa/2, h_torreta_base - 4.0])
                    cylinder(d=11.0, h=4.0);
                translate([0, 0, h_torreta_base - 2.0])
                    cube([18.0, sg90_l + 12.0, 4.0], center=true);
            }

            // Pilares laterales de apoyo sobre techo de carcasa (Z=0..h_torreta_base)
            for (sy = [-1, 1]) {
                hull() {
                    translate([0, sy * (span_m3_carcasa/2), 0])
                        cylinder(d=11.0, h=h_torreta_base);
                    translate([0, sy * (sg90_l/2 + 3.5), 0])
                        translate([-7.5, -2.5, 0])
                        cube([15.0, 5.0, h_torreta_base]);
                }
            }

            // Collarín reforzado superior para orejetas del SG90
            translate([0, 0, h_torreta_base])
                cube([18.0, sg90_l + 11.0, 3.0], center=true);
        }

        // Cavidad rectangular pasante para cuerpo del SG90 (eje orientado en Y o X)
        // Orientamos el SG90 transversalmente (largo 23.2 mm en Y, ancho 12.6 mm en X)
        translate([0, 0, h_torreta_base/2])
            cube([sg90_w, sg90_l, h_torreta_base + 6.0], center=true);

        // Taladros M2 para fijar orejetas del SG90 (separados 27.5 mm en Y)
        for (sy = [-1, 1]) {
            translate([0, sy * (sg90_d_tornillos / 2.0), h_torreta_base - 6.0])
                cylinder(d=1.9, h=12.0);
        }

        // Taladros pasantes M3 para atornillar la base al techo de la carcasa (Y = ±22 mm)
        for (sy = [-1, 1]) {
            translate([0, sy * (span_m3_carcasa / 2.0), -1.0])
                cylinder(d=3.3, h=h_torreta_base + 5.0);
            // Avellanado superior para cabeza M3
            translate([0, sy * (span_m3_carcasa / 2.0), h_torreta_base - 2.5])
                cylinder(d=6.4, h=5.0);
        }

        // Arco inferior trasero/frontal libre para lazo de cinta flex CSI-2 (22 pines, 16 mm ancho)
        translate([0, 0, 4.5])
            cube([22.0, 18.0, 9.0], center=true);
    }
}

// ------------------------------------------------------------------------------
// 2. PIEZA SUPERIOR MOVIL: HORQUILLA PORTA-CAMARA CSI-2 (Acople a brazo SG90)
// ------------------------------------------------------------------------------
module horquilla_camara_sg90() {
    color([0.92, 0.48, 0.15])
    difference() {
        union() {
            // Base circular de acople al brazo (horn) del SG90
            cylinder(d=20.0, h=4.5);

            // Respaldo vertical para módulo de cámara CSI-2 (25 x 24 mm) con inclinación +4°
            translate([-3.5, 0, 4.0])
            rotate([0, -4.0, 0])
            union() {
                // Marco rectangular trasero
                translate([0, 0, 13.5])
                    cube([3.6, cam_w + 4.0, cam_h + 3.0], center=true);
                // Cartelas triangulares de rigidez base-respaldo
                for (sy = [-1, 1]) {
                    hull() {
                        translate([3.5, sy * 7.5, 0]) cylinder(d=3.2, h=2.0);
                        translate([0, sy * 10.5, 16.0]) cube([3.6, 3.2, 4.0], center=true);
                    }
                }
                // 4 tetones separadores M2 (1.8 mm de resalte para componentes SMD traseros de cámara)
                for (sy = [-1, 1]) {
                    for (z_m2 = [3.5, 3.5 + cam_dy_m2]) {
                        translate([1.8, sy * (cam_dx_m2 / 2.0), z_m2])
                            rotate([0, 90, 0])
                            cylinder(d=4.6, h=1.8);
                    }
                }
            }
        }

        // Cavidad inferior para encastrar brazo simple estándar de SG90 (horn pocket)
        translate([0, 0, -0.1]) {
            cylinder(d=7.6, h=2.6);
            hull() {
                cylinder(d=6.2, h=2.2);
                translate([0, 14.5, 0]) cylinder(d=4.4, h=2.2);
            }
            // Orificio central M2.5 para tornillo del eje SG90
            cylinder(d=2.8, h=10.0);
            // Orificio de bloqueo antirrotación M1.6 en el brazo a Y = +10.0 mm
            translate([0, 10.0, 0]) cylinder(d=1.7, h=10.0);
        }

        // Vaciados en el respaldo vertical de la cámara
        translate([-3.5, 0, 4.0])
        rotate([0, -4.0, 0]) {
            // Ventana central para conector trasero del sensor / disipación (12 x 12 mm)
            translate([0, 0, 11.5])
                cube([8.0, 12.0, 12.0], center=true);

            // 4 taladros M2 para fijación del PCB 25 x 24 mm (21.0 x 12.5 mm)
            for (sy = [-1, 1]) {
                for (z_m2 = [3.5, 3.5 + cam_dy_m2]) {
                    translate([-3.0, sy * (cam_dx_m2 / 2.0), z_m2])
                        rotate([0, 90, 0])
                        cylinder(d=2.1, h=10.0);
                }
            }

            // Ranura inferior pasacable para la cinta flex CSI-2 de 16 mm
            translate([2.2, 0, 1.0])
                cube([4.0, 17.5, 4.0], center=true);
        }
    }
}

// ------------------------------------------------------------------------------
// SELECTOR DE RENDERIZADO / EXPORTACION STL
// ------------------------------------------------------------------------------
if (modo_pieza == "base") {
    torreta_base_sg90();
} else if (modo_pieza == "horquilla") {
    horquilla_camara_sg90();
} else {
    torreta_base_sg90();
    translate([0, sg90_offset_eje, h_torreta_base + 11.5])
        horquilla_camara_sg90();
}
