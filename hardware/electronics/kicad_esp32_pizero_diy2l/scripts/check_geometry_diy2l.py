"""check_geometry_diy2l.py [root]  (read-only) geometry / exposure / clearance checks for the DIY 2-layer board."""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbparse as PP
import diy_rules as DR

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
R = PP.Report()
chk = R.chk
TOL = 1e-3


def housings(b):
    """soldered plastic housings: R/C/D/J/NT/F courtyards, module+ToF header strips (+1.27), U4 body, M2.5 collars (r 2.5)"""
    rects, circles = [], []
    strip_refs = PP.MODULES | {'J5', 'J6'}
    for ref, f in b.fps.items():
        if ref.startswith('H'): continue
        if ref not in strip_refs:
            rects.append((ref, f['court']))
    for ref in strip_refs:
        pts = [(p['x'], p['y']) for p in b.pads if p['ref'] == ref and p['type'] == 'thru_hole']
        xs = sorted(set(round(p[0], 2) for p in pts)); ys = sorted(set(round(p[1], 2) for p in pts))
        byx = {x: sorted(p[1] for p in pts if abs(p[0] - x) < 0.01) for x in xs}
        byy = {y: sorted(p[0] for p in pts if abs(p[1] - y) < 0.01) for y in ys}
        alongy = sum(len(v) for v in byx.values() if len(v) > 1) >= sum(len(v) for v in byy.values() if len(v) > 1)
        rows = byx if alongy else byy
        for k, vals in rows.items():
            grp = [vals[0]]
            for v in vals[1:] + [None]:
                if v is None or v - grp[-1] > 3.0:
                    lo, hi = grp[0] - 1.27, grp[-1] + 1.27
                    rects.append((ref, (k - 1.27, k + 1.27, lo, hi) if alongy else (lo, hi, k - 1.27, k + 1.27)))
                    grp = [v] if v is not None else []
                else: grp.append(v)
        for p in b.pads:
            if p['ref'] == ref and p['type'] == 'np_thru_hole': circles.append((ref, p['x'], p['y'], 2.5))
    return rects, circles


