"""audit_norms_diy2l.py [root]  (read-only)
Checks the DIY 2-layer board against the toner-transfer + FeCl3 norms. Prints [PASS]/[FAIL] lines with observed values."""
import os, sys, re, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbparse as PP
import sexp

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
R = PP.Report()
chk = R.chk


def main():
    pro = json.load(open(f'{ROOT}/{PP.NAME}.kicad_pro'))
    rules = pro['board']['design_settings']['rules']
    chk(rules['min_clearance'] >= 0.6, 'project min_clearance >= 0.6', rules['min_clearance'])
    chk(rules['min_copper_edge_clearance'] >= 1.0, 'project copper-edge clearance >= 1.0', rules['min_copper_edge_clearance'])
    chk(rules['min_track_width'] >= 0.8, 'project min track width >= 0.8', rules['min_track_width'])
    chk(rules['min_via_diameter'] >= 2.2, 'project min via diameter >= 2.2', rules['min_via_diameter'])
    dru = open(f'{ROOT}/{PP.NAME}.kicad_dru').read()
    for key in ('via_min_2.2mm', 'via_min_drill_0.9mm', 'pad_gap_0.55mm', 'copper_edge_1.0mm', 'power_track_1.5mm', 'logic_power_motor_1.2mm', 'no_front_track_on_pad'):
        chk(f'(rule "{key}"' in dru, f'custom DRC rule present: {key}', key in dru)
    b = PP.Board(ROOT)
    x0, x1, y0, y1 = b.bbox
    W, L = x1 - x0, y1 - y0
    chk(W <= 75.0 + 1e-6 and L <= 140.0 + 1e-6, 'outline <= 75.0 x 140.0 mm (Edge.Cuts centerline)', f'{W:.3f} x {L:.3f}')
    # tracks
    bad = [(s['net'], s['w']) for s in b.segs if s['w'] + 1e-6 < PP.min_width(s['net'])]
    chk(not bad, 'every track >= class minimum (0.8 signal / 1.2 logic-power-motor / 1.5 high-current)', f'{len(b.segs)} tracks, violations={len(bad)} {bad[:3]}')
    ws = sorted(set(s['w'] for s in b.segs)); chk(True, 'track widths used (mm)', ws)
    # vias
    vb = [v for v in b.vias if v['size'] < 2.2 - 1e-6 or v['drill'] < 0.9 - 1e-6]
    chk(not vb and b.vias, 'every wire-via pad >= 2.2 mm and drill >= 0.9 mm', f'{len(b.vias)} vias, violations={len(vb)}')
    # mounting holes
    holes = [f for r, f in b.fps.items() if 'MountingHole' in f['name']]
    near = [h for h in holes if min(h['x'] - x0, x1 - h['x']) < 8 and min(h['y'] - y0, y1 - h['y']) < 8]
    chk(len(holes) == 4 and len(near) == 4, '4x M3 holes (3.2 mm) near the corners (< 8 mm from two edges)',
        [(round(h['x'] - x0, 1), round(h['y'] - y0, 1)) for h in holes])
    # pads
    modsub = ('DOIT', 'TB6612', 'MPU6050', 'MP1584', 'RPi', 'PinHeader')
    perr = []; notes = []
    for p in b.pads:
        if p['type'] != 'thru_hole': continue
        n = p['fp'].split(':')[-1]; w, h = sorted((p['w'], p['h'])); d = p['drill']
        if any(s in n for s in modsub):
            ok = d >= 1.0 - 1e-6 and w >= 1.8 - 1e-6 and (h >= 2.2 - 1e-6 or p['shape'] == 'circle')
            if p['shape'] == 'circle' and h < 2.2 - 1e-6: notes.append(p['ref'])
        elif 'Terminal' in n: ok = d >= 1.25 and w >= 2.6
        elif 'DO-201' in n or 'Fuse' in n: ok = d >= 1.2 and w >= 2.8
        elif any(s in n for s in ('R_Axial', 'AJV_C_', 'AJV_CP_', 'LED')): ok = d >= 0.85 and h >= 2.0
        elif 'NetTie' in n: ok = d >= 1.0 and w >= 1.8
        else: ok = True
        if not ok: perr.append((p['ref'], p['pin'], p['w'], p['h'], d))
    chk(not perr, 'hand-drill rules: drill/pad sizes per footprint family', f'violations={len(perr)} {perr[:4]}; round-pad exception (2-D 2.54 grid / isolated corners): {sorted(set(notes))}')
    # B.Cu-only pad exits (KiCad normalises every THT pad to *.Cu, so F.Cu annular rings always exist as isolated lands;
    # the norm is enforced as: no F.Cu track touches a component pad and the F.Cu DGND pour does not connect to pads)
    fz = [z for z in b.zones if z['net'] == '/DGND' and 'F.Cu' in z['layers']]
    nopad = bool(fz) and '(connect_pads no' in sexp.dumps(fz[0]['raw'])
    chk(nopad and any(p['type'] == 'thru_hole' for p in b.pads), 'F.Cu DGND pour uses connect_pads=no (F.Cu pad rings stay isolated lands, all pad exits are on B.Cu)', nopad)
    # F.Cu tracks on pads
    land = [(s['net'], p['ref'], p['pin']) for s in b.segs if s['layer'] == 'F.Cu' for p in b.pads if p['type'] == 'thru_hole'
            for e in (s['a'], s['b']) if math.hypot(e[0] - p['x'], e[1] - p['y']) < 0.05]
    chk(not land, '0 F.Cu track endpoints landing on component pads', f'{len(land)}')
    # zones
    for ly in ('B.Cu', 'F.Cu'):
        zs = [z for z in b.zones if z['net'] == '/DGND' and ly in z['layers']]
        ok = bool(zs)
        raw = sexp.dumps(zs[0]['raw']) if zs else ''
        ok = ok and '(clearance 0.6)' in raw and '(thermal_bridge_width 0.55)' in raw
        chk(ok, f'DGND zone on {ly}: clearance 0.6 / thermal spokes 0.55', f'zones={len(zs)}')
    ko = [z for z in b.zones if z['name'].startswith('ANTENNA_KO')]
    chk(len(ko) == 2 and all(set(z['layers']) >= {'F.Cu', 'B.Cu'} for z in ko), 'antenna keepout zones on F.Cu + B.Cu (15 mm from antenna tip)', [z['name'] for z in ko])
    for ref in ('NT1', 'NT2', 'D2', 'C10', 'U1', 'U2', 'U3', 'U4', 'U6', 'J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'F1'):
        pass
    chk(all(r in b.fps for r in ('NT1', 'NT2', 'D2', 'C10')), 'star-ground NetTies NT1/NT2 and D2 + C10 hold-up present', 'ok')
    chk(len(b.vias) <= 35, 'via count <= 35 (spec: "ideally <= 25-35") [ADVISORY target]', len(b.vias))
    print(f'summary: {len(b.pads)} pads, {len(b.segs)} tracks, {len(b.vias)} vias')
    return R.done()


if __name__ == '__main__':
    sys.exit(main())
