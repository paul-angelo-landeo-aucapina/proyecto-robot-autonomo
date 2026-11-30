// ==============================================================================
// ROBOT MOVIL AUTONOMO 2WD - PLATO PORTA-OBJETOS COMPACTO (CHASIS MDF 14.9 cm)
// Dimensiones Útiles: 105.0 x 85.0 mm con Reborde Anticaída de 8.0 mm
// Centrado sobre Y=0 y X=[0..105] en su marco local (anclajes M3 70 x 56 mm)
// ==============================================================================

$fn = 36;

L_plato = 105.0;
W_plato = 85.0;
H_borde = 8.0;
t_piso = 2.5;
t_borde = 2.5;
r_esquina = 9.0;

// Espaciado de pernos de anclaje (coincidente con techo de carcasa_externa_2wd)
dx_anclaje = 70.0;
dy_anclaje = 56.0;

module plato_porta_objetos_2wd() {
    color([0.20, 0.75, 0.45])
    difference() {
        union() {
            // 1. Cuerpo exterior con esquinas redondeadas centrado en (L_plato/2, 0)
            hull() {
                translate([r_esquina, -(W_plato/2 - r_esquina), 0]) cylinder(r=r_esquina, h=H_borde);
                translate([L_plato - r_esquina, -(W_plato/2 - r_esquina), 0]) cylinder(r=r_esquina, h=H_borde);
                translate([r_esquina,  (W_plato/2 - r_esquina), 0]) cylinder(r=r_esquina, h=H_borde);
                translate([L_plato - r_esquina,  (W_plato/2 - r_esquina), 0]) cylinder(r=r_esquina, h=H_borde);
            }

            // 2. Torretas inferiores de anclaje M3 (Z=-5..0)
            for (sx = [-1, 1]) {
                for (sy = [-1, 1]) {
                    translate([L_plato/2 + sx * (dx_anclaje/2), sy * (dy_anclaje/2), -5.0])
                        cylinder(d=10.0, h=5.0);
                }
            }

            // 3. Nervaduras antideslizantes
            for (i = [-4:4]) {
                translate([L_plato/2 + i * 9.5, 0, t_piso])
                    cube([2.0, W_plato - 2 * (r_esquina + t_borde), 1.2], center=true);
            }
        }

        // 4. Vaciado interior
        translate([0, 0, t_piso])
        hull() {
            translate([r_esquina + t_borde, -(W_plato/2 - r_esquina - t_borde), 0]) cylinder(r=r_esquina - t_borde, h=H_borde);
            translate([L_plato - r_esquina - t_borde, -(W_plato/2 - r_esquina - t_borde), 0]) cylinder(r=r_esquina - t_borde, h=H_borde);
            translate([r_esquina + t_borde,  (W_plato/2 - r_esquina - t_borde), 0]) cylinder(r=r_esquina - t_borde, h=H_borde);
            translate([L_plato - r_esquina - t_borde,  (W_plato/2 - r_esquina - t_borde), 0]) cylinder(r=r_esquina - t_borde, h=H_borde);
        }

        // 5. Taladros avellanados DIN 7991 M3
        for (sx = [-1, 1]) {
            for (sy = [-1, 1]) {
                translate([L_plato/2 + sx * (dx_anclaje/2), sy * (dy_anclaje/2), -6.0])
                    cylinder(d=3.4, h=15.0);
                translate([L_plato/2 + sx * (dx_anclaje/2), sy * (dy_anclaje/2), t_piso + 0.5])
                    cylinder(d1=3.4, d2=6.8, h=2.5);
            }
        }
    }
}

plato_porta_objetos_2wd();
