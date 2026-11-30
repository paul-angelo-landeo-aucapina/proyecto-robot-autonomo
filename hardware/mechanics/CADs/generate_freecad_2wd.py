import math
import os
import FreeCAD
import Part
import Mesh

print("=" * 80)
print("GENERANDO SÓLIDOS B-REP FREECAD (CHASIS MDF 14.9x10/15 cm + PCB AJV 9x15 cm)")
print("=" * 80)

cad_dir = "hardware/mechanics/CADs"
step_dir = os.path.join(cad_dir, "step")
fcstd_dir = os.path.join(cad_dir, "fcstd")
stl_dir = os.path.join(cad_dir, "stl")
for d in (step_dir, fcstd_dir, stl_dir):
    os.makedirs(d, exist_ok=True)


def validate_and_export(doc, obj, base_name, stl_name):
    """Recompute document, validate B-Rep topology, and export STEP, FCStd, and STL."""
    doc.recompute()
    shape = obj.Shape
    assert not shape.isNull(), f"{base_name}: Shape is null"
    assert shape.isValid(), f"{base_name}: Shape is invalid"
    shape.check()
    solids = shape.Solids
    assert len(solids) == 1, f"{base_name}: Expected 1 manifold solid, got {len(solids)}"
    com = solids[0].CenterOfMass
    print(
        f"  [{base_name}] isValid={shape.isValid()} | Solids={len(solids)} | "
        f"Volume={shape.Volume:.1f} mm^3 | CoM=({com.x:.1f}, {com.y:.1f}, {com.z:.1f})"
    )
    Part.export([obj], os.path.join(step_dir, f"{base_name}.step"))
    doc.saveAs(os.path.join(fcstd_dir, f"{base_name}.FCStd"))
    Mesh.export([obj], os.path.join(stl_dir, stl_name))
    FreeCAD.closeDocument(doc.Name)


# ------------------------------------------------------------------------------
# 1. CHASIS BASE MDF (149 x 100 / 150 x 3.0 mm, cabeza trasera 150 mm, proa 100 mm)
# ------------------------------------------------------------------------------
print("\n[1/3] Modelando Chasis Base MDF (149 x 100 / 150 x 3.0 mm)...")
doc_base = FreeCAD.newDocument("ChasisBaseMDF2WD")
L_base = 149.0
W_cintura = 100.0
W_cabeza = 150.0
t_mdf = 3.0
x_eje = 65.0
x_caster = 133.0

# Cabeza trasera en T (X=0..30, Y=-75..+75)
t_head = Part.makeBox(30.0, W_cabeza, t_mdf, FreeCAD.Vector(0.0, -W_cabeza / 2.0, 0.0))
# Chaflán trasero curvo simplificado en esquinas traseras
c_rear_l = Part.makeBox(16.0, 26.0, t_mdf + 2.0, FreeCAD.Vector(-1.0, W_cabeza / 2.0 - 20.0, -1.0))
c_rear_r = Part.makeBox(16.0, 26.0, t_mdf + 2.0, FreeCAD.Vector(-1.0, -W_cabeza / 2.0 - 6.0, -1.0))
t_head = t_head.cut(c_rear_l).cut(c_rear_r)

# Cuerpo angosto central y proa (X=26..149, Y=-50..+50)
cuerpo = Part.makeBox(L_base - 26.0, W_cintura, t_mdf, FreeCAD.Vector(26.0, -W_cintura / 2.0, 0.0))
c_nose_l = Part.makeBox(18.0, 18.0, t_mdf + 2.0, FreeCAD.Vector(L_base - 14.0, W_cintura / 2.0 - 14.0, -1.0))
c_nose_r = Part.makeBox(18.0, 18.0, t_mdf + 2.0, FreeCAD.Vector(L_base - 14.0, -W_cintura / 2.0 - 4.0, -1.0))
cuerpo = cuerpo.cut(c_nose_l).cut(c_nose_r)

placa = t_head.fuse(cuerpo)

# Orificio circular trasero Ø20 mm + ventana pasacables central
placa = placa.cut(
    Part.makeCylinder(10.0, t_mdf + 2.0, FreeCAD.Vector(22.0, 0.0, -1.0), FreeCAD.Vector(0, 0, 1))
)
placa = placa.cut(
    Part.makeBox(12.0, 8.0, t_mdf + 2.0, FreeCAD.Vector(76.0, -4.0, -1.0))
)

# Calados en cruz centrales y ranuras motor TT / bridas
for sy in (-1.0, 1.0):
    placa = placa.cut(Part.makeBox(14.0, 4.0, t_mdf + 2.0, FreeCAD.Vector(55.0, sy * 22.0 - 2.0, -1.0)))
    placa = placa.cut(Part.makeBox(4.0, 14.0, t_mdf + 2.0, FreeCAD.Vector(60.0, sy * 22.0 - 7.0, -1.0)))
    placa = placa.cut(Part.makeBox(10.0, 3.2, t_mdf + 2.0, FreeCAD.Vector(73.0, sy * 36.0 - 1.6, -1.0)))
    placa = placa.cut(Part.makeBox(12.0, 3.2, t_mdf + 2.0, FreeCAD.Vector(104.0, sy * 18.0 - 1.6, -1.0)))

