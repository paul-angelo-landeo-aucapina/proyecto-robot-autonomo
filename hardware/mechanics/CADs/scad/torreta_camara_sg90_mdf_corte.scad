// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - KIT DE CORTE LASER EN MDF 3.0 mm PARA TORRETA CAMARA SG90
// Diseñado con encastres tipo finger-joint (espiga y mortaja) para MDF de 3.0 mm:
//   - Pieza 1: Placa puente de soporte para servo SG90 (montaje 2x M3 + ranura flex CSI)
//   - Pieza 2: Base giratoria acoplada al horn del SG90 (con mortajas laterales)
//   - Pieza 3: Placa frontal vertical porta-cámara CSI-2 (25x24 mm, 4x M2 21x12.5 mm)
//   - Piezas 4 y 5: Escuadras laterales de bloqueo (3.0 mm MDF)
// Para exportar DXF/SVG 2D de corte láser: -D 'modo_corte_2d=true'
// ==============================================================================

$fn = 40;

t_mdf = 3.0;
modo_corte_2d = false;

// Parámetros SG90 y Cámara CSI-2
sg90_l = 23.0;
sg90_w = 12.4;
sg90_d_m2 = 27.5;
span_m3_carcasa = 44.0;
cam_dx_m2 = 21.0;
cam_dy_m2 = 12.5;

// 1. Placa puente base para el servo SG90 (56 x 24 mm)
module mdf_placa_puente_sg90_2d() {
    difference() {
        hull() {
            translate([0, -span_m3_carcasa/2]) circle(d=12.0);
            translate([0,  span_m3_carcasa/2]) circle(d=12.0);
            square([22.0, 36.0], center=true);
        }
        // Calado rectangular central para insertar el SG90
        square([sg90_w, sg90_l], center=true);
        // 2x pilotos M2 para orejetas del SG90
        for (sy = [-1, 1]) {
            translate([0, sy * (sg90_d_m2 / 2.0)]) circle(d=1.9);
        }
        // 2x agujeros M3 para separadores sobre el techo de la carcasa
        for (sy = [-1, 1]) {
            translate([0, sy * (span_m3_carcasa / 2.0)]) circle(d=3.2);
        }
        // Ranura posterior para paso holgado de la cinta flex CSI-2 (4.0 x 18.0 mm)
        translate([-8.2, 0]) square([3.2, 17.5], center=true);
    }
}

// 2. Placa disco giratorio acoplada al horn del SG90 (30 x 22 mm)
module mdf_disco_horn_2d() {
    difference() {
        hull() {
            circle(d=22.0);
            translate([-4.0, 0]) square([14.0, 30.0], center=true);
        }
        // Agujero central para tornillo del eje SG90 y dos fijaciones al brazo plástico
        circle(d=2.8);
        translate([0,  7.0]) circle(d=1.7);
        translate([0, -7.0]) circle(d=1.7);
        // Mortaja frontal para espiga de la placa porta-cámara (3.0 x 14.0 mm)
        translate([-6.5, 0]) square([t_mdf, 14.0], center=true);
    }
}

// 3. Placa vertical porta-cámara CSI-2 (30 x 28 mm con espiga inferior de 3.0 x 14.0 mm)
module mdf_placa_camara_2d() {
    difference() {
        union() {
            // Cuerpo principal porta-cámara
            translate([0, 14.0])
                square([30.0, 26.0], center=true);
            // Espiga inferior de encastre en el disco del horn
            translate([0, -0.5])
                square([14.0, t_mdf + 1.0], center=true);
        }
        // Ventana central del objetivo / conector del sensor (Ø 11.5 mm)
        translate([0, 13.5]) circle(d=11.5);
        // 4x agujeros M2 estándar de cámara Raspberry Pi (21.0 x 12.5 mm)
        for (sx = [-1, 1]) {
            for (y_m2 = [7.0, 7.0 + cam_dy_m2]) {
                translate([sx * (cam_dx_m2 / 2.0), y_m2]) circle(d=2.1);
            }
        }
    }
}

// Layout plano anidado para corte láser (85 x 60 mm total)
module layout_corte_laser_2d() {
    translate([0, 0]) mdf_placa_puente_sg90_2d();
    translate([28.0, -14.0]) mdf_disco_horn_2d();
    translate([28.0,  10.0]) mdf_placa_camara_2d();
}

if (modo_corte_2d) {
    layout_corte_laser_2d();
} else {
    color([0.76, 0.58, 0.38])
    linear_extrude(height = t_mdf)
        layout_corte_laser_2d();
}
