"""Part A: build ajv_diy2l_lib (symbols + hand-drill footprints), schematic copy, tables, project, DRU."""
import os, re, sys, glob, json, shutil, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp
from sexp import Sym, find, find1
import diy_rules as R

OUT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.abspath(os.path.join(OUT, '..', 'kicad_esp32_pizero_baquelita'))
STD = '/usr/share/kicad/footprints/'
STD_SYM = '/usr/share/kicad/symbols/'
NAME = 'ajv_esp32_pizero_diy2l'
LIB = 'ajv_diy2l_lib'

STD_FP = {
    'LED_D3.0mm': 'LED_THT.pretty', 'D_DO-201AD_P15.24mm_Horizontal': 'Diode_THT.pretty',
    'MountingHole_3.2mm_M3': 'MountingHole.pretty',
    'TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal': 'TerminalBlock_Phoenix.pretty',
    'PinHeader_1x06_P2.54mm_Vertical': 'Connector_PinHeader_2.54mm.pretty',
    'PinHeader_1x07_P2.54mm_Vertical': 'Connector_PinHeader_2.54mm.pretty',
    'R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical': 'Resistor_THT.pretty',
    'R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal': 'Resistor_THT.pretty',
}
# footprint -> (shape, w, h, drill)   w along local x, h along local y
PADSPEC = {
    'AJV_DOIT_ESP32_DevKitV1_30P': ('oval', 1.8, 2.2, 1.0),
    'AJV_TB6612FNG_Module': ('oval', 2.2, 1.8, 1.0),
    'AJV_MPU6050_GY521': ('oval', 2.2, 1.8, 1.0),
    'AJV_MP1584EN_Buck_5V': ('circle', 2.0, 2.0, 1.05),
    'AJV_RPi_Zero_2W_FaceDown_2P54': ('circle', 1.8, 1.8, 1.0),
    'PinHeader_1x06_P2.54mm_Vertical': ('oval', 2.2, 1.8, 1.0),
    'PinHeader_1x07_P2.54mm_Vertical': ('oval', 2.2, 1.8, 1.0),
    'TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal': ('circle', 2.6, 2.6, 1.3),
    'AJV_Fuse_5x20mm_P17_78': ('circle', 2.8, 2.8, 1.3),
    'D_DO-201AD_P15.24mm_Horizontal': ('circle', 3.0, 3.0, 1.6),
    'R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical': ('oval', 1.9, 2.2, 0.9),
    'R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal': ('circle', 2.2, 2.2, 0.9),
    'AJV_C_Disc_P2_54': ('oval', 1.9, 2.2, 0.9),
    'AJV_CP_D5_P2_54': ('oval', 1.9, 2.2, 1.0),
    'AJV_CP_D8_P5_08': ('circle', 2.2, 2.2, 1.0),
    'AJV_CP_D8_P7_62': ('circle', 2.2, 2.2, 1.0),
    'LED_D3.0mm': ('oval', 1.9, 2.2, 0.9),
    'AJV_NetTie_Star_2P54': ('circle', 1.8, 1.8, 1.0),
}
BOTTOM_FPS = {'AJV_MPU6050_GY521', 'PinHeader_1x06_P2.54mm_Vertical'}
USED = list(PADSPEC) + ['MountingHole_3.2mm_M3']


def fnum(s):
    return float(s)


FACEDOWN = 'AJV_RPi_Zero_2W_FaceDown_2P54'
FACEUP = 'AJV_RPi_Zero_2W_FaceUp_2P54'
# Official Raspberry Pi Zero 2 W drawing: 65 x 30 mm, M2.5 holes 3.5 mm from every edge (58 x 23 mm pattern).
PI_HOLE_X, PI_HOLE_Y = 29.0, 11.5


