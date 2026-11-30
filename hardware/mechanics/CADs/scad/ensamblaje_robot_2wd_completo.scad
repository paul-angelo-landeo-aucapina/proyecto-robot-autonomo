// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - ENSAMBLAJE MAESTRO (MDF 14.9 cm + PCB AJV 9x15 cm)
// Marco unificado: X=0 borde trasero (T 15 cm), +X adelante (149 mm), Y=0 centro, Z=0 suelo
// ==============================================================================

use <chasis_base_mdf_2wd.scad>
use <carcasa_externa_2wd.scad>
use <plato_porta_objetos_2wd.scad>
use <soporte_camara_fija.scad>

$fn = 36;

/* [Configuración de Visualización] */
modo_vista = "carcasa_transparente"; // ["completo", "sin_plato", "solo_mecanica", "carcasa_transparente"]
modo_pcb = "ajv_v3_pizero";          // ["ajv_v2_esp32s3", "ajv_v3_pizero"]
mostrar_camara_fija = true;
mostrar_suelo = true;

// Cotas globales (mm)
r_rueda = 33.0;
w_rueda = 26.0;
z_eje_motriz = 33.0;
x_eje_motriz = 65.0;
x_caster = 133.0;
z_base_inf = 16.0;
t_mdf = 3.0;
z_base_sup = z_base_inf + t_mdf; // 19.0 mm
h_separador = 28.0;
z_pcb_inf = z_base_sup + h_separador; // 47.0 mm
t_pcb = 1.6;
z_pcb_sup = z_pcb_inf + t_pcb; // 48.6 mm
h_carcasa = 74.0;
z_techo_carcasa = z_base_sup + h_carcasa; // 93.0 mm

module rueda_motriz() {
    color([0.15, 0.15, 0.15])
    rotate([90, 0, 0])
    difference() {
        cylinder(r=r_rueda, h=w_rueda, center=true);
        cylinder(r=25.0, h=w_rueda + 2, center=true);
    }
    color([0.95, 0.85, 0.10])
    rotate([90, 0, 0])
    cylinder(r=25.0, h=w_rueda - 2, center=true);
}

module motor_tt() {
    // Caja reductora hacia -X (X=53.5), eje en X=65 (+11.5 mm del frente de caja -> -20.5 mm del centro)
    color([0.95, 0.80, 0.15])
    cube([64.0, 22.0, 19.0], center=true);
    color([0.95, 0.95, 0.95])
    translate([-20.5, 0, 0])
    rotate([90, 0, 0])
    cylinder(d=5.4, h=36.0, center=true);
}

module rueda_loca_caster() {
    color([0.75, 0.75, 0.75])
    translate([0, 0, z_base_inf - 6.0])
        cylinder(d=32.0, h=6.0);
    color([0.90, 0.90, 0.95])
    translate([0, 0, 8.0])
        sphere(r=8.0);
}

module bateria_y_pcb_ajv() {
    // Pack 2S 18650 centrado entre motores TT (X=56, Y=0, Z=19..40)
    color([0.12, 0.12, 0.12])
    translate([56.0, 0, z_base_sup + 10.5])
        cube([78.0, 40.0, 21.0], center=true);
    for (sy = [-1, 1]) {
        color([0.2, 0.4, 0.85])
        translate([56.0, sy * 10.0, z_base_sup + 10.5])
            rotate([0, 90, 0]) cylinder(d=18.0, h=65.0, center=true);
    }

    // 4 Separadores hexagonales M3 x 28 mm
    color([0.82, 0.72, 0.25])
    for (pt = [[18.0, -37.0], [18.0, 37.0], [124.0, -37.0], [124.0, 37.0]]) {
        translate([pt[0], pt[1], z_base_sup])
            cylinder(d=5.5, h=h_separador, $fn=6);
    }

    // PCB AJV 90 x 150 mm (X=0..150, Y=-45..+45, Z=47.0..48.6)
    color([0.08, 0.42, 0.20])
    translate([75.0, 0, z_pcb_inf + t_pcb/2])
        cube([150.0, 90.0, t_pcb], center=true);

