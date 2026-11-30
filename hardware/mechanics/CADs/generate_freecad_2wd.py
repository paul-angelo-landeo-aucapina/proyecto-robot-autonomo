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

# Taladros superiores para plato porta-objetos (X=85 ± 35, Y=±28) y mástil fijo cámara (X=108, Y=±22)
for sx in (-1.0, 1.0):
    for sy in (-1.0, 1.0):
        carcasa = carcasa.cut(
            Part.makeCylinder(1.7, 15.0, FreeCAD.Vector(85.0 + sx * 35.0, sy * 28.0, H_carc - 10.0), FreeCAD.Vector(0, 0, 1))
        )
for sy in (-1.0, 1.0):
    carcasa = carcasa.cut(
        Part.makeCylinder(1.65, 15.0, FreeCAD.Vector(108.0, sy * 22.0, H_carc - 10.0), FreeCAD.Vector(0, 0, 1))
    )
# Ranura superior para paso de cinta flex CSI-2 de cámara (X=96, Y=0, 4x18 mm)
carcasa = carcasa.cut(Part.makeBox(4.0, 18.0, 12.0, FreeCAD.Vector(94.0, -9.0, H_carc - 6.0)))

# Variante AJV-PiZero v3.1 (ToF Frontal 0° + ToF Trasero 180° + 1x OLED centrada)
print("\n[2b/5] Modelando Carcasa AJV-PiZero (ToF Frontal 0° + Trasero 180° + 1x OLED)...")
doc_carc_pz = FreeCAD.newDocument("CarcasaExternaPiZero2WD")
carc_pz = caja_ext.cut(caja_int).cut(arco_izq).cut(arco_der)
for pos_pz, rot_pz in [
    (FreeCAD.Vector(L_carc - 6.0, 0.0, 28.0), FreeCAD.Rotation(0.0, -3.0, 0.0)),
    (FreeCAD.Vector(5.0, 0.0, 58.0), FreeCAD.Rotation(180.0, -3.0, 0.0)),
]:
    cuna_p = Part.makeBox(12.0, 30.0, 18.0, FreeCAD.Vector(-6.0, -15.0, -9.0))
    cuna_p.Placement = FreeCAD.Placement(pos_pz, rot_pz)
    carc_pz = carc_pz.fuse(cuna_p)
    ap_p = Part.makeBox(18.0, 14.0, 10.0, FreeCAD.Vector(-5.0, -7.0, -5.0))
    ap_p.Placement = FreeCAD.Placement(pos_pz, rot_pz)
    seat_p = Part.makeBox(3.2, 25.6, 13.6, FreeCAD.Vector(0.0, -12.8, -6.8))
    seat_p.Placement = FreeCAD.Placement(pos_pz, rot_pz)
    h1_p = Part.makeCylinder(1.15, 16.0, FreeCAD.Vector(-8.0, -10.0, 0.0), FreeCAD.Vector(1, 0, 0))
    h1_p.Placement = FreeCAD.Placement(pos_pz, rot_pz)
    h2_p = Part.makeCylinder(1.15, 16.0, FreeCAD.Vector(-8.0, 10.0, 0.0), FreeCAD.Vector(1, 0, 0))
    h2_p.Placement = FreeCAD.Placement(pos_pz, rot_pz)
    carc_pz = carc_pz.cut(ap_p).cut(seat_p).cut(h1_p).cut(h2_p)

carc_pz = carc_pz.cut(Part.makeBox(12.0, 23.0, 12.0, FreeCAD.Vector(119.0, -11.5, 53.0 - 6.0)))
carc_pz = carc_pz.cut(Part.makeCylinder(2.0, 12.0, FreeCAD.Vector(106.0, -28.0, H_carc - 6.0), FreeCAD.Vector(0, 0, 1)))
carc_pz = carc_pz.cut(Part.makeBox(10.0, 36.0, 26.0, FreeCAD.Vector(-2.0, -18.0, 21.0)))
carc_pz = carc_pz.cut(Part.makeBox(4.0, 18.0, 12.0, FreeCAD.Vector(94.0, -9.0, H_carc - 6.0)))
for sy in (-1.0, 1.0):
    carc_pz = carc_pz.cut(Part.makeCylinder(1.65, 15.0, FreeCAD.Vector(108.0, sy * 22.0, H_carc - 10.0), FreeCAD.Vector(0, 0, 1)))