def facedown_from_faceup(t):
    """Pi flipped upside-down about the board's long (Y) axis: x -> -x for every pad (header stays on -Y, pin 1 moves to +X);
    standoff holes are placed on the exact official 58 x 23 mm pattern (the FaceUp copy was grid-snapped and off by up to 1.34 mm)."""
    t[1] = FACEDOWN
    holes = []
    for p in find(t, 'pad'):
        at = find1(p, 'at')
        if p[2] == 'np_thru_hole':
            holes.append(p)
        else:
            at[1] = -float(at[1])
    for p, (sx, sy) in zip(holes, ((-1, -1), (1, -1), (-1, 1), (1, 1))):
        at = find1(p, 'at'); at[1] = sx * PI_HOLE_X; at[2] = sy * PI_HOLE_Y
    for c in list(t):
        if isinstance(c, list) and c and c[0] == 'fp_text':
            t.remove(c)
        elif isinstance(c, list) and c and c[0] == 'descr':
            c[1] = 'Raspberry Pi Zero 2 W FACE-DOWN (male header on top of the Pi, flipped into a 2x20 female socket) + 4x M2.5 standoffs'
        elif isinstance(c, list) and c and c[0] == 'property' and c[1] == 'Value':
            c[2] = FACEDOWN

    def txt(s, x, y, rot=0, size=1.0):
        return [Sym('fp_text'), Sym('user'), s, [Sym('at'), x, y, rot], [Sym('layer'), 'F.SilkS'],
                [Sym('effects'), [Sym('font'), [Sym('size'), size, size], [Sym('thickness'), 0.16]]]]
    for e in (txt('RPi ZERO 2 W (FACE-DOWN + 4xM2.5)', 0.0, 2.0), txt('PIN 1 (3V3)', 20.5, -7.2, 0, 0.85),
              txt('PIN 2 (+5V)', 20.5, -14.8, 0, 0.85), txt('microSD', 30.6, 0.0, 90, 0.9), txt('CSI CAM', -30.6, 0.0, 90, 0.9),
              txt('USB / HDMI (underside)', 0.0, 12.5, 0, 0.9)):
        t.append(e)
    return t


def _map_bottom_layer(node):
    """Map F.SilkS/F.CrtYd/F.Fab/F.Cu graphic/property layers to B.* without X-mirroring coordinates."""
    layer_map = {'F.Cu': 'B.Cu', 'F.SilkS': 'B.SilkS', 'F.Silkscreen': 'B.SilkS',
                 'F.CrtYd': 'B.CrtYd', 'F.Fab': 'B.Fab', 'F.Mask': 'B.Mask'}
    ly = find1(node, 'layer')
    if ly and len(ly) > 1 and str(ly[1]) in layer_map:
        ly[1] = layer_map[str(ly[1])]
        if str(ly[1]) in ('B.SilkS', 'B.Fab'):
            eff = find1(node, 'effects')
            if eff:
                just = find1(eff, 'justify')
                if just:
                    if Sym('mirror') not in just[1:] and 'mirror' not in just[1:]:
                        just.append(Sym('mirror'))
                else:
                    eff.append([Sym('justify'), Sym('mirror')])


def mount_on_bottom(t, label=None):
    """Convert footprint to mount physically on B.Cu (underside) while soldering on F.Cu (non-PTH DIY).
    Preserves top-view pad and outline coordinates (0 X-mirror, so chip-facing-UP modules stay un-mirrored)."""
    ly = find1(t, 'layer')
    if ly:
        ly[1] = 'B.Cu'
    for c in t[2:]:
        if not isinstance(c, list) or not c:
            continue
        if c[0] == 'pad':
            continue
        _map_bottom_layer(c)
    for p in find(t, 'pad'):
        if p[2] != 'thru_hole':
            continue
        play = find1(p, 'layers')
        if play:
            play[1:] = ['F.Cu', 'F.Mask']
        if not find1(p, 'zone_connect'):
            p.append([Sym('zone_connect'), 2])
    if label:
        t.append([Sym('fp_text'), Sym('user'), label, [Sym('at'), 0.0, 0.0, 0], [Sym('layer'), 'B.SilkS'],
                  [Sym('effects'), [Sym('font'), [Sym('size'), 0.85, 0.85], [Sym('thickness'), 0.14]], [Sym('justify'), Sym('mirror')]]])
    return t


