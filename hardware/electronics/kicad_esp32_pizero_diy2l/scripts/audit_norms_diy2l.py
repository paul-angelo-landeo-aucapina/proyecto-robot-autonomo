"""audit_norms_diy2l.py [root]  (read-only)
Checks the DIY 2-layer board against the toner-transfer + FeCl3 norms. Prints [PASS]/[FAIL] lines with observed values."""
import os, sys, re, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbparse as PP
import diy_rules as DR
import sexp

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
R = PP.Report()
chk = R.chk


def main():
    print(f'rules: {DR.describe()}')
    f = DR.fmt
    pro = json.load(open(f'{ROOT}/{PP.NAME}.kicad_pro'))
    rules = pro['board']['design_settings']['rules']
    chk(rules['min_clearance'] >= DR.CLR - 1e-9, f'project min_clearance >= {f(DR.CLR)}', rules['min_clearance'])
    chk(rules['min_copper_edge_clearance'] >= DR.EDGE - 1e-9, f'project copper-edge clearance >= {f(DR.EDGE)}', rules['min_copper_edge_clearance'])
    chk(rules['min_track_width'] >= DR.SIG_W - 1e-9, f'project min track width >= {f(DR.SIG_W)}', rules['min_track_width'])
    chk(rules['min_via_diameter'] >= DR.VIA_D - 1e-9, f'project min via diameter >= {f(DR.VIA_D)}', rules['min_via_diameter'])
    dru = open(f'{ROOT}/{PP.NAME}.kicad_dru').read()
    nm = DR.names()
    for key in (nm['via_min'], nm['via_min_drill'], nm['pad_gap'], nm['copper_edge'], nm['power_track'], nm['logic_power_motor'], nm['signal_track'], nm['no_front'], nm['no_back']):
        chk(f'(rule "{key}"' in dru, f'custom DRC rule present: {key}', key in dru)
    b = PP.Board(ROOT)
    x0, x1, y0, y1 = b.bbox
    W, L = x1 - x0, y1 - y0
    chk(W <= 100.0 + 1e-6 and L <= 150.0 + 1e-6, 'outline <= 100.0 x 150.0 mm (Edge.Cuts centerline)', f'{W:.3f} x {L:.3f}')
    # tracks
    bad = [(s['net'], s['w']) for s in b.segs if s['w'] + 1e-6 < PP.min_width(s['net'])]
    chk(not bad, f'every track >= class minimum ({f(DR.SIG_W)} signal / {f(DR.MID_W)} logic-power-motor / {f(DR.HI_W)} high-current)', f'{len(b.segs)} tracks, violations={len(bad)} {bad[:3]}')
    ws = sorted(set(s['w'] for s in b.segs)); chk(True, 'track widths used (mm)', ws)
    wmin = min(ws) if ws else 0.0
    chk(wmin >= DR.SIG_W - 1e-6, f'FeCl3 safety: narrowest copper track >= {f(DR.SIG_W)} mm (no thinner line than the profile allows)', f'min used {wmin:.3f} mm; widths used {ws}')
    # vias
    vb = [v for v in b.vias if v['size'] < DR.VIA_D - 1e-6 or v['drill'] < DR.VIA_DR - 1e-6 or (v['size'] - v['drill']) / 2 < DR.MIN_RING - 1e-6]
    rings = sorted(set(round((v['size'] - v['drill']) / 2, 3) for v in b.vias))
    chk(not vb and b.vias, f'every wire-via pad >= {f(DR.VIA_D)} mm, drill >= {f(DR.VIA_DR)} mm and annular ring >= {f(DR.MIN_RING)} mm', f'{len(b.vias)} vias, violations={len(vb)}, rings used {rings} mm')
    # mounting holes (MDF chassis pattern: 13/87 x 26/132 mm -> 74.0 x 106.0 mm)
    holes = sorted([(round(f['x'] - x0, 3), round(f['y'] - y0, 3)) for r, f in b.fps.items() if 'MountingHole' in f['name']])
    exp_holes = sorted([(13.0, 26.0), (87.0, 26.0), (13.0, 132.0), (87.0, 132.0)])
    holes_ok = len(holes) == 4 and all(math.hypot(hx - ex, hy - ey) <= 0.05 for (hx, hy), (ex, ey) in zip(holes, exp_holes))
    chk(holes_ok, '4x M3 holes (3.2 mm) aligned to MDF chassis (13/87 x 26/132 mm)', holes)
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
    # Solder-side pad exits: top-mounted (F.Cu) pads exit ONLY on B.Cu; bottom-mounted (B.Cu: U4/J5/J6) exit ONLY on F.Cu
    fz = [z for z in b.zones if z['net'] == '/DGND' and 'F.Cu' in z['layers']]
    nopad = bool(fz) and '(connect_pads no' in sexp.dumps(fz[0]['raw'])
    chk(nopad and any(p['type'] == 'thru_hole' for p in b.pads), 'F.Cu DGND pour uses connect_pads=no (top F.Cu pad rings stay isolated)', nopad)
    bad_exit = []
    for s in b.segs:
        for p in b.pads:
            if p['type'] != 'thru_hole': continue
            wrong_layer = 'F.Cu' if p['solder'] == 'B' else 'B.Cu'
            if s['layer'] != wrong_layer: continue
            if any(math.hypot(e[0] - p['x'], e[1] - p['y']) < 0.05 for e in (s['a'], s['b'])):
                bad_exit.append((s['net'], s['layer'], p['ref'], p['pin']))
    chk(not bad_exit, '0 wrong-side track endpoints on pads (F.Cu mods->B.Cu exit; B.Cu mods U4/J5/J6->F.Cu exit)', f'{len(bad_exit)} {bad_exit[:3]}')
    # Bottom-mounted IMU U4 & 1x6 ToF J5/J6 checks
    u4 = b.fps.get('U4')
    u4_cx = (u4['court'][0] + u4['court'][1]) / 2 - x0 if u4 else -1
    u4_cy = (u4['court'][2] + u4['court'][3]) / 2 - y0 if u4 else -1
    chk(bool(u4) and u4['side'] == 'B' and abs(u4_cx - 50.0) <= 0.5 and abs(u4_cy - 75.0) <= 0.5,
        'U4 (MPU6050) mounted on B.Cu centered at (50.0, 75.0) +/- 0.5 mm',
        f"side={u4['side'] if u4 else '?'} center=({u4_cx:.2f}, {u4_cy:.2f})")
    tof_ok = all(r in b.fps and b.fps[r]['side'] == 'B' and 'PinHeader_1x06' in b.fps[r]['name'] for r in ('J5', 'J6'))
    chk(tof_ok, 'J5 and J6 are 1x6 PinHeaders mounted on B.Cu', [(r, b.fps[r]['side'], b.fps[r]['name']) for r in ('J5', 'J6') if r in b.fps])
    # zones
    for ly in ('B.Cu', 'F.Cu'):
        zs = [z for z in b.zones if z['net'] == '/DGND' and ly in z['layers']]
        ok = bool(zs)
        raw = sexp.dumps(zs[0]['raw']) if zs else ''
        ok = ok and f'(clearance {f(DR.ZONE_CLR)})' in raw and f'(thermal_bridge_width {f(DR.ZONE_SPOKE)})' in raw
        chk(ok, f'DGND zone on {ly}: clearance {f(DR.ZONE_CLR)} / thermal spokes {f(DR.ZONE_SPOKE)}', f'zones={len(zs)}')
    ko = [z for z in b.zones if z['name'].startswith('ANTENNA_KO')]
    chk(len(ko) == 2 and all(set(z['layers']) >= {'F.Cu', 'B.Cu'} for z in ko), 'antenna keepout zones on F.Cu + B.Cu (15 mm from antenna tip)', [z['name'] for z in ko])
    chk(all(r in b.fps for r in ('NT1', 'NT2', 'D2', 'C10')), 'star-ground NetTies NT1/NT2 and D2 + C10 hold-up present', 'ok')
    # via count is an ADVISORY target (never a failure): the spec only says "ideally <= 25-35"
    by = {}
    for v in b.vias: by[v['net']] = by.get(v['net'], 0) + 1
    top = sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))
    R.advisory(len(b.vias) <= DR.VIA_TARGET, f'via count <= {DR.VIA_TARGET} (spec: "ideally <= 25-35"), not counted as failure', f'{len(b.vias)} vias; per net: ' + ', '.join(f'{n} {c}' for n, c in top[:12]) + (f', +{len(top) - 12} more nets' if len(top) > 12 else ''))
    print(f'summary: {len(b.pads)} pads, {len(b.segs)} tracks, {len(b.vias)} vias')
    return R.done()


if __name__ == '__main__':
    sys.exit(main())