for px, py in [(24.0, -44.0), (24.0, 44.0), (102.0, -44.0), (102.0, 44.0)]:
    sy = 1.0 if py > 0 else -1.0
    lug = Part.makeCylinder(4.0, 10.0, FreeCAD.Vector(px, py, 0.0), FreeCAD.Vector(0, 0, 1))
    rib = Part.makeBox(8.0, 8.0, 10.0, FreeCAD.Vector(px - 4.0, min(py, sy * (W_carc / 2.0 - t_wall)), 0.0))
    hole = Part.makeCylinder(1.4, 12.0, FreeCAD.Vector(px, py, -1.0), FreeCAD.Vector(0, 0, 1))
    carc_pz = carc_pz.fuse(lug).fuse(rib).cut(hole)

obj_carc_pz = doc_carc_pz.addObject("Part::Feature", "CarcasaExternaPiZero")
obj_carc_pz.Shape = carc_pz
validate_and_export(doc_carc_pz, obj_carc_pz, "carcasa_externa_pizero_2wd", "carcasa_externa_pizero_freecad.stl")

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


# ------------------------------------------------------------------------------
# 4. TORRETA BASE PUENTE SG90 (Montaje 2x M3 Y=±22 mm + Cavidad SG90 + Arco Flex CSI)
# ------------------------------------------------------------------------------
print("\n[4/5] Modelando Torreta Base Puente para Servo SG90...")
doc_tbase = FreeCAD.newDocument("TorretaBaseSG90")
span_m3 = 44.0
h_tbase = 18.0
sg90_l = 23.2
sg90_w = 12.6

puente_sup = Part.makeBox(18.0, span_m3 + 11.0, 4.0, FreeCAD.Vector(-9.0, -(span_m3 + 11.0) / 2.0, h_tbase - 4.0))
pilar_izq = Part.makeBox(18.0, 12.0, h_tbase, FreeCAD.Vector(-9.0, -span_m3 / 2.0 - 5.5, 0.0))
pilar_der = Part.makeBox(18.0, 12.0, h_tbase, FreeCAD.Vector(-9.0, span_m3 / 2.0 - 6.5, 0.0))
collar = Part.makeBox(18.0, sg90_l + 11.0, 3.0, FreeCAD.Vector(-9.0, -(sg90_l + 11.0) / 2.0, h_tbase - 1.5))

tbase = puente_sup.fuse(pilar_izq).fuse(pilar_der).fuse(collar)
# Cavidad central del SG90
tbase = tbase.cut(Part.makeBox(sg90_w, sg90_l, h_tbase + 6.0, FreeCAD.Vector(-sg90_w / 2.0, -sg90_l / 2.0, -1.0)))
# Arco inferior para paso de cinta flex CSI-2
tbase = tbase.cut(Part.makeBox(22.0, 18.0, 9.0, FreeCAD.Vector(-11.0, -9.0, -0.5)))
# Taladros M2 para orejetas del SG90 (27.5 mm) y M3 para carcasa (44.0 mm)
for sy in (-1.0, 1.0):
    tbase = tbase.cut(
        Part.makeCylinder(0.95, 14.0, FreeCAD.Vector(0.0, sy * 13.75, h_tbase - 8.0), FreeCAD.Vector(0, 0, 1))
    )
    tbase = tbase.cut(
        Part.makeCylinder(1.65, h_tbase + 6.0, FreeCAD.Vector(0.0, sy * (span_m3 / 2.0), -1.0), FreeCAD.Vector(0, 0, 1))
    )

obj_tbase = doc_tbase.addObject("Part::Feature", "TorretaBaseSG90")
obj_tbase.Shape = tbase
validate_and_export(doc_tbase, obj_tbase, "torreta_camara_sg90_base", "torreta_camara_sg90_base_freecad.stl")


# ------------------------------------------------------------------------------
# 5. HORQUILLA GIRATORIA PORTA-CAMARA CSI-2 (25 x 24 mm, 4x M2 21.0 x 12.5 mm)
# ------------------------------------------------------------------------------
print("\n[5/5] Modelando Horquilla Giratoria Porta-Cámara CSI-2 (SG90)...")
doc_tyoke = FreeCAD.newDocument("HorquillaCamaraSG90")
disco_horn = Part.makeCylinder(10.0, 4.5, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0, 0, 1))
respaldo_cam = Part.makeBox(3.6, 29.4, 27.0, FreeCAD.Vector(-5.3, -14.7, 3.0))
cartela_l = Part.makeBox(7.0, 3.2, 10.0, FreeCAD.Vector(-3.5, -12.0, 3.0))
cartela_r = Part.makeBox(7.0, 3.2, 10.0, FreeCAD.Vector(-3.5, 8.8, 3.0))

