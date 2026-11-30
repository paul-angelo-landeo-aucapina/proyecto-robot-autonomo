// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - CHASIS BASE DE MDF 14.9 x 10.0 / 15.0 cm
// Dimensiones: 149.0 mm largo, 100.0 mm cintura angosta, 150.0 mm cabeza trasera en T
// Espesor: 3.0 mm (MDF cortado láser)
// Orientación (REP-103): +X hacia adelante (proa 10 cm), X=0 en cabeza trasera (15 cm), Y=0 eje central
// ==============================================================================

$fn = 48;

// Parámetros principales (mm)
L_base_mdf = 149.0;
W_cintura = 100.0;      // Parte menos ancha (10.0 cm)
W_cabeza_tras = 150.0;  // Parte más ancha / T trasera (15.0 cm)
t_mdf = 3.0;

// Cinemática de ejes
x_eje_motriz = 65.0;    // Eje motriz (ruedas d=66 mm, w=26 mm, vía 130 mm)
x_caster_front = 133.0; // Rueda loca frontal (batalla = 68.0 mm)

// Coordenadas de los 4 separadores M3 para la PCB modular AJV (90 x 150 mm)
pcb_standoffs = [
    [18.0, -37.0],
    [18.0,  37.0],
    [124.0, -37.0],
    [124.0,  37.0]
];

module chasis_base_mdf_2wd() {
    color([0.74, 0.56, 0.36]) // Tono MDF natural
    difference() {
        union() {
            // 1. Cabeza trasera en T (150 mm de ancho, borde curvo en X=0..30 mm)
            hull() {
                translate([14.0, 0, 0])
                    resize([28.0, 128.0, t_mdf])
                    cylinder(d=28.0, h=t_mdf);
                translate([24.0, -(W_cabeza_tras/2 - 6.0), 0]) cylinder(r=6.0, h=t_mdf);
                translate([24.0,  (W_cabeza_tras/2 - 6.0), 0]) cylinder(r=6.0, h=t_mdf);
                translate([30.0, -(W_cabeza_tras/2 - 4.0), 0]) cylinder(r=4.0, h=t_mdf);
                translate([30.0,  (W_cabeza_tras/2 - 4.0), 0]) cylinder(r=4.0, h=t_mdf);
            }

            // 2. Cuerpo angosto central y proa redondeada frontal (100 mm ancho, X=26..149 mm)
            hull() {
                translate([26.0, -(W_cintura/2 - 4.0), 0]) cylinder(r=4.0, h=t_mdf);
                translate([26.0,  (W_cintura/2 - 4.0), 0]) cylinder(r=4.0, h=t_mdf);
                translate([132.0, -(W_cintura/2 - 12.0), 0]) cylinder(r=12.0, h=t_mdf);
                translate([132.0,  (W_cintura/2 - 12.0), 0]) cylinder(r=12.0, h=t_mdf);
                translate([L_base_mdf - 12.0, 0, 0])
                    resize([24.0, 68.0, t_mdf])
                    cylinder(d=24.0, h=t_mdf);
            }
        }

        // 3. Ranuras decorativas/aligerado de cabeza trasera (fiel al chasis físico)
        translate([8.0, 0, t_mdf/2])
            cube([3.0, 44.0, t_mdf + 2], center=true);
        for (sy = [-1, 1]) {
            translate([16.0, sy * 48.0, t_mdf/2])
                rotate([0, 0, sy * -25])
                cube([3.0, 26.0, t_mdf + 2], center=true);
        }

        // 4. Orificio circular trasero Ø 20 mm (pasacables / interruptor)
        translate([22.0, 0, -1]) cylinder(d=20.0, h=t_mdf + 2);

        // 5. Ranuras laterales para sujeción de motores TT y bridas
        for (sy = [-1, 1]) {
            // Slots traseros junto a las alas
            for (i = [-1:1]) {
                translate([34.0, sy * (37.0 + i * 5.0), t_mdf/2])
                    cube([7.0, 3.0, t_mdf + 2], center=true);
            }
            // Calados en cruz centrales y ranuras verticales de bracket TT
            translate([62.0, sy * 22.0, t_mdf/2]) cube([14.0, 4.0, t_mdf + 2], center=true);
            translate([62.0, sy * 22.0, t_mdf/2]) cube([4.0, 14.0, t_mdf + 2], center=true);
            translate([78.0, sy * 36.0, t_mdf/2]) cube([10.0, 3.2, t_mdf + 2], center=true);
            // Muesca lateral de borde
            translate([88.0, sy * (W_cintura/2 - 0.5), t_mdf/2])
                cube([10.0, 3.0, t_mdf + 2], center=true);
            // Slots delanteros (batería/bridas)
            translate([110.0, sy * 18.0, t_mdf/2]) cube([12.0, 3.2, t_mdf + 2], center=true);
            for (j = [-1:1]) {
                translate([118.0 + j * 5.0, sy * 41.0, t_mdf/2])
                    cube([3.0, 7.0, t_mdf + 2], center=true);
            }
        }

        // 6. Ventana central pasacables (rectangular)
        translate([82.0, 0, t_mdf/2]) cube([12.0, 8.0, t_mdf + 2], center=true);

        // 7. Patrón de fijación de rueda loca frontal (Caster M3 en X=133 mm)
        for (dx = [-10.0, 10.0]) {
            for (dy = [-10.0, 10.0]) {
                translate([x_caster_front + dx, dy, -1])
                    cylinder(d=3.2, h=t_mdf + 2);
            }
        }

        // 8. Taladros M3 de anclaje para separadores de PCB AJV (90 x 150 mm)
        for (pt = pcb_standoffs) {
            translate([pt[0], pt[1], -1]) cylinder(d=3.2, h=t_mdf + 2);
        }

        // 9. Taladros M3 de fijación de carcasa superior (despejados de separadores y ruedas)
        for (pt = [[24.0, -44.0], [24.0, 44.0], [102.0, -44.0], [102.0, 44.0]]) {
            translate([pt[0], pt[1], -1]) cylinder(d=3.2, h=t_mdf + 2);
        }
    }
}

chasis_base_mdf_2wd();