    // Módulo ESP32-S3-DevKitC-1 (64 x 28 mm) montado atrás (X=0..64, Y=0, zócalo 8.5 mm)
    color([0.10, 0.10, 0.12])
    translate([32.0, 0, z_pcb_sup + 10.5])
        cube([64.0, 28.0, 4.0], center=true);

    // Driver TB6612FNG (izquierda) y Buck 5V MP1584EN (derecha)
    color([0.80, 0.15, 0.15])
    translate([55.0, 30.0, z_pcb_sup + 4.0])
        cube([20.0, 20.0, 4.0], center=true);
    color([0.15, 0.35, 0.75])
    translate([55.0, -30.0, z_pcb_sup + 4.0])
        cube([22.0, 17.0, 6.0], center=true);

    // MPU6050 centrado cerca del eje motriz
    color([0.15, 0.25, 0.70])
    translate([86.0, 0, z_pcb_sup + 3.0])
        cube([21.0, 16.0, 3.0], center=true);

    // Micrófono INMP441
    color([0.45, 0.20, 0.65])
    translate([106.0, -28.0, z_pcb_sup + 3.5])
        cube([14.0, 14.0, 3.0], center=true);

    // 2x Displays OLED SSD1306 inclinados en frente superior
    for (sy = [-1, 1]) {
        color([0.05, 0.05, 0.08])
        translate([125.0, sy * 20.0, z_base_sup + 53.0])
            rotate([0, 28.0, 0])
            cube([3.0, 27.0, 27.0], center=true);
    }
}

module ensamblaje_completo_2wd() {
    if (mostrar_suelo) {
        color([0.92, 0.92, 0.92, 0.35])
        translate([75.0, 0, -0.5])
            cube([220.0, 200.0, 1.0], center=true);
    }

    // Chasis MDF 149 x 100/150 mm
    translate([0, 0, z_base_inf])
        chasis_base_mdf_2wd();

    // Ruedas motrices (vía 130 mm -> Y = ±65.0 mm)
    translate([x_eje_motriz,  65.0, z_eje_motriz]) rueda_motriz();
    translate([x_eje_motriz, -65.0, z_eje_motriz]) rueda_motriz();

    // Motores TT (centro en X=85.5 para que eje quede en X=65.0)
    translate([x_eje_motriz + 20.5,  36.0, z_eje_motriz]) motor_tt();
    translate([x_eje_motriz + 20.5, -36.0, z_eje_motriz]) motor_tt();

    // Rueda loca frontal (X=133 mm)
    translate([x_caster, 0, 0]) rueda_loca_caster();

    // Batería, PCB AJV 9x15 cm y módulos
    bateria_y_pcb_ajv();

    // Carcasa externa alineada exactamente sin desfase
    if (modo_vista == "completo" || modo_vista == "sin_plato") {
        translate([0, 0, z_base_sup])
            carcasa_externa_2wd(
                n_oled = (modo_pcb == "ajv_v3_pizero") ? 1 : 2,
                tof_cfg = (modo_pcb == "ajv_v3_pizero") ? "frontal_trasero" : "dual_frontal",
                con_soporte_cam = mostrar_camara_fija
            );
    } else if (modo_vista == "carcasa_transparente") {
        color([0.22, 0.52, 0.84, 0.32])
        translate([0, 0, z_base_sup])
            carcasa_externa_2wd(
                n_oled = (modo_pcb == "ajv_v3_pizero") ? 1 : 2,
                tof_cfg = (modo_pcb == "ajv_v3_pizero") ? "frontal_trasero" : "dual_frontal",
                con_soporte_cam = mostrar_camara_fija
            );
    }

    // Mástil elevado fijo para cámara CSI-2 (-10° hacia adelante, X=108 mm, Z=93..131 mm)
    if (mostrar_camara_fija && modo_vista != "solo_mecanica") {
        translate([108.0, 0, z_techo_carcasa])
            soporte_camara_fija();
    }

    // Plato porta-objetos compacto centrado en X=85 mm (si no se monta soporte superior)
    if (!mostrar_camara_fija && (modo_vista == "completo" || modo_vista == "carcasa_transparente")) {
        translate([85.0 - 52.5, 0, z_techo_carcasa])
            plato_porta_objetos_2wd();
    }
}

ensamblaje_completo_2wd();