# Taladros caster frontal M3 (X=133)
for dx in (-10.0, 10.0):
    for dy in (-10.0, 10.0):
        placa = placa.cut(
            Part.makeCylinder(1.6, t_mdf + 2.0, FreeCAD.Vector(x_caster + dx, dy, -1.0), FreeCAD.Vector(0, 0, 1))
        )

# Taladros M3 para separadores PCB AJV (90 x 150 mm) y fijación carcasa
for px, py in [(18.0, -37.0), (18.0, 37.0), (124.0, -37.0), (124.0, 37.0),
               (24.0, -44.0), (24.0, 44.0), (102.0, -44.0), (102.0, 44.0)]:
    placa = placa.cut(
        Part.makeCylinder(1.6, t_mdf + 2.0, FreeCAD.Vector(px, py, -1.0), FreeCAD.Vector(0, 0, 1))
    )

obj_base = doc_base.addObject("Part::Feature", "ChasisBaseMDF")
obj_base.Shape = placa
validate_and_export(doc_base, obj_base, "chasis_base_mdf_149x150", "chasis_base_mdf_freecad.stl")


# ------------------------------------------------------------------------------
# 2. CARCASA EXTERNA (2x VL53L0X ±20°/+3°, 2x SSD1306 OLED, Puerto INMP441)
# ------------------------------------------------------------------------------
print("\n[2/3] Modelando Carcasa Externa (ToFs ±20°/+3°, 2x OLED SSD1306, Mic INMP441)...")
doc_carc = FreeCAD.newDocument("CarcasaExterna2WD")

L_carc = 152.0
W_carc = 104.0
H_carc = 74.0
t_wall = 2.4

caja_ext = Part.makeBox(L_carc, W_carc, H_carc, FreeCAD.Vector(0.0, -W_carc / 2.0, 0.0))
c1 = Part.makeBox(20.0, 16.0, H_carc + 2.0, FreeCAD.Vector(L_carc - 15.0, W_carc / 2.0 - 12.0, -1.0))
c2 = Part.makeBox(20.0, 16.0, H_carc + 2.0, FreeCAD.Vector(L_carc - 15.0, -W_carc / 2.0 - 4.0, -1.0))
caja_ext = caja_ext.cut(c1).cut(c2)

caja_int = Part.makeBox(
    L_carc - 2 * t_wall,
    W_carc - 2 * t_wall,
    H_carc - t_wall + 1.0,
    FreeCAD.Vector(t_wall, -(W_carc / 2.0 - t_wall), -1.0),
)
carcasa = caja_ext.cut(caja_int)

# Pasaruedas laterales (X=65, Z_local=14)
arco_izq = Part.makeCylinder(37.5, 22.0, FreeCAD.Vector(x_eje, W_carc / 2.0 - 20.0, 14.0), FreeCAD.Vector(0, 1, 0))
arco_der = Part.makeCylinder(37.5, 22.0, FreeCAD.Vector(x_eje, -W_carc / 2.0 - 2.0, 14.0), FreeCAD.Vector(0, 1, 0))
carcasa = carcasa.cut(arco_izq).cut(arco_der)

# Alojamientos rotados para 2x VL53L0X (±20° yaw, +3° pitch)
z_tof = 30.0
for yaw_deg, y_pos in [(-20.0, -24.0), (20.0, 24.0)]:
    rot = FreeCAD.Rotation(yaw_deg, -3.0, 0.0)
    pos = FreeCAD.Vector(L_carc - 13.0, y_pos, z_tof)
    cuna_pos = Part.makeBox(12.0, 30.0, 18.0, FreeCAD.Vector(-6.0, -15.0, -9.0))
    cuna_pos.Placement = FreeCAD.Placement(pos, rot)
    carcasa = carcasa.fuse(cuna_pos)

    ap = Part.makeBox(18.0, 14.0, 10.0, FreeCAD.Vector(-5.0, -7.0, -5.0))
    ap.Placement = FreeCAD.Placement(pos, rot)
    seat = Part.makeBox(3.2, 25.6, 13.6, FreeCAD.Vector(0.0, -12.8, -6.8))
    seat.Placement = FreeCAD.Placement(pos, rot)
    h1 = Part.makeCylinder(1.15, 16.0, FreeCAD.Vector(-8.0, -10.0, 0.0), FreeCAD.Vector(1, 0, 0))
    h1.Placement = FreeCAD.Placement(pos, rot)
    h2 = Part.makeCylinder(1.15, 16.0, FreeCAD.Vector(-8.0, 10.0, 0.0), FreeCAD.Vector(1, 0, 0))
    h2.Placement = FreeCAD.Placement(pos, rot)
    carcasa = carcasa.cut(ap).cut(seat).cut(h1).cut(h2)