def convert_fp(name):
    path = f'{SRC}/ajv_baquelita_lib.pretty/{name if name != FACEDOWN else FACEUP}.kicad_mod'
    if not os.path.exists(path):
        path = f'{STD}{STD_FP[name]}/{name}.kicad_mod'
    t = sexp.parse(open(path).read())
    t[1] = name
    if name == FACEDOWN: t = facedown_from_faceup(t)
    if name in PADSPEC:
        shape, w, h, dr = PADSPEC[name]
        for p in find(t, 'pad'):
            if p[2] != 'thru_hole':
                continue
            pin = p[1]
            p[3] = Sym('rect') if (pin == '1' and shape == 'oval') else Sym(shape)
            find1(p, 'size')[1:] = [w, h]
            d = find1(p, 'drill')
            d[1:] = [dr]
            lay = find1(p, 'layers')
            lay[1:] = ['B.Cu', 'B.Mask']
            at = find1(p, 'at')
            if name == 'AJV_MPU6050_GY521' and abs(float(at[1]) + 5.5) < 1e-6:
                at[1] = -5.08
            for k in ('roundrect_rratio',):
                r = find1(p, k)
                if r:
                    p.remove(r)
    if name in BOTTOM_FPS:
        lbl = 'B.Cu (CHIP UP -> PCB)' if name == 'AJV_MPU6050_GY521' else None
        t = mount_on_bottom(t, label=lbl)
    return t


def _extract_symbol_block(src, sym_name):
    marker = f'(symbol "{sym_name}"'
    pos = src.find(marker)
    assert pos >= 0, f'missing symbol {sym_name}'
    depth = 0
    for i in range(pos, len(src)):
        if src[i] == '(':
            depth += 1
        elif src[i] == ')':
            depth -= 1
            if depth == 0:
                return src[pos:i + 1]
    raise RuntimeError(f'unbalanced symbol {sym_name}')


def _upgrade_tof_to_1x6(sch):
    conn_sym = open(f'{STD_SYM}Connector_Generic.kicad_sym').read()
    sym06 = _extract_symbol_block(conn_sym, 'Conn_01x06').replace('(symbol "Conn_01x06"', '(symbol "Connector_Generic:Conn_01x06"', 1)
    sym05 = _extract_symbol_block(sch, 'Connector_Generic:Conn_01x05')
    sch = sch.replace(sym05, sym06, 1)

    for ref, xw, xshut_old, xshut_new in (
        ('J5', '248.920', 'TOF_XSHUT_L', 'TOF_XSHUT_FRONT'),
        ('J6', '289.560', 'TOF_XSHUT_R', 'TOF_XSHUT_REAR'),
    ):
        xs = '254.000' if ref == 'J5' else '294.640'
        pos_ref = sch.find(f'(property "Reference" "{ref}"')
        sym_start = sch.rfind('(symbol', 0, pos_ref)
        sym_end = sch.find('(instances', pos_ref)
        block = sch[sym_start:sym_end]
        block = block.replace('Connector_Generic:Conn_01x05', 'Connector_Generic:Conn_01x06', 1)
        block = block.replace(f'{LIB}:PinHeader_1x05_P2.54mm_Vertical', f'{LIB}:PinHeader_1x06_P2.54mm_Vertical', 1)
        pin6 = f'\t\t(pin "6" (uuid "{uuid.uuid4()}"))\n\t\t'
        assert '(pin "5"' in block and '(pin "6"' not in block
        sch = sch[:sym_start] + block + pin6 + sch[sym_end:]

        old_wire = (f'(wire (pts (xy {xw} 167.640) (xy {xs} 167.640)) (stroke (width 0) (type default))'
                    if ref == 'J5' else
                    f'(wire (pts (xy {xw} 167.640) (xy {xs} 167.640)) (stroke (width 0) (type default))')
        p_w = sch.find(f'(wire (pts (xy {xw} 167.640) (xy {xs} 167.640))', sym_end)
        assert p_w > 0, ref
        p_lbl = sch.find(f'(label "{xshut_old}" (at {xs} 167.640 0)', p_w)
        assert p_lbl > 0, ref
        p_lbl_end = sch.find('\n', p_lbl) + 1
        chunk = sch[p_w:p_lbl_end].replace('167.640', '170.180').replace(xshut_old, xshut_new)
        nc = f'\t(no_connect (at {xw} 167.640) (uuid "{uuid.uuid4()}"))\n'
        sch = sch[:p_w] + nc + '\t' + chunk + sch[p_lbl_end:]

    sch = sch.replace('"TOF_XSHUT_L"', '"TOF_XSHUT_FRONT"').replace('"TOF_XSHUT_R"', '"TOF_XSHUT_REAR"')
    return sch