def main():
    print(f'rules: {DR.describe()}')
    f = DR.fmt
    b = PP.Board(ROOT)
    x0, x1, y0, y1 = b.bbox
    # (a) angles
    badang = 0
    for s in b.segs:
        dx, dy = s['b'][0] - s['a'][0], s['b'][1] - s['a'][1]
        if math.hypot(dx, dy) < 1e-9: continue
        a = abs(math.degrees(math.atan2(dy, dx))) % 45
        if min(a, 45 - a) > 0.06: badang += 1
    chk(badang == 0, 'bad_angle == 0 (all segments 0/45/90 deg)', f'{badang} of {len(b.segs)}')
    # (b) no acute turns
    acute = 0
    ends = {}
    for i, s in enumerate(b.segs):
        for e in (s['a'], s['b']): ends.setdefault((s['net'], s['layer'], round(e[0], 2), round(e[1], 2)), []).append(i)
    for key, idx in ends.items():
        if len(idx) != 2: continue
        s, t = b.segs[idx[0]], b.segs[idx[1]]
        p = (key[2], key[3])
        def vec(q):
            o = q['b'] if math.hypot(q['a'][0] - p[0], q['a'][1] - p[1]) < 0.01 else q['a']
            return (o[0] - p[0], o[1] - p[1])
        v1, v2 = vec(s), vec(t)
        n1, n2 = math.hypot(*v1), math.hypot(*v2)
        if n1 < 1e-9 or n2 < 1e-9: continue
        ang = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))))   # 180 = straight
        if ang < 89.5: acute += 1
    chk(acute == 0, 'no acute corners (every bend between same-net segments has interior angle >= 90 deg)', acute)
    # (c) via count: ADVISORY only (printed, never counted as a failure)
    R.advisory(len(b.vias) <= DR.VIA_TARGET, f'via count <= {DR.VIA_TARGET} [spec: ideally 25-35], not counted as failure', len(b.vias))
    # (d) via exposure
    rects, circles = housings(b)
    worst = (1e9, None)
    nbad = 0
    for i, v in enumerate(b.vias):
        d = min([PP.rect_dist_point(r[1], (v['x'], v['y'])) for r in rects] + [math.hypot(v['x'] - c[1], v['y'] - c[2]) - c[3] for c in circles])
        if d < worst[0]: worst = (d, (round(v['x'] - x0, 1), round(v['y'] - y0, 1)))
        if d < DR.VIA_HOUSE - TOL: nbad += 1
    chk(nbad == 0, f'every wire-via centre >= {f(DR.VIA_HOUSE)} mm outside soldered housings (R/C/D/J/NT/F courtyards, header strips, M2.5 collars)', f'violations={nbad}, min distance {worst[0]:.2f} mm at {worst[1]}')
    # (e) edge clearance
    eb = [s for s in b.segs if min(s['a'][0] - x0, x1 - s['a'][0], s['a'][1] - y0, y1 - s['a'][1], s['b'][0] - x0, x1 - s['b'][0], s['b'][1] - y0, y1 - s['b'][1]) < DR.EDGE + s['w'] / 2 - TOL]
    vb = [v for v in b.vias if min(v['x'] - x0, x1 - v['x'], v['y'] - y0, y1 - v['y']) < DR.EDGE + v['size'] / 2 - TOL]
    chk(not eb and not vb, f'copper >= {f(DR.EDGE)} mm from Edge.Cuts (tracks and via pads)', f'tracks={len(eb)} vias={len(vb)}')
    # (f) antenna keepout
    ko = [z for z in b.zones if z['name'].startswith('ANTENNA_KO')]
    inside = 0
    for z in ko:
        xs = [p[0] for p in z['pts']]; ys = [p[1] for p in z['pts']]; r = (min(xs), max(xs), min(ys), max(ys))
        for s in b.segs:
            if PP.seg_rect_dist(s['a'], s['b'], r) < s['w'] / 2 - TOL: inside += 1
        for v in b.vias:
            if PP.rect_dist_point(r, (v['x'], v['y'])) < v['size'] / 2 - TOL: inside += 1
    chk(len(ko) == 2 and inside == 0, '0 tracks/vias inside the 15 mm antenna keepout (F.Cu + B.Cu)', f'zones={len(ko)} intrusions={inside}')
    # (g) UART
    ln = {}
    for s in b.segs: ln[s['net']] = ln.get(s['net'], 0) + math.hypot(s['b'][0] - s['a'][0], s['b'][1] - s['a'][1])
    c1 = ln.get('/ESP_UART2_TX', 0) + ln.get('/PI_UART_RX', 0); c2 = ln.get('/ESP_UART2_RX', 0) + ln.get('/PI_UART_TX', 0)
    chk(c1 <= 45 and c2 <= 45, 'UART chains routed length <= 45 mm (ESP TX->R9->Pi RX, Pi TX->R8->ESP RX)', f'{c1:.1f} mm and {c2:.1f} mm')
    # (h) different-net clearance
    items = [('s', s) for s in b.segs]
    viol = 0; mind = 1e9
    segs = b.segs
    for i in range(len(segs)):
        si = segs[i]
        for j in range(i + 1, len(segs)):
            sj = segs[j]
            if si['net'] == sj['net'] or si['layer'] != sj['layer']: continue
            if max(min(si['a'][0], si['b'][0]), min(sj['a'][0], sj['b'][0])) - min(max(si['a'][0], si['b'][0]), max(sj['a'][0], sj['b'][0])) > 3: continue
            d = PP.seg_seg_dist(si['a'], si['b'], sj['a'], sj['b']) - si['w'] / 2 - sj['w'] / 2
            mind = min(mind, d)
            if d < DR.CLR - 0.01: viol += 1
    for v in b.vias:
        for s in segs:
            if s['net'] == v['net']: continue
            d = PP.seg_dist_point(s['a'], s['b'], (v['x'], v['y'])) - s['w'] / 2 - v['size'] / 2
            mind = min(mind, d)
            if d < DR.CLR - 0.01: viol += 1
        for p in b.pads:
            if p['net'] == v['net'] or p['type'] != 'thru_hole': continue
            d = PP.rect_dist_point((p['x'] - p['ww'] / 2, p['x'] + p['ww'] / 2, p['y'] - p['hh'] / 2, p['y'] + p['hh'] / 2), (v['x'], v['y'])) - v['size'] / 2
            if d < DR.CLR - 0.01: viol += 1
    for s in segs:
        for p in b.pads:
            if p['net'] == s['net'] or p['type'] != 'thru_hole': continue
            d = PP.seg_rect_dist(s['a'], s['b'], (p['x'] - p['ww'] / 2, p['x'] + p['ww'] / 2, p['y'] - p['hh'] / 2, p['y'] + p['hh'] / 2)) - s['w'] / 2
            if d < DR.CLR - 0.01: viol += 1
    chk(viol == 0, f'different-net copper clearance >= {f(DR.CLR)} mm (track/track, via/track, via/pad, track/pad)', f'violations={viol}, min track-track gap {mind:.3f} mm')
    chk(mind >= DR.GAP_FECL3_MIN - 1e-6, f'FeCl3 safety: real minimum copper-to-copper gap (track/track, via/track) >= {f(DR.GAP_FECL3_MIN)} mm', f'min gap {mind:.3f} mm')
    # (i) no dangling F.Cu ends (may end on via, same-net F.Cu track, or F.Cu-soldered B.Cu-mounted pad)
    dang = 0
    for s in segs:
        if s['layer'] != 'F.Cu': continue
        for e in (s['a'], s['b']):
            ok = any(math.hypot(e[0] - v['x'], e[1] - v['y']) < 0.05 for v in b.vias if v['net'] == s['net'])
            ok = ok or any(p['solder'] == 'F' and p['net'] == s['net'] and math.hypot(e[0] - p['x'], e[1] - p['y']) < 0.05 for p in b.pads if p['type'] == 'thru_hole')
            ok = ok or any(t is not s and t['layer'] == 'F.Cu' and t['net'] == s['net'] and PP.seg_dist_point(t['a'], t['b'], e) < 0.05 for t in segs)
            if not ok: dang += 1
    chk(dang == 0, 'no dangling F.Cu segment ends (via, same-net F.Cu copper, or B.Cu-mounted pad)', dang)
    # (j) solder-access on F.Cu for bottom-mounted parts (no F.Cu courtyard overlapping U4/J5/J6 pads, >= 3 mm clear of U1/U6)
    f_fps = [r for r, f in b.fps.items() if f['side'] == 'F' and not r.startswith('H')]
    blocked_pads = []
    min_mod_d = 1e9
    for p in b.pads:
        if p['solder'] != 'F' or p['type'] != 'thru_hole': continue
        for r in f_fps:
            c = b.fps[r]['court']
            if c[0] - 0.5 < p['x'] < c[1] + 0.5 and c[2] - 0.5 < p['y'] < c[3] + 0.5:
                blocked_pads.append((p['ref'], p['pin'], r))
            if r in ('U1', 'U6'):
                min_mod_d = min(min_mod_d, PP.rect_dist_point(c, (p['x'], p['y'])))
    chk(not blocked_pads and min_mod_d >= 3.0 - TOL, 'F.Cu solder access for B.Cu components (U4/J5/J6 clear of top courtyards and >= 3 mm from U1/U6)',
        f'blocked={blocked_pads} min_dist_U1_U6={min_mod_d:.2f} mm')
    fl = sum(math.hypot(s['b'][0] - s['a'][0], s['b'][1] - s['a'][1]) for s in segs if s['layer'] == 'F.Cu')
    bl = sum(math.hypot(s['b'][0] - s['a'][0], s['b'][1] - s['a'][1]) for s in segs if s['layer'] == 'B.Cu')
    print(f'summary: tracks={len(segs)} vias={len(b.vias)} F.Cu length={fl:.0f} mm B.Cu length={bl:.0f} mm')
    return R.done()


if __name__ == '__main__':
    sys.exit(main())
