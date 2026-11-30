// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - SOPORTE ELEVADO FIJO PARA CAMARA CSI-2 (IMPRESION 3D)
// Montaje rígido frontal sobre techo de carcasa (2x M3 a X=108 mm, Y=±22 mm).
// Eleva la cámara 38 mm sobre el techo (Z_mundo = 131 mm) con inclinación fija -10°
// hacia abajo para maximizar el campo de visión delantero sin oclusión del chasis.
// Compatible con Raspberry Pi Camera v1.3 / v2 / v3 (25 x 24 mm, M2: 21.0 x 12.5 mm).
// ==============================================================================

$fn = 44;

span_m3_carcasa = 44.0; // Anclajes M3 en Y = ±22.0 mm
elevacion_z = 38.0;     // Altura eje óptico sobre techo de carcasa (Z_mundo ≈ 131 mm)
pitch_abajo_deg = 10.0; // +rotación en Y (REP-103) inclina +X hacia -Z (hacia el suelo)

cam_w = 25.4;
cam_h = 24.4;
cam_dx_m2 = 21.0;
cam_dy_m2 = 12.5;

module soporte_camara_fija() {
    color([0.18, 0.24, 0.32])
    difference() {
        union() {
            // 1. Base de anclaje M3 bilateral con puente hueco para paso del flex CSI-2
            hull() {
                translate([0, -span_m3_carcasa/2, 0]) cylinder(d=11.0, h=4.5);
                translate([0, -14.0, 0]) cylinder(d=10.0, h=4.5);
            }
            hull() {
                translate([0,  span_m3_carcasa/2, 0]) cylinder(d=11.0, h=4.5);
                translate([0,  14.0, 0]) cylinder(d=10.0, h=4.5);
            }

            // 2. Columnas gemelas estilizadas ascendentes (Y = ±15.5 mm -> despeje total para flex de 16 mm)
            for (sy = [-1, 1]) {
                hull() {
                    translate([0, sy * 15.5, 2.0]) cylinder(d=7.5, h=4.0);
                    translate([4.0, sy * 15.5, elevacion_z - 6.0]) cylinder(d=7.5, h=6.0);
                }
            }

            // 3. Cuna frontal fija inclinada -10° hacia adelante para cámara CSI-2 (25 x 24 mm)
            translate([6.0, 0, elevacion_z])
            rotate([0, pitch_abajo_deg, 0])
            union() {
                // Marco de soporte trasero + bisel lateral
                cube([4.2, cam_w + 8.0, cam_h + 4.0], center=true);
                // Visera/parasol cilíndrico protector alrededor del lente (Ø 16 mm ext)
                translate([3.5, 0, 0])
                    rotate([0, 90, 0])
                    cylinder(d=16.0, h=5.0, center=true);
                // Puente trasero hacia pilares laterales
                translate([-3.5, 0, -4.0])
                    cube([4.0, 34.0, 10.0], center=true);
            }
        }

        // A. Taladros pasantes M3 para atornillar al techo de la carcasa (Y = ±22 mm)
        for (sy = [-1, 1]) {
            translate([0, sy * (span_m3_carcasa / 2.0), -1.0])
                cylinder(d=3.3, h=10.0);
            translate([0, sy * (span_m3_carcasa / 2.0), 3.0])
                cylinder(d=6.2, h=4.0);
        }

        // B. Alojamiento cámara CSI-2 + apertura de lente + 4x M2 (21.0 x 12.5 mm)
        translate([6.0, 0, elevacion_z])
        rotate([0, pitch_abajo_deg, 0]) {
            // Apertura central óptica (Ø 11.5 mm pasante)
            rotate([0, 90, 0])
                cylinder(d=11.5, h=20.0, center=true);
            // Alojamiento para componentes SMD traseros de la PCB de cámara
            translate([1.4, 0, 0])
                cube([2.4, 15.0, 14.0], center=true);
            // 4 taladros M2 (21.0 x 12.5 mm)
            for (sy = [-1, 1]) {
                for (sz = [-1, 1]) {
                    translate([0, sy * (cam_dx_m2 / 2.0), sz * (cam_dy_m2 / 2.0)])
                        rotate([0, 90, 0])
                        cylinder(d=2.1, h=14.0, center=true);
                }
            }
            // Ranura inferior trasera pasacable para flex CSI-2 de 16 mm
            translate([0, 0, -cam_h/2 - 0.5])
                cube([6.0, 18.0, 6.0], center=true);
        }

        // C. Canal posterior despejado para bajada vertical del cable flex CSI-2 hacia la carcasa
        translate([-3.0, 0, elevacion_z / 2.0])
            cube([14.0, 21.0, elevacion_z + 10.0], center=true);
    }
}

soporte_camara_fija();