def write_all():
    os.makedirs(f'{OUT}/{LIB}.pretty', exist_ok=True)
    for stale in (FACEUP, 'PinHeader_1x05_P2.54mm_Vertical'):
        p = f'{OUT}/{LIB}.pretty/{stale}.kicad_mod'
        if os.path.exists(p): os.remove(p)
    for n in USED:
        t = convert_fp(n)
        open(f'{OUT}/{LIB}.pretty/{n}.kicad_mod', 'w').write(sexp.dumps(t) + '\n')
    # symbol lib
    s = open(f'{SRC}/ajv_baquelita_lib.kicad_sym').read().replace('ajv_baquelita_lib', LIB)
    s = re.sub(r'\(property "Footprint" "((?:[^":]+):)?([^"]+)"', lambda m: f'(property "Footprint" "{LIB}:{m.group(2)}"', s)
    s = s.replace(FACEUP, FACEDOWN).replace('RPi_Zero_2W_FaceUp', 'RPi_Zero_2W_FaceDown')
    open(f'{OUT}/{LIB}.kicad_sym', 'w').write(s)
    # schematic
    sch = open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_sch').read()
    sch = sch.replace('ajv_baquelita_lib', LIB).replace(FACEUP, FACEDOWN).replace('RPi_Zero_2W_FaceUp', 'RPi_Zero_2W_FaceDown')
    def refoot(m):
        n = m.group(2)
        return f'(property "Footprint" "{LIB}:{n}"'
    sch = re.sub(r'\(property "Footprint" "((?:[^":]+):)?([^"]+)"', lambda m: refoot(m) if m.group(2) else m.group(0), sch)
    sch = _upgrade_tof_to_1x6(sch)
    sch = sch.replace('v3.1 Baquelita Simple Cara (90x150 mm, grilla 2.54 mm)', 'v3.2 DIY 2-Layer Toner (100x150 mm, grilla 2.54 mm)')
    for ref in ('H1', 'H2', 'H3', 'H4', 'NT1', 'NT2'):
        i = sch.find(f'(property "Reference" "{ref}"')
        j = sch.rfind('(in_bom yes)', 0, i)
        assert i > 0 and j > 0, ref
        sch = sch[:j] + '(in_bom no)' + sch[j + len('(in_bom yes)'):]
    open(f'{OUT}/{NAME}.kicad_sch', 'w').write(sch)
    # lib tables
    sym = ['(sym_lib_table', '\t(version 7)',
           f'\t(lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.kicad_sym")(options "")(descr "AJV DIY 2-layer modules"))']
    for l in ('Device', 'Connector_Generic', 'power', 'Mechanical'):
        sym.append(f'\t(lib (name "{l}")(type "KiCad")(uri "/usr/share/kicad/symbols/{l}.kicad_sym")(options "")(descr ""))')
    sym.append(')')
    open(f'{OUT}/sym-lib-table', 'w').write('\n'.join(sym) + '\n')
    open(f'{OUT}/fp-lib-table', 'w').write(
        f'(fp_lib_table\n\t(version 7)\n\t(lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.pretty")(options "")(descr "AJV DIY 2-layer THT footprints"))\n)\n')


