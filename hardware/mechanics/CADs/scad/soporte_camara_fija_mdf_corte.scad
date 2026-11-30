// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - SOPORTE ELEVADO FIJO PARA CAMARA EN MDF 3.0 mm (LASER)
// Diseño finger-joint (espiga y mortaja) sin pegado complejo ni servomotor:
//   - Pieza 1: Placa base anclaje 2x M3 (Y=±22 mm) + ranura central flex CSI-2
//   - Piezas 2 y 3: 2x Pilares laterales inclinados -10° (elevación 38 mm)
//   - Pieza 4: Placa frontal porta-cámara CSI-2 (25x24 mm, M2 21x12.5 mm, lente Ø11.5 mm)
// Para exportar DXF/SVG 2D de corte láser: -D 'modo_corte_2d=true'
// ==============================================================================

$fn = 40;

t_mdf = 3.0;
modo_corte_2d = false;

span_m3_carcasa = 44.0;
cam_dx_m2 = 21.0;
cam_dy_m2 = 12.5;

// 1. Placa base con anclajes M3, ranura flex CSI y mortajas para pilares
module mdf_base_mastil_2d() {
    difference() {
        hull() {
            translate([0, -span_m3_carcasa/2]) circle(d=12.0);
            translate([0,  span_m3_carcasa/2]) circle(d=12.0);
            square([18.0, 38.0], center=true);
        }
        // Taladros M3 carcasa
        for (sy = [-1, 1]) {
            translate([0, sy * (span_m3_carcasa / 2.0)]) circle(d=3.2);
            // Mortajas 10.0 x 3.0 mm para encastrar los 2 pilares verticales en Y = ±15.5 mm
            translate([0, sy * 15.5]) square([10.0, t_mdf], center=true);
        }
        // Ranura pasacable para flex CSI-2 (4.0 x 18.0 mm)
        translate([-4.0, 0]) square([4.0, 18.0], center=true);
    }
}

// 2. Pilar lateral MDF (38 mm altura, inclinación superior -10°, espiga inferior y frontal)
module mdf_pilar_lateral_2d() {
    union() {
        // Cuerpo principal trapezoidal inclinado hacia adelante (+X)
        polygon(points=[
            [-6.0, 0.0],
            [ 6.0, 0.0],
            [11.0, 36.0],
            [ 2.0, 44.0],
            [-4.0, 44.0]
        ]);
        // Espiga inferior (10.0 x 3.0 mm) que entra en la base
        translate([-5.0, -t_mdf]) square([10.0, t_mdf + 0.5]);
        // Espiga frontal inclinada para encastrar placa porta-cámara (10.0 x 3.0 mm)
        translate([9.0, 29.0])
            rotate([0, 0, -10.0])
            square([t_mdf + 0.5, 10.0]);
    }
}

// 3. Placa frontal porta-cámara CSI-2 (36 x 30 mm)
module mdf_cara_camara_2d() {
    difference() {
        square([36.0, 28.0], center=true);
        // Orificio óptico del lente
        circle(d=11.5);
        // 4 taladros M2 (21.0 x 12.5 mm)
        for (sx = [-1, 1]) {
            for (sy = [-1, 1]) {
                translate([sx * (cam_dx_m2 / 2.0), sy * (cam_dy_m2 / 2.0)]) circle(d=2.1);
            }
        }
        // 2 mortajas laterales en X = ±15.5 mm para fijar a ambos pilares
        for (sx = [-1, 1]) {
            translate([sx * 15.5, 0]) square([t_mdf, 10.0], center=true);
        }
    }
}

module layout_corte_camara_fija_2d() {
    translate([0, 0]) mdf_base_mastil_2d();
    translate([22.0, -22.0]) mdf_pilar_lateral_2d();
    translate([42.0, -22.0]) mdf_pilar_lateral_2d();
    translate([75.0,   0.0]) mdf_cara_camara_2d();
}

if (modo_corte_2d) {
    layout_corte_camara_fija_2d();
} else {
    color([0.76, 0.58, 0.38])
    linear_extrude(height = t_mdf)
        layout_corte_camara_fija_2d();
}
