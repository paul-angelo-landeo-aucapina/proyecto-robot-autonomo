"""Pure-Python KiCad PCB reader shared by audit_norms_diy2l.py / check_geometry_diy2l.py (no pcbnew)."""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp
from sexp import find, find1
from diy_rules import HI, MID, min_width  # noqa: F401  (single source of truth; re-exported for the audits)

NAME = 'ajv_esp32_pizero_diy2l'
MODULES = {'U1', 'U2', 'U3', 'U4', 'U6'}


def rot(x, y, a):
    a = int(round(a)) % 360
    return {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[a]


def court_bbox(fp):
    xs, ys = [], []
    for g in fp:
        if isinstance(g, list) and g and g[0] in ('fp_rect', 'fp_line', 'fp_poly', 'fp_circle'):
            ly = find1(g, 'layer')
            if ly and ly[1] in ('F.CrtYd', 'B.CrtYd'):
                for k in ('start', 'end', 'center'):
                    s = find1(g, k)
                    if s: xs.append(float(s[1])); ys.append(float(s[2]))
                p = find1(g, 'pts')
                if p:
                    for xy in find(p, 'xy'): xs.append(float(xy[1])); ys.append(float(xy[2]))
    if not xs:
        for p in find(fp, 'pad'):
            a = find1(p, 'at'); s = find1(p, 'size')
            xs += [float(a[1]) - float(s[1]) / 2 - .5, float(a[1]) + float(s[1]) / 2 + .5]
            ys += [float(a[2]) - float(s[2]) / 2 - .5, float(a[2]) + float(s[2]) / 2 + .5]
    return min(xs), max(xs), min(ys), max(ys)


class Board:
    def __init__(self, root):
        self.root = root
        self.t = sexp.parse(open(f'{root}/{NAME}.kicad_pcb').read())
        self.fps, self.pads, self.segs, self.vias, self.zones = {}, [], [], [], []
        for fp in find(self.t, 'footprint'):
            at = find1(fp, 'at'); fx, fy = float(at[1]), float(at[2]); a = int(float(at[3])) if len(at) > 3 else 0
            fp_ly = find1(fp, 'layer')
            side = 'B' if (fp_ly and str(fp_ly[1]) == 'B.Cu') else 'F'
            solder = 'F' if side == 'B' else 'B'
            ref = [p for p in find(fp, 'property') if p[1] == 'Reference'][0][2]
            bb = court_bbox(fp)
            pts = [rot(x, y, a) for x in bb[:2] for y in bb[2:]]
            court = (fx + min(p[0] for p in pts), fx + max(p[0] for p in pts), fy + min(p[1] for p in pts), fy + max(p[1] for p in pts))
            self.fps[ref] = {'name': fp[1], 'x': fx, 'y': fy, 'rot': a, 'court': court, 'side': side}
            for p in find(fp, 'pad'):
                pa = find1(p, 'at'); sz = find1(p, 'size'); dr = find1(p, 'drill')
                dx, dy = rot(float(pa[1]), float(pa[2]), a)
                w, h = float(sz[1]), float(sz[2])
                ww, hh = (w, h) if a in (0, 180) else (h, w)
                lay = find1(p, 'layers')[1:]
                self.pads.append({'ref': ref, 'pin': p[1], 'type': p[2], 'shape': p[3], 'x': fx + dx, 'y': fy + dy,
                                  'w': w, 'h': h, 'ww': ww, 'hh': hh, 'drill': float(dr[1]) if dr and len(dr) > 1 else 0.0,
                                  'layers': [str(x) for x in lay], 'net': (find1(p, 'net') or ['', ''])[1], 'fp': fp[1],
                                  'side': side, 'solder': solder})
        for s in find(self.t, 'segment'):
            st = find1(s, 'start'); en = find1(s, 'end')
            self.segs.append({'a': (float(st[1]), float(st[2])), 'b': (float(en[1]), float(en[2])), 'w': float(find1(s, 'width')[1]),
                              'layer': find1(s, 'layer')[1], 'net': find1(s, 'net')[1]})
        for v in find(self.t, 'via'):
            at = find1(v, 'at')
            self.vias.append({'x': float(at[1]), 'y': float(at[2]), 'size': float(find1(v, 'size')[1]), 'drill': float(find1(v, 'drill')[1]),
                              'net': find1(v, 'net')[1]})
        for z in find(self.t, 'zone'):
            net = find1(z, 'net'); ly = find1(z, 'layer') or find1(z, 'layers')
            poly = find1(z, 'polygon'); pts = [(float(p[1]), float(p[2])) for p in find(find1(poly, 'pts'), 'xy')] if poly else []
            nm = find1(z, 'name')
            self.zones.append({'net': net[1] if net else '', 'layers': [str(x) for x in ly[1:]] if ly else [], 'name': nm[1] if nm else '',
                               'pts': pts, 'raw': z})
        xs, ys = [], []
        for g in self.t:
            if isinstance(g, list) and g and g[0] in ('gr_line', 'gr_arc'):
                if find1(g, 'layer')[1] == 'Edge.Cuts':
                    for k in ('start', 'end', 'mid'):
                        s = find1(g, k)
                        if s: xs.append(float(s[1])); ys.append(float(s[2]))
        self.bbox = (min(xs), max(xs), min(ys), max(ys))


def seg_dist_point(a, b, p):
    vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy
    if L2 == 0: return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))


def _ccw(a, b, c): return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])


def seg_seg_dist(a, b, c, d):
    if (_ccw(a, c, d) * _ccw(b, c, d) < 0) and (_ccw(a, b, c) * _ccw(a, b, d) < 0): return 0.0
    return min(seg_dist_point(a, b, c), seg_dist_point(a, b, d), seg_dist_point(c, d, a), seg_dist_point(c, d, b))


def rect_dist_point(r, p):
    dx = max(r[0] - p[0], 0, p[0] - r[1]); dy = max(r[2] - p[1], 0, p[1] - r[3])
    return math.hypot(dx, dy)


def seg_rect_dist(a, b, r):
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.1))
    return min(rect_dist_point(r, (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))


class Report:
    def __init__(self): self.res = []

    def chk(self, ok, name, obs):
        self.res.append(bool(ok)); print(f"[{'PASS' if ok else 'FAIL'}] {name}: {obs}")

    def advisory(self, ok, name, obs):
        """informational line, printed as [ADVISORY] (met) / [ADVISORY-NOT-MET]; never counted as a failure"""
        print(f"[{'ADVISORY' if ok else 'ADVISORY-NOT-MET'}] {name}: {obs}")

    def done(self):
        f = self.res.count(False)
        print(f'{len(self.res)} checks, {f} failures (ADVISORY lines are not counted)')
        return 1 if f else 0