def write_project(w=100.0, l=150.0):
    pro = json.load(open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_pro'))
    ds = pro['board']['design_settings']
    r = ds['rules']
    r.update({'min_clearance': R.CLR, 'min_copper_edge_clearance': R.EDGE, 'min_track_width': R.SIG_W,
              'min_via_diameter': R.VIA_D, 'min_through_hole_diameter': R.MIN_THROUGH_HOLE, 'min_via_annular_width': R.MIN_ANNULAR_PROJECT,
              'min_hole_clearance': 0.25, 'min_hole_to_hole': 0.5, 'min_text_height': 0.8, 'min_text_thickness': 0.12,
              'min_silk_clearance': 0.0, 'min_microvia_diameter': 0.2, 'min_microvia_drill': 0.1,
              'min_connection': 0.0, 'min_resolved_spokes': 2, 'min_groove_width': 0.0})
    ds['track_widths'] = [0.0, R.SIG_W, R.MID_W, R.HI_W]
    ds['via_dimensions'] = [{'diameter': 0.0, 'drill': 0.0}, {'diameter': R.VIA_D, 'drill': R.VIA_DR}]
    ds['defaults']['zones'] = {'min_clearance': R.ZONE_CLR}
    ds['rule_severities']['silk_over_copper'] = 'ignore'
    ds['rule_severities']['silk_edge_clearance'] = 'ignore'
    ds['rule_severities']['silk_overlap'] = 'ignore'
    ds['rule_severities']['lib_footprint_issues'] = 'ignore'
    ds['rule_severities']['lib_footprint_mismatch'] = 'ignore'
    ds['rule_severities']['solder_mask_bridge'] = 'ignore'
    ds['rule_severities']['courtyards_overlap'] = 'error'
    sig = {'name': 'Default', 'clearance': R.CLR, 'track_width': R.SIG_W, 'via_diameter': R.VIA_D, 'via_drill': R.VIA_DR,
           'diff_pair_gap': 0.25, 'diff_pair_via_gap': 0.25, 'diff_pair_width': 0.2, 'microvia_diameter': 0.3,
           'microvia_drill': 0.1, 'pcb_color': 'rgba(0, 0, 0, 0.000)', 'priority': 2147483647, 'schematic_color': 'rgba(0, 0, 0, 0.000)', 'wire_width': 6, 'bus_width': 12, 'line_style': 0}
    def nc(name, width, prio):
        d = dict(sig); d.update({'name': name, 'track_width': width, 'priority': prio}); return d
    pro['net_settings'] = {'classes': [sig, nc('Logic_Power_Motor', R.MID_W, 1), nc('HighCurrent_Gnd', R.HI_W, 0)],
        'meta': {'version': 4},
        'netclass_assignments': None,
        'netclass_patterns': [
            {'netclass': 'HighCurrent_Gnd', 'pattern': p} for p in R.HI_LIST] + [
            {'netclass': 'Logic_Power_Motor', 'pattern': p} for p in R.MID_LIST]}
    json.dump(pro, open(f'{OUT}/{NAME}.kicad_pro', 'w'), indent=2)


def _netcond(nets):
    return ' || '.join(f"A.NetName == '{n}'" for n in nets)


def build_dru():
    """DRU text generated from diy_rules (rule names carry the values; the audit looks them up by name)"""
    n = R.names()
    f = R.fmt
    return f'''(version 1)
# AJV-PiZero v3.2 DIY 2-layer 100x150 mm (toner transfer + FeCl3, soldered wire-vias)
(rule "{n['via_min']}"
  (constraint via_diameter (min {f(R.VIA_D)}mm))
  (condition "A.Type == 'Via'"))
(rule "{n['via_min_drill']}"
  (constraint hole_size (min {f(R.VIA_DR)}mm))
  (condition "A.Type == 'Via'"))
(rule "{n['pad_gap']}"
  (constraint clearance (min {f(R.PAD_GAP)}mm))
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Parent != B.Parent"))
(rule "{n['copper_edge']}"
  (constraint edge_clearance (min {f(R.EDGE)}mm)))
(rule "{n['power_track']}"
  (constraint track_width (min {f(R.HI_W)}mm))
  (condition "{_netcond(R.HI_LIST)}"))
(rule "{n['logic_power_motor']}"
  (constraint track_width (min {f(R.MID_W)}mm))
  (condition "{_netcond(R.MID_LIST)}"))
(rule "{n['signal_track']}"
  (constraint track_width (min {f(R.SIG_W)}mm)))
# Top-mounted component pads exit ONLY on B.Cu; bottom-mounted (B.Cu) component pads exit ONLY on F.Cu
(rule "no_front_track_on_pad"
  (layer "F.Cu")
  (constraint disallow track)
  (condition "A.Type == 'Track' && B.Type == 'Pad' && A.Layer == 'F.Cu' && B.Parent.Layer == 'F.Cu'"))
(rule "no_back_track_on_bottom_pad"
  (layer "B.Cu")
  (constraint disallow track)
  (condition "A.Type == 'Track' && B.Type == 'Pad' && A.Layer == 'B.Cu' && B.Parent.Layer == 'B.Cu'"))
'''


DRU = build_dru()

if __name__ == '__main__':
    write_all(); write_project()
    open(f'{OUT}/{NAME}.kicad_dru', 'w').write(DRU)
    print('lib+sch+pro+dru written')
