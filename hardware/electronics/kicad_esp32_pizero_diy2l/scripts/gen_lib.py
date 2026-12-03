"""Part A: build ajv_diy2l_lib (symbols + hand-drill footprints), schematic copy, tables, project, DRU."""
import os, re, sys, glob, json, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp
from sexp import Sym, find, find1

OUT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.abspath(os.path.join(OUT, '..', 'kicad_esp32_pizero_baquelita'))
STD = '/usr/share/kicad/footprints/'
NAME = 'ajv_esp32_pizero_diy2l'
LIB = 'ajv_diy2l_lib'

STD_FP = {
    'LED_D3.0mm': 'LED_THT.pretty', 'D_DO-201AD_P15.24mm_Horizontal': 'Diode_THT.pretty',
    'MountingHole_3.2mm_M3': 'MountingHole.pretty',
    'TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal': 'TerminalBlock_Phoenix.pretty',
    'PinHeader_1x05_P2.54mm_Vertical': 'Connector_PinHeader_2.54mm.pretty',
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
    'AJV_RPi_Zero_2W_FaceUp_2P54': ('circle', 1.8, 1.8, 1.0),
    'PinHeader_1x05_P2.54mm_Vertical': ('oval', 2.2, 1.8, 1.0),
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
USED = list(PADSPEC) + ['MountingHole_3.2mm_M3']


def fnum(s):
    return float(s)


def convert_fp(name):
    path = f'{SRC}/ajv_baquelita_lib.pretty/{name}.kicad_mod'
    if not os.path.exists(path):
        path = f'{STD}{STD_FP[name]}/{name}.kicad_mod'
    t = sexp.parse(open(path).read())
    t[1] = name
    if name in PADSPEC:
        shape, w, h, dr = PADSPEC[name]
        first = True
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
    # strip any copper graphic on F.Cu (none expected) and 3D models paths stay
    return t


def write_all():
    os.makedirs(f'{OUT}/{LIB}.pretty', exist_ok=True)
    for n in USED:
        t = convert_fp(n)
        open(f'{OUT}/{LIB}.pretty/{n}.kicad_mod', 'w').write(sexp.dumps(t) + '\n')
    # symbol lib
    s = open(f'{SRC}/ajv_baquelita_lib.kicad_sym').read().replace('ajv_baquelita_lib', LIB)
    s = re.sub(r'\(property "Footprint" "((?:[^":]+):)?([^"]+)"', lambda m: f'(property "Footprint" "{LIB}:{m.group(2)}"', s)
    open(f'{OUT}/{LIB}.kicad_sym', 'w').write(s)
    # schematic
    sch = open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_sch').read()
    sch = sch.replace('ajv_baquelita_lib', LIB)
    def refoot(m):
        n = m.group(2)
        return f'(property "Footprint" "{LIB}:{n}"'
    sch = re.sub(r'\(property "Footprint" "((?:[^":]+):)?([^"]+)"', lambda m: refoot(m) if m.group(2) else m.group(0), sch)
    sch = sch.replace('v3.1 Baquelita Simple Cara (90x150 mm, grilla 2.54 mm)', 'v3.2 DIY 2-Layer Toner (75x140 mm, grilla 2.54 mm)')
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


def write_project(w=75.0, l=140.0):
    pro = json.load(open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_pro'))
    ds = pro['board']['design_settings']
    r = ds['rules']
    r.update({'min_clearance': 0.6, 'min_copper_edge_clearance': 1.0, 'min_track_width': 0.8,
              'min_via_diameter': 2.2, 'min_through_hole_diameter': 0.85, 'min_via_annular_width': 0.35,
              'min_hole_clearance': 0.25, 'min_hole_to_hole': 0.5, 'min_text_height': 0.8, 'min_text_thickness': 0.12,
              'min_silk_clearance': 0.0, 'min_microvia_diameter': 0.2, 'min_microvia_drill': 0.1,
              'min_connection': 0.0, 'min_resolved_spokes': 2, 'min_groove_width': 0.0})
    ds['track_widths'] = [0.0, 0.8, 1.2, 1.5]
    ds['via_dimensions'] = [{'diameter': 0.0, 'drill': 0.0}, {'diameter': 2.2, 'drill': 0.9}]
    ds['defaults']['zones'] = {'min_clearance': 0.6}
    ds['rule_severities']['silk_over_copper'] = 'ignore'
    ds['rule_severities']['silk_edge_clearance'] = 'ignore'
    ds['rule_severities']['silk_overlap'] = 'ignore'
    ds['rule_severities']['lib_footprint_issues'] = 'ignore'
    ds['rule_severities']['lib_footprint_mismatch'] = 'ignore'
    ds['rule_severities']['solder_mask_bridge'] = 'ignore'
    ds['rule_severities']['courtyards_overlap'] = 'error'
    sig = {'name': 'Default', 'clearance': 0.6, 'track_width': 0.8, 'via_diameter': 2.2, 'via_drill': 0.9,
           'diff_pair_gap': 0.25, 'diff_pair_via_gap': 0.25, 'diff_pair_width': 0.2, 'microvia_diameter': 0.3,
           'microvia_drill': 0.1, 'pcb_color': 'rgba(0, 0, 0, 0.000)', 'priority': 2147483647, 'schematic_color': 'rgba(0, 0, 0, 0.000)', 'wire_width': 6, 'bus_width': 12, 'line_style': 0}
    def nc(name, w, prio):
        d = dict(sig); d.update({'name': name, 'track_width': w, 'priority': prio}); return d
    pro['net_settings'] = {'classes': [sig, nc('Logic_Power_Motor', 1.2, 1), nc('HighCurrent_Gnd', 1.5, 0)],
        'meta': {'version': 4},
        'netclass_assignments': None,
        'netclass_patterns': [
            {'netclass': 'HighCurrent_Gnd', 'pattern': p} for p in ('/VBAT_RAW', '/VBAT_SW', '/VM', '/VIN_BUCK', '/PGND', '/SW_GND')] + [
            {'netclass': 'Logic_Power_Motor', 'pattern': p} for p in ('+3V3', '+5V', '/MOT_AO1', '/MOT_AO2', '/MOT_BO1', '/MOT_BO2')]}
    json.dump(pro, open(f'{OUT}/{NAME}.kicad_pro', 'w'), indent=2)


DRU = '''(version 1)
# AJV-PiZero v3.2 DIY 2-layer (toner transfer + FeCl3, soldered wire-vias)
(rule "via_min_2.2mm"
  (constraint via_diameter (min 2.2mm))
  (condition "A.Type == 'Via'"))
(rule "via_min_drill_0.9mm"
  (constraint hole_size (min 0.9mm))
  (condition "A.Type == 'Via'"))
(rule "pad_gap_0.55mm"
  (constraint clearance (min 0.55mm))
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Parent != B.Parent"))
(rule "copper_edge_1.0mm"
  (constraint edge_clearance (min 1.0mm)))
(rule "power_track_1.5mm"
  (constraint track_width (min 1.5mm))
  (condition "A.NetName == '/VBAT_RAW' || A.NetName == '/VBAT_SW' || A.NetName == '/VM' || A.NetName == '/VIN_BUCK' || A.NetName == '/PGND' || A.NetName == '/SW_GND'"))
(rule "logic_power_motor_1.2mm"
  (constraint track_width (min 1.2mm))
  (condition "A.NetName == '+3V3' || A.NetName == '+5V' || A.NetName == '/MOT_AO1' || A.NetName == '/MOT_AO2' || A.NetName == '/MOT_BO1' || A.NetName == '/MOT_BO2'"))
(rule "signal_track_0.8mm"
  (constraint track_width (min 0.8mm)))
# Component pads exit ONLY on B.Cu: no F.Cu track may touch a pad
(rule "no_front_track_on_pad"
  (layer "F.Cu")
  (constraint disallow track)
  (condition "A.Type == 'Track' && B.Type == 'Pad' && A.Layer == 'F.Cu'"))
'''

if __name__ == '__main__':
    write_all(); write_project()
    open(f'{OUT}/{NAME}.kicad_dru', 'w').write(DRU)
    print('lib+sch+pro+dru written')