# Ventanas para 2x OLED SSD1306 I2C (X=125, Y=±20, Z=53)
for y_oled in (-20.0, 20.0):
    win = Part.makeBox(12.0, 23.0, 12.0, FreeCAD.Vector(119.0, y_oled - 11.5, 53.0 - 6.0))
    carcasa = carcasa.cut(win)

# Puerto acústico INMP441 (X=106, Y=-28)
carcasa = carcasa.cut(
    Part.makeCylinder(2.0, 12.0, FreeCAD.Vector(106.0, -28.0, H_carc - 6.0), FreeCAD.Vector(0, 0, 1))
)

# Ventana trasera USB-C / antena ESP32-S3
carcasa = carcasa.cut(Part.makeBox(10.0, 36.0, 26.0, FreeCAD.Vector(-2.0, -18.0, 21.0)))

# Taladros superiores para plato porta-objetos (X=85 ± 35, Y=±28)
for sx in (-1.0, 1.0):
    for sy in (-1.0, 1.0):
        carcasa = carcasa.cut(
            Part.makeCylinder(1.7, 15.0, FreeCAD.Vector(85.0 + sx * 35.0, sy * 28.0, H_carc - 10.0), FreeCAD.Vector(0, 0, 1))
        )

# Orejetas inferiores M3 integradas a las paredes (24, ±44) y (102, ±44)
for px, py in [(24.0, -44.0), (24.0, 44.0), (102.0, -44.0), (102.0, 44.0)]:
    sy = 1.0 if py > 0 else -1.0
    lug = Part.makeCylinder(4.0, 10.0, FreeCAD.Vector(px, py, 0.0), FreeCAD.Vector(0, 0, 1))
    rib = Part.makeBox(8.0, 8.0, 10.0, FreeCAD.Vector(px - 4.0, min(py, sy * (W_carc / 2.0 - t_wall)), 0.0))
    hole = Part.makeCylinder(1.4, 12.0, FreeCAD.Vector(px, py, -1.0), FreeCAD.Vector(0, 0, 1))
    carcasa = carcasa.fuse(lug).fuse(rib).cut(hole)

obj_carc = doc_carc.addObject("Part::Feature", "CarcasaExterna")
obj_carc.Shape = carcasa
validate_and_export(doc_carc, obj_carc, "carcasa_externa_2wd", "carcasa_externa_freecad.stl")


# ------------------------------------------------------------------------------
# 3. PLATO PORTA-OBJETOS COMPACTO (105 x 85 x 8.0 mm)
# ------------------------------------------------------------------------------
print("\n[3/3] Modelando Plato Porta-Objetos Compacto (105 x 85 x 8.0 mm)...")
doc_plato = FreeCAD.newDocument("PlatoPortaObjetos2WD")
L_p = 105.0
W_p = 85.0
H_borde = 8.0
t_piso = 2.5
t_borde = 2.5
dx_p = 70.0
dy_p = 56.0

caja_p_ext = Part.makeBox(L_p, W_p, H_borde, FreeCAD.Vector(0.0, -W_p / 2.0, 0.0))
caja_p_int = Part.makeBox(
    L_p - 2 * t_borde,
    W_p - 2 * t_borde,
    H_borde - t_piso + 1.0,
    FreeCAD.Vector(t_borde, -(W_p / 2.0 - t_borde), t_piso),
)
plato = caja_p_ext.cut(caja_p_int)

for sx in (-1.0, 1.0):
    for sy in (-1.0, 1.0):
        px = L_p / 2.0 + sx * (dx_p / 2.0)
        py = sy * (dy_p / 2.0)
        plato = plato.fuse(Part.makeCylinder(5.0, 5.0, FreeCAD.Vector(px, py, -5.0), FreeCAD.Vector(0, 0, 1)))
        plato = plato.cut(Part.makeCylinder(1.7, H_borde + 8.0, FreeCAD.Vector(px, py, -6.0), FreeCAD.Vector(0, 0, 1)))

for i in range(-4, 5):
    estria = Part.makeBox(2.0, W_p - 2 * t_borde - 4.0, 1.2, FreeCAD.Vector(L_p / 2.0 + i * 9.5 - 1.0, -(W_p / 2.0 - t_borde - 2.0), t_piso))
    plato = plato.fuse(estria)

obj_plato = doc_plato.addObject("Part::Feature", "PlatoPortaObjetos")
obj_plato.Shape = plato
validate_and_export(doc_plato, obj_plato, "plato_porta_objetos_2wd", "plato_porta_objetos_freecad.stl")

print("\n" + "=" * 80)
print("ACTUALIZACIÓN FREECAD COMPLETADA CON ÉXITO")
print("=" * 80)