tyoke = disco_horn.fuse(respaldo_cam).fuse(cartela_l).fuse(cartela_r)
# Cavidad inferior para brazo (horn) del SG90 y tornillo M2.5 del eje
tyoke = tyoke.cut(Part.makeCylinder(3.8, 2.5, FreeCAD.Vector(0.0, 0.0, -0.1), FreeCAD.Vector(0, 0, 1)))
tyoke = tyoke.cut(Part.makeBox(5.2, 14.5, 2.2, FreeCAD.Vector(-2.6, 0.0, -0.1)))
tyoke = tyoke.cut(Part.makeCylinder(1.4, 10.0, FreeCAD.Vector(0.0, 0.0, -1.0), FreeCAD.Vector(0, 0, 1)))
# Ventana trasera de ventilación/conector del sensor CSI-2 y 4x taladros M2 (21.0 x 12.5 mm)
tyoke = tyoke.cut(Part.makeBox(10.0, 12.0, 12.0, FreeCAD.Vector(-8.0, -6.0, 10.0)))
for sy in (-1.0, 1.0):
    for zm2 in (7.5, 20.0):
        tyoke = tyoke.cut(
            Part.makeCylinder(1.05, 12.0, FreeCAD.Vector(-8.0, sy * 10.5, zm2), FreeCAD.Vector(1, 0, 0))
        )

obj_tyoke = doc_tyoke.addObject("Part::Feature", "HorquillaCamaraSG90")
obj_tyoke.Shape = tyoke
validate_and_export(doc_tyoke, obj_tyoke, "torreta_camara_sg90_horquilla", "torreta_camara_sg90_horquilla_freecad.stl")

# ------------------------------------------------------------------------------
# 6. SOPORTE ELEVADO FIJO PARA CAMARA CSI-2 (-10° hacia adelante, 38 mm lift)
# ------------------------------------------------------------------------------
print("\n[6/6] Modelando Soporte Elevado Fijo para Cámara CSI-2...")
doc_cam = FreeCAD.newDocument("SoporteCamaraFija")
base_l = Part.makeBox(11.0, 12.0, 4.5, FreeCAD.Vector(-5.5, -27.5, 0.0))
base_r = Part.makeBox(11.0, 12.0, 4.5, FreeCAD.Vector(-5.5, 15.5, 0.0))
pilar_l = Part.makeBox(8.0, 7.5, 38.0, FreeCAD.Vector(-2.0, -19.0, 0.0))
pilar_r = Part.makeBox(8.0, 7.5, 38.0, FreeCAD.Vector(-2.0, 11.5, 0.0))
cuna_cam = Part.makeBox(4.5, 33.4, 28.4, FreeCAD.Vector(4.0, -16.7, 23.8))
cuna_cam.rotate(FreeCAD.Vector(6.0, 0.0, 38.0), FreeCAD.Vector(0, 1, 0), 10.0)
puente_tras = Part.makeBox(6.0, 36.0, 8.0, FreeCAD.Vector(-1.5, -18.0, 30.0))

mast = base_l.fuse(base_r).fuse(pilar_l).fuse(pilar_r).fuse(cuna_cam).fuse(puente_tras)
for sy in (-1.0, 1.0):
    mast = mast.cut(Part.makeCylinder(1.65, 10.0, FreeCAD.Vector(0.0, sy * 22.0, -1.0), FreeCAD.Vector(0, 0, 1)))

lente_cut = Part.makeCylinder(5.75, 18.0, FreeCAD.Vector(-3.0, 0.0, 38.0), FreeCAD.Vector(1, 0, 0))
lente_cut.rotate(FreeCAD.Vector(6.0, 0.0, 38.0), FreeCAD.Vector(0, 1, 0), 10.0)
mast = mast.cut(lente_cut)

for sy in (-1.0, 1.0):
    for sz in (-1.0, 1.0):
        m2_cut = Part.makeCylinder(1.05, 14.0, FreeCAD.Vector(0.0, sy * 10.5, 38.0 + sz * 6.25), FreeCAD.Vector(1, 0, 0))
        m2_cut.rotate(FreeCAD.Vector(6.0, 0.0, 38.0), FreeCAD.Vector(0, 1, 0), 10.0)
        mast = mast.cut(m2_cut)

obj_cam = doc_cam.addObject("Part::Feature", "SoporteCamaraFija")
obj_cam.Shape = mast
validate_and_export(doc_cam, obj_cam, "soporte_camara_fija", "soporte_camara_fija_freecad.stl")

print("\n" + "=" * 80)
print("ACTUALIZACIÓN FREECAD COMPLETADA CON ÉXITO")
print("=" * 80)
