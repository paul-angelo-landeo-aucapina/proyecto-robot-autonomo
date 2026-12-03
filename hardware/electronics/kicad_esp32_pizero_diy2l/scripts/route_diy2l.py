"""Deterministic grid router (C A* core) for the 2-layer DIY board. Pads exit on B.Cu only; F.Cu = jumpers between wire-vias."""
import os, sys, math, time, random, ctypes, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp
from sexp import Sym, find, find1
import place_pcb as P
from gen_lib import OUT, NAME

G = 0.254
X0, Y0, W, L = P.X0, P.Y0, P.W, P.L
NX, NY = int(W / G) + 1, int(L / G) + 1
CLR, EPS = 0.6, 0.02
VIA_D, VIA_DR = 2.2, 0.9
WCLS = [0.8, 1.2, 1.5, 2.2]            # last = via class
HI = {'/VBAT_RAW', '/VBAT_SW', '/VM', '/VIN_BUCK', '/PGND', '/SW_GND'}
MID = {'+3V3', '+5V', '/MOT_AO1', '/MOT_AO2', '/MOT_BO1', '/MOT_BO2'}
F_CU, B_CU = 0, 1
lib = ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_astar.so'))
lib.route.restype = ctypes.c_int
u8p = ctypes.POINTER(ctypes.c_uint8)


def net_width(n):
    return 1.5 if n in HI else (1.2 if n in MID else 0.8)


def wcls(w):
    return WCLS.index(w)


def rotp(x, y, a):
    return P.rot(x, y, a)


def parse_board(path):
    t = sexp.parse(open(path).read())
    pads, courts, holes, houses, npth = [], [], [], [], []
    for fp in find(t, 'footprint'):
        name = fp[1]
        at = find1(fp, 'at'); fx, fy = float(at[1]), float(at[2]); a = int(float(at[3])) if len(at) > 3 else 0
        ref = [p for p in find(fp, 'property') if p[1] == 'Reference'][0][2]
        if 'MountingHole' in name:
            holes.append((fx, fy)); continue
        bb = P.court_bbox(fp)
        r = P.rect_after(bb, a)
        courts.append((ref, fx + r[0], fx + r[1], fy + r[2], fy + r[3]))
        modpts = []
        for p in find(fp, 'pad'):
            if p[2] == 'np_thru_hole':
                pa = find1(p, 'at'); dx, dy = rotp(float(pa[1]), float(pa[2]), a)
                houses.append(('circle', fx + dx, fy + dy, 2.5)); npth.append((fx + dx, fy + dy, float(find1(p, 'size')[1]) / 2)); continue
            if p[2] != 'thru_hole': continue
            if ref in MODS_:
                pa = find1(p, 'at'); dx, dy = rotp(float(pa[1]), float(pa[2]), a); modpts.append((fx + dx, fy + dy))
            pa = find1(p, 'at'); sz = find1(p, 'size')
            dx, dy = rotp(float(pa[1]), float(pa[2]), a)
            w, h = float(sz[1]), float(sz[2])
            ww, hh = (w, h) if a in (0, 180) else (h, w)
            net = (find1(p, 'net') or ['', ''])[1]
            pads.append({'ref': ref, 'pin': p[1], 'x': fx + dx, 'y': fy + dy, 'hw': ww / 2, 'hh': hh / 2, 'net': net})
        if ref in MODS_:
            houses += strips(modpts)
        else:
            houses.append(('rect', fx + r[0], fx + r[1], fy + r[2], fy + r[3]))
    parse_board.npth = npth
    return pads, courts, holes, houses


def strips(pts):
    # header strips: group pads in rows (same x or same y), break on spacing > 3 mm; each strip bbox +/-1.27
    out = []
    for axis in (0, 1):
        pass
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
                out.append(('rect', k - 1.27, k + 1.27, lo, hi) if alongy else ('rect', lo, hi, k - 1.27, k + 1.27))
                grp = [v] if v is not None else []
            else:
                grp.append(v)
    return out


MODS_ = {'U1', 'U2', 'U3', 'U4', 'U6'}


class Router:
    def __init__(self, path):
        self.pads, self.courts, self.holes, self.houses = parse_board(path)
        self.nets = {}
        for p in self.pads:
            self.nets.setdefault(p['net'], []).append(p)
        self.names = sorted(self.nets)
        self.nid = {n: i + 1 for i, n in enumerate(self.names)}
        self.ax = X0 + np.arange(NX) * G
        self.ay = Y0 + np.arange(NY) * G
        self.build_static()

    # ---------- raster helpers ----------
    def window(self, x0, x1, y0, y1):
        i0 = max(0, int(math.floor((x0 - X0) / G))); i1 = min(NX - 1, int(math.ceil((x1 - X0) / G)))
        j0 = max(0, int(math.floor((y0 - Y0) / G))); j1 = min(NY - 1, int(math.ceil((y1 - Y0) / G)))
        return i0, i1, j0, j1

    def stamp(self, own, c, layers, dist_fn, bbox, R, net):
        i0, i1, j0, j1 = self.window(bbox[0] - R, bbox[1] + R, bbox[2] - R, bbox[3] + R)
        if i1 < i0 or j1 < j0: return
        xs = self.ax[i0:i1 + 1][None, :]; ys = self.ay[j0:j1 + 1][:, None]
        m = dist_fn(xs, ys) < R
        for l in layers:
            reg = own[c, l, j0:j1 + 1, i0:i1 + 1]
            sub = reg[m]
            if net == -1: reg[m] = -1
            else: reg[m] = np.where((sub == 0) | (sub == net), net, -1)

    @staticmethod
    def d_rect(r):
        x0, x1, y0, y1 = r
        return lambda xs, ys: np.hypot(np.maximum(np.maximum(x0 - xs, xs - x1), 0), np.maximum(np.maximum(y0 - ys, ys - y1), 0))

    @staticmethod
    def d_seg(p, q):
        (px, py), (qx, qy) = p, q
        vx, vy = qx - px, qy - py; L2 = vx * vx + vy * vy
        def f(xs, ys):
            if L2 == 0: return np.hypot(xs - px, ys - py)
            t = np.clip(((xs - px) * vx + (ys - py) * vy) / L2, 0, 1)
            return np.hypot(xs - (px + t * vx), ys - (py + t * vy))
        return f

    def build_static(self):
        own = np.zeros((4, 2, NY, NX), dtype=np.int16)
        # board edge
        for c, w in enumerate(WCLS):
            m = 1.0 + w / 2 + EPS
            ex = (self.ax - X0 < m) | (X0 + W - self.ax < m)
            ey = (self.ay - Y0 < m) | (Y0 + L - self.ay < m)
            own[c, :, :, ex] = -1; own[c, :, ey, :] = -1
        # pads
        for p in self.pads:
            k = self.nid[p['net']]
            r = (p['x'] - p['hw'], p['x'] + p['hw'], p['y'] - p['hh'], p['y'] + p['hh'])
            for c, w in enumerate(WCLS):
                R = CLR + w / 2 + EPS
                self.stamp(own, c, [B_CU], self.d_rect(r), r, R, k)
                self.stamp(own, c, [F_CU], self.d_rect(r), r, R, -1)
        for (hx, hy, hr) in parse_board.npth:
            for c, w in enumerate(WCLS):
                R = hr + 0.6 + w / 2 + EPS
                self.stamp(own, c, [F_CU, B_CU], lambda xs, ys, hx=hx, hy=hy: np.hypot(xs - hx, ys - hy), (hx, hx, hy, hy), R, -1)
        # hole keepouts (r=3) and antenna rects
        for (hx, hy) in self.holes:
            for c, w in enumerate(WCLS):
                R = 3.0 + w / 2 + 0.05
                self.stamp(own, c, [F_CU, B_CU], lambda xs, ys, hx=hx, hy=hy: np.hypot(xs - hx, ys - hy), (hx, hx, hy, hy), R, -1)
        for k_ in P.keepout_rects():
            r = (X0 + k_[0], X0 + k_[1], Y0 + k_[2], Y0 + k_[3])
            for c, w in enumerate(WCLS):
                R = w / 2 + 0.05
                self.stamp(own, c, [F_CU, B_CU], self.d_rect(r), r, R, -1)
        self.own0 = own
        # via placement: >= 1.5 mm outside soldered plastic housings (R/C/D/J/NT/F courtyards, module header strips, M2.5 collars)
        va = np.ones((NY, NX), dtype=bool)
        R = 1.55
        for h in self.houses:
            if h[0] == 'rect':
                x0, x1, y0, y1 = h[1:]
                i0, i1, j0, j1 = self.window(x0 - R, x1 + R, y0 - R, y1 + R)
                xs = self.ax[i0:i1 + 1][None, :]; ys = self.ay[j0:j1 + 1][:, None]
                va[j0:j1 + 1, i0:i1 + 1] &= ~(self.d_rect((x0, x1, y0, y1))(xs, ys) < R)
            else:
                _, cx, cy, rr = h
                i0, i1, j0, j1 = self.window(cx - rr - R, cx + rr + R, cy - rr - R, cy + rr + R)
                xs = self.ax[i0:i1 + 1][None, :]; ys = self.ay[j0:j1 + 1][:, None]
                va[j0:j1 + 1, i0:i1 + 1] &= ~(np.hypot(xs - cx, ys - cy) < rr + R)
        self.viaok0 = va

    # ---------- routing ----------
    def cell(self, x, y):
        return int(round((x - X0) / G)), int(round((y - Y0) / G))

    def stamp_track(self, own, p, q, w, layer, net):
        for c, wc in enumerate(WCLS):
            R = w / 2 + CLR + wc / 2 + EPS
            bb = (min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1]))
            self.stamp(own, c, [layer], self.d_seg(p, q), bb, R, net)

    def stamp_via(self, own, p, net):
        for c, wc in enumerate(WCLS):
            R = VIA_D / 2 + CLR + wc / 2 + EPS
            self.stamp(own, c, [F_CU, B_CU], lambda xs, ys: np.hypot(xs - p[0], ys - p[1]), (p[0], p[0], p[1], p[1]), R, net)

    def connect(self, own, net, tw, start, tree_cells, tbox, via_cost=30.0, bend=1.5, fmult=1.4, max_exp=6_000_000, softown=None, pen=60.0, tgt_mask=None):
        k = self.nid[net]; c = wcls(tw)
        blk = np.empty((2, NY, NX), dtype=np.uint8)
        soft = np.zeros((2, NY, NX), dtype=np.uint8)
        for l in (0, 1):
            hard = ~((self.own0[c, l] == 0) | (self.own0[c, l] == k))
            rt = ~((own[c, l] == 0) | (own[c, l] == k))
            if softown is None:
                blk[l] = hard | rt
            else:
                blk[l] = hard; soft[l] = rt & ~hard
        def okc(a, c3, l): return (a[c3, l] == 0) | (a[c3, l] == k)
        via = self.viaok0 & okc(self.own0, 3, 0) & okc(self.own0, 3, 1)
        if softown is None:
            via = via & okc(own, 3, 0) & okc(own, 3, 1)
        via = via.astype(np.uint8)
        tgt = np.zeros((2, NY, NX), dtype=np.uint8)
        for (l, i, j) in tree_cells: tgt[l, j, i] = 1
        sx, sy = self.cell(*start)
        out = (ctypes.c_int * (3 * 200000))(); 
        n = lib.route(NX, NY, blk.ctypes.data_as(u8p), soft.ctypes.data_as(u8p), ctypes.c_float(pen), via.ctypes.data_as(u8p), tgt.ctypes.data_as(u8p), sx, sy, B_CU,
                      ctypes.c_float(via_cost), ctypes.c_float(bend), ctypes.c_float(fmult),
                      tbox[0], tbox[1], tbox[2], tbox[3], out, 200000, max_exp)
        if n < 0: return None
        return [(out[3 * i], out[3 * i + 1], out[3 * i + 2]) for i in range(n)]

    def path_items(self, path):
        segs, vias = [], []
        i = 0
        pts = path
        run = [pts[0]]
        def flush(run):
            if len(run) < 2: return
            l = run[0][0]
            # merge collinear
            a = run[0]; d0 = None
            start = a
            for b0, b1 in zip(run, run[1:]):
                d = (b1[1] - b0[1], b1[2] - b0[2])
                if d0 is None: d0 = d
                elif d != d0:
                    segs.append((l, (start[1], start[2]), (b0[1], b0[2]))); start = b0; d0 = d
            segs.append((l, (start[1], start[2]), (run[-1][1], run[-1][2])))
        for a, b in zip(pts, pts[1:]):
            if a[0] != b[0]:
                flush(run); run = [b]; vias.append((a[1], a[2]))
            else:
                run.append(b)
        flush(run)
        return segs, vias

    def cells_of_seg(self, l, p, q):
        out = []
        dx = (q[0] > p[0]) - (q[0] < p[0]); dy = (q[1] > p[1]) - (q[1] < p[1])
        x, y = p
        out.append((l, x, y))
        while (x, y) != tuple(q):
            x += dx; y += dy; out.append((l, x, y))
        return out

    def route_all(self, order, tlimit):
        t0 = time.time()
        own = self.own0.copy()
        items = {'seg': [], 'via': []}
        fails = []
        for net in order:
            pads = self.nets[net]
            tw = net_width(net); k = self.nid[net]
            tree_pads = [pads[0]]
            tree = {(B_CU,) + self.cell(pads[0]['x'], pads[0]['y'])}
            rest = pads[1:]
            ok = True
            while rest:
                if time.time() - t0 > tlimit: return own, items, fails + [net], False
                # nearest remaining pad to tree pads
                rest.sort(key=lambda p: min(abs(p['x'] - q['x']) + abs(p['y'] - q['y']) for q in tree_pads))
                p = rest.pop(0)
                cells = list(tree)
                xs = [c[1] for c in cells]; ys = [c[2] for c in cells]
                tbox = (min(xs), max(xs), min(ys), max(ys))
                path = self.connect(own, net, tw, (p['x'], p['y']), cells, tbox)
                if path is None:
                    ok = False; fails.append(net); break
                segs, vias = self.path_items(path)
                for (l, a, b) in segs:
                    self.stamp_track(own, (X0 + a[0] * G, Y0 + a[1] * G), (X0 + b[0] * G, Y0 + b[1] * G), tw, l, k)
                    for cc in self.cells_of_seg(l, a, b): tree.add(cc)
                    items['seg'].append((net, tw, l, (X0 + a[0] * G, Y0 + a[1] * G), (X0 + b[0] * G, Y0 + b[1] * G)))
                for (vx, vy) in vias:
                    self.stamp_via(own, (X0 + vx * G, Y0 + vy * G), k)
                    tree.add((0, vx, vy)); tree.add((1, vx, vy))
                    items['via'].append((net, (X0 + vx * G, Y0 + vy * G)))
                tree_pads.append(p)
                tree.add((B_CU,) + self.cell(p['x'], p['y']))
        return own, items, fails, len(fails) == 0


    # ---------- rip-up & reroute ----------
    def rebuild(self, routed):
        own = self.own0.copy()
        for net, it in routed.items():
            k = self.nid[net]
            for (n, w, l, a, b) in it['seg']: self.stamp_track(own, a, b, w, l, k)
            for (n, p) in it['via']: self.stamp_via(own, p, k)
        return own

    def victims(self, path, tw, routed, net):
        pts = np.array([(X0 + x * G, Y0 + y * G, l) for (l, x, y) in path])
        vpts = [(X0 + b[1] * G, Y0 + b[2] * G) for a, b in zip(path, path[1:]) if a[0] != b[0]]
        M = EPS + 0.06
        vs = set()
        for n2, it in routed.items():
            if n2 == net: continue
            hit = False
            for (n, w2, l2, a, b) in it['seg']:
                sel = pts[pts[:, 2] == l2]
                if len(sel) and (self.d_seg(a, b)(sel[:, 0], sel[:, 1]) < tw / 2 + CLR + w2 / 2 + M).any(): hit = True; break
                for (vx, vy) in vpts:
                    if self.d_seg(a, b)(np.array([vx]), np.array([vy]))[0] < VIA_D / 2 + CLR + w2 / 2 + M: hit = True; break
                if hit: break
            if not hit:
                for (n, p) in it['via']:
                    d = np.hypot(pts[:, 0] - p[0], pts[:, 1] - p[1])
                    if (d < tw / 2 + CLR + VIA_D / 2 + M).any(): hit = True; break
                    if any(math.hypot(vx - p[0], vy - p[1]) < VIA_D + CLR + M for (vx, vy) in vpts): hit = True; break
            if hit: vs.add(n2)
        return vs

    def route_net(self, own, net, routed, softown=None):
        """route all pads of net into routed[net]; returns (ok, soft_path_victims)"""
        pads = self.nets[net]; tw = net_width(net); k = self.nid[net]
        it = {'seg': [], 'via': []}
        tree_pads = [pads[0]]; tree = {(B_CU,) + self.cell(pads[0]['x'], pads[0]['y'])}
        rest = list(pads[1:])
        allv = set(); newown = own
        while rest:
            rest.sort(key=lambda p: min(abs(p['x'] - q['x']) + abs(p['y'] - q['y']) for q in tree_pads))
            p = rest.pop(0)
            cells = list(tree)
            xs = [c[1] for c in cells]; ys = [c[2] for c in cells]
            tbox = (min(xs), max(xs), min(ys), max(ys))
            path = self.connect(newown, net, tw, (p['x'], p['y']), cells, tbox, softown=softown)
            if path is None: return False, None, None
            if softown is not None:
                allv |= self.victims(path, tw, routed, net)
            segs, vias = self.path_items(path)
            for (l, a, b) in segs:
                A = (X0 + a[0] * G, Y0 + a[1] * G); B = (X0 + b[0] * G, Y0 + b[1] * G)
                self.stamp_track(newown, A, B, tw, l, k)
                for cc in self.cells_of_seg(l, a, b): tree.add(cc)
                it['seg'].append((net, tw, l, A, B))
            for (vx, vy) in vias:
                P_ = (X0 + vx * G, Y0 + vy * G)
                self.stamp_via(newown, P_, k); tree.add((0, vx, vy)); tree.add((1, vx, vy))
                it['via'].append((net, P_))
            tree_pads.append(p); tree.add((B_CU,) + self.cell(p['x'], p['y']))
        return True, it, allv

    def negotiate(self, order, tlimit, max_rips=400):
        t0 = time.time()
        routed = {}; own = self.own0.copy()
        queue = list(order); rips = {}; failed = []
        total_rips = 0
        while queue and time.time() - t0 < tlimit:
            net = queue.pop(0)
            tmp = own.copy()
            ok, it, _ = self.route_net(tmp, net, routed)
            if ok:
                routed[net] = it; own = tmp; continue
            if total_rips >= max_rips: failed.append(net); continue
            tmp = own.copy()
            ok, it, vs = self.route_net(tmp, net, routed, softown=True)
            if not ok or not vs:
                failed.append(net); continue
            vs = {v for v in vs if rips.get(v, 0) < 12}
            # recompute: rip victims, then route net hard
            for v in vs:
                routed.pop(v, None); rips[v] = rips.get(v, 0) + 1; total_rips += 1
            own = self.rebuild(routed)
            tmp = own.copy()
            ok, it, _ = self.route_net(tmp, net, routed)
            if ok:
                routed[net] = it; own = tmp
            else:
                failed.append(net)
            queue = list(vs) + queue
        items = {'seg': [], 'via': []}
        for net, it in routed.items():
            items['seg'] += it['seg']; items['via'] += it['via']
        return own, items, failed + queue, routed


    # ---------- PathFinder negotiated congestion ----------
    def pf_connect(self, net, tw, start, cells, tbox, T, Sk, hist, pres, via_cost, bend, fmult, max_exp=6_000_000, hard_foreign=False, tgt_mask=None):
        k = self.nid[net]; c = wcls(tw)
        blk = np.empty((2, NY, NX), dtype=np.uint8); softc = np.zeros((2, NY, NX), dtype=np.float32)
        for l in (0, 1):
            hard = ~((self.own0[c, l] == 0) | (self.own0[c, l] == k))
            foreign = (T[c, l] - Sk[c, l]) > 0
            blk[l] = (hard | foreign) if hard_foreign else hard
            softc[l] = (0 if hard_foreign else foreign * pres) + hist[l]
        via_h = self.viaok0 & ((self.own0[3, 0] == 0) | (self.own0[3, 0] == k)) & ((self.own0[3, 1] == 0) | (self.own0[3, 1] == k))
        vf = ((T[3, 0] - Sk[3, 0]) > 0) | ((T[3, 1] - Sk[3, 1]) > 0)
        if hard_foreign: via_h = via_h & ~vf
        vsoft = (0 if hard_foreign else vf * pres)
        if tgt_mask is not None:
            tgt = tgt_mask
        else:
            tgt = np.zeros((2, NY, NX), dtype=np.uint8)
            for (l, i, j) in cells: tgt[l, j, i] = 1
        sx, sy = self.cell(*start)
        out = (ctypes.c_int * (3 * 200000))()
        n = lib.route(NX, NY, blk.ctypes.data_as(u8p), softc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                      (vsoft * np.ones((NY, NX), dtype=np.float32)).astype(np.float32).ctypes.data_as(ctypes.POINTER(ctypes.c_float)), via_h.astype(np.uint8).ctypes.data_as(u8p),
                      tgt.ctypes.data_as(u8p), sx, sy, B_CU, ctypes.c_float(via_cost), ctypes.c_float(bend), ctypes.c_float(fmult),
                      tbox[0], tbox[1], tbox[2], tbox[3], out, 200000, max_exp)
        if n < 0: return None
        return [(out[3 * i], out[3 * i + 1], out[3 * i + 2]) for i in range(n)]

    def pf_route_net(self, net, T, S, hist, pres, via_cost, bend, fmult):
        pads = self.nets[net]; tw = net_width(net); k = self.nid[net]
        it = {'seg': [], 'via': []}; cells_ = set()
        tree_pads = [pads[0]]; tree = {(B_CU,) + self.cell(pads[0]['x'], pads[0]['y'])}
        rest = list(pads[1:])
        Sk = np.zeros_like(self.own0, dtype=np.int8)
        while rest:
            rest.sort(key=lambda p: min(abs(p['x'] - q['x']) + abs(p['y'] - q['y']) for q in tree_pads))
            p = rest.pop(0)
            cl = list(tree)
            xs = [c[1] for c in cl]; ys = [c[2] for c in cl]
            path = self.pf_connect(net, tw, (p['x'], p['y']), cl, (min(xs), max(xs), min(ys), max(ys)), T, S[net], hist, pres, via_cost, bend, fmult)
            if path is None: return None
            segs, vias = self.path_items(path)
            for (l, a, b) in segs:
                A = (X0 + a[0] * G, Y0 + a[1] * G); B = (X0 + b[0] * G, Y0 + b[1] * G)
                for cc in self.cells_of_seg(l, a, b): tree.add(cc)
                it['seg'].append((net, tw, l, A, B))
            for (vx, vy) in vias:
                tree.add((0, vx, vy)); tree.add((1, vx, vy)); it['via'].append((net, (X0 + vx * G, Y0 + vy * G)))
            tree_pads.append(p); tree.add((B_CU,) + self.cell(p['x'], p['y']))
        return it

    def stamp_net(self, net, it):
        k = self.nid[net]
        a = np.zeros_like(self.own0)
        for (n, w, l, A, B) in it['seg']: self.stamp_track(a, A, B, w, l, 1)
        for (n, P_) in it['via']: self.stamp_via(a, P_, 1)
        return (a != 0).astype(np.int8)

    def centre_mask(self, net, it):
        m = np.zeros((2, NY, NX), dtype=bool); vm = np.zeros((2, NY, NX), dtype=bool)
        for (n, w, l, A, B) in it['seg']:
            a = self.cell(*A); b = self.cell(*B)
            for (ll, x, y) in self.cells_of_seg(l, a, b): m[ll, y, x] = True
        for (n, P_) in it['via']:
            x, y = self.cell(*P_); vm[:, y, x] = True
        return m, vm

    def pathfinder(self, order, tlimit, via_cost=12.0, bend=1.5, fmult=1.15, verbose=True):
        t0 = time.time()
        T = np.zeros((4, 2, NY, NX), dtype=np.int8)
        S = {n: np.zeros((4, 2, NY, NX), dtype=np.int8) for n in order}
        routed = {}; hist = np.zeros((2, NY, NX), dtype=np.float32)
        todo = list(order); it_n = 0; unroutable = set()
        while time.time() - t0 < tlimit:
            it_n += 1; pres = 3.0 + 3.0 * it_n
            for net in todo:
                if net in routed:
                    T -= S[net]; S[net][:] = 0; routed.pop(net)
                it = self.pf_route_net(net, T, S, hist, pres, via_cost, bend, fmult)
                if it is None: unroutable.add(net); continue
                unroutable.discard(net)
                routed[net] = it; S[net] = self.stamp_net(net, it); T += S[net]
                if time.time() - t0 > tlimit: break
            # conflicts
            confl = []
            for net, it in routed.items():
                c = wcls(net_width(net)); m, vm = self.centre_mask(net, it)
                bad = False
                for l in (0, 1):
                    foreign = (T[c, l] - S[net][c, l]) > 0
                    hit = m[l] & foreign
                    if hit.any(): bad = True; hist[l][hit] += 4.0
                    fv = (T[3, l] - S[net][3, l]) > 0
                    hv = vm[l] & fv
                    if hv.any(): bad = True; hist[l][hv] += 4.0
                if bad: confl.append(net)
            nv = sum(len(it['via']) for it in routed.values())
            if verbose: print(f'  pf iter {it_n} t={time.time()-t0:.0f}s conflicts={len(confl)} unroutable={sorted(unroutable)} vias={nv}', flush=True)
            if not confl and not unroutable: break
            todo = [n for n in order if n in confl or n in unroutable]
        items = {'seg': [], 'via': []}
        for net, it in routed.items():
            items['seg'] += it['seg']; items['via'] += it['via']
        bad_nets = sorted(set(confl) | unroutable) if True else []
        own = self.rebuild(routed)
        return own, items, bad_nets, routed

    # ---------- DGND: two-layer connectivity (B.Cu + F.Cu pours, wire-via bridges) ----------
    def dgnd_fix(self, routed, net='/DGND', tlimit=60, stitch=3):
        t0 = time.time(); k = self.nid[net]; pads = self.nets[net]
        if net not in routed: routed[net] = {'seg': [], 'via': []}
        lab = np.zeros((2, NY, NX), dtype=np.int32)
        added = 0
        for it in range(80):
            T = np.zeros((4, 2, NY, NX), dtype=np.int8); Sk = None
            for n, itm in routed.items():
                s = self.stamp_net(n, itm); T += s
                if n == net: Sk = s
            if Sk is None: Sk = np.zeros_like(T)
            free = np.zeros((2, NY, NX), dtype=np.uint8)
            for l in (0, 1):
                free[l] = ((self.own0[0, l] == 0) | (self.own0[0, l] == k)) & (((T[0, l] - Sk[0, l]) <= 0))
            vl = (self.viaok0 & ((self.own0[3, 0] == 0) | (self.own0[3, 0] == k)) & ((self.own0[3, 1] == 0) | (self.own0[3, 1] == k))
                  & ((T[3, 0] - Sk[3, 0]) <= 0) & ((T[3, 1] - Sk[3, 1]) <= 0)).astype(np.uint8)
            lib.label2(NX, NY, free.ctypes.data_as(u8p), vl.ctypes.data_as(u8p), lab.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)))
            comp = [(p, lab[B_CU, self.cell(p['x'], p['y'])[1], self.cell(p['x'], p['y'])[0]]) for p in pads]
            cnt = {}
            for p, l in comp: cnt[l] = cnt.get(l, 0) + 1
            main = max(cnt, key=cnt.get)
            bad = [p for p, l in comp if l != main]
            if not bad: return True, 0, lab, main
            if time.time() - t0 > tlimit: return False, len(bad), lab, main
            p = bad[0]
            tgt = (lab == main).astype(np.uint8)
            path = self.pf_connect(net, 0.8, (p['x'], p['y']), None, (0, 0, 0, 0), T, Sk, np.zeros((2, NY, NX), dtype=np.float32), 0, 8.0, 1.5, 1.1,
                                   hard_foreign=True, tgt_mask=tgt)
            if path is None: return False, len(bad), lab, main
            segs, vias = self.path_items(path)
            for (l, a, b) in segs:
                routed[net]['seg'].append((net, 0.8, l, (X0 + a[0] * G, Y0 + a[1] * G), (X0 + b[0] * G, Y0 + b[1] * G)))
            for (vx, vy) in vias:
                routed[net]['via'].append((net, (X0 + vx * G, Y0 + vy * G)))
        return False, -1, lab, main

    def stitch_vias(self, routed, lab, main, net='/DGND', n=3):
        """a few DGND stitching vias so the F.Cu pour is tied to the B.Cu pour (spread >= 25 mm apart)"""
        k = self.nid[net]
        T = np.zeros((4, 2, NY, NX), dtype=np.int8)
        for nn, itm in routed.items(): T += self.stamp_net(nn, itm)
        Sk = self.stamp_net(net, routed[net])
        ok = (self.viaok0 & (lab[0] == main) & (lab[1] == main) & ((T[3, 0] - Sk[3, 0]) <= 0) & ((T[3, 1] - Sk[3, 1]) <= 0)
              & ((self.own0[3, 0] == 0) | (self.own0[3, 0] == k)) & ((self.own0[3, 1] == 0) | (self.own0[3, 1] == k)))
        # also require the F.Cu/B.Cu cell to be free of a 2.2 via footprint in the 0.8 class (already) - choose spread points
        targets = [(0.2, 0.15), (0.8, 0.15), (0.5, 0.5), (0.2, 0.85), (0.8, 0.85), (0.5, 0.95)][:n * 2]
        placed = 0
        for fx, fy in targets:
            if placed >= n: break
            cx, cy = int(fx * NX), int(fy * NY)
            best = None
            for dj in range(-60, 61, 2):
                for di in range(-60, 61, 2):
                    i, j = cx + di, cy + dj
                    if 0 <= i < NX and 0 <= j < NY and ok[j, i]:
                        d = di * di + dj * dj
                        if best is None or d < best[0]: best = (d, i, j)
            if best:
                _, i, j = best
                px, py = X0 + i * G, Y0 + j * G
                if any(math.hypot(px - v[1][0], py - v[1][1]) < 2.6 for itm in routed.values() for v in itm['via']): continue
                routed[net]['via'].append((net, (px, py))); placed += 1
                ok[max(0, j - 60):j + 60, max(0, i - 60):i + 60] = False
        return placed


def cleanup(items, pads):
    """dedupe identical segments and drop dangling stubs (an end touching no pad / via / other copper of the same net)"""
    seen = set(); segs = []
    for s in items['seg']:
        key = (s[0], s[2], tuple(sorted((tuple(round(v, 3) for v in s[3]), tuple(round(v, 3) for v in s[4])))))
        if key in seen: continue
        seen.add(key); segs.append(s)
    def touches(net, p, skip):
        for q in pads:
            if q['net'] == net and abs(p[0] - q['x']) < 0.02 and abs(p[1] - q['y']) < 0.02: return True
        for (n, v) in items['via']:
            if n == net and math.hypot(p[0] - v[0], p[1] - v[1]) < 0.02: return True
        for t in segs:
            if t is skip or t[0] != net: continue
            if t[2] != skip[2]: continue
            a, b = t[3], t[4]
            vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy
            tt = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
            if math.hypot(p[0] - (a[0] + tt * vx), p[1] - (a[1] + tt * vy)) < 0.02: return True
        return False
    # split bodies at T-junctions so every junction is an endpoint-to-endpoint connection
    def on_body(p, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy
        if L2 == 0: return False
        t = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2
        if t <= 1e-6 or t >= 1 - 1e-6: return False
        return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy)) < 1e-3
    again = True
    while again:
        again = False
        for s in segs:
            for e in (s[3], s[4]):
                for t in segs:
                    if t is s or t[0] != s[0] or t[2] != s[2]: continue
                    if on_body(e, t[3], t[4]):
                        segs.remove(t); segs.append((t[0], t[1], t[2], t[3], e)); segs.append((t[0], t[1], t[2], e, t[4])); again = True; break
                if again: break
            if again: break
    removed = 0
    changed = True
    while changed:
        changed = False
        for s in list(segs):
            e1 = touches(s[0], s[3], s); e2 = touches(s[0], s[4], s)
            if not (e1 and e2):
                segs.remove(s); removed += 1; changed = True
    items['seg'] = segs
    return removed


def span(pads):
    xs = [p['x'] for p in pads]; ys = [p['y'] for p in pads]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def emit(items, zone=True):
    from sexp import Sym
    out = []
    uid = P.uid
    for (net, w, l, a, b) in items['seg']:
        out.append(sexp.dumps([Sym('segment'), [Sym('start'), round(a[0], 4), round(a[1], 4)], [Sym('end'), round(b[0], 4), round(b[1], 4)],
                               [Sym('width'), w], [Sym('layer'), 'F.Cu' if l == 0 else 'B.Cu'], [Sym('net'), net], [Sym('uuid'), uid()]]))
    for (net, p) in items['via']:
        out.append(sexp.dumps([Sym('via'), [Sym('at'), round(p[0], 4), round(p[1], 4)], [Sym('size'), VIA_D], [Sym('drill'), VIA_DR],
                               [Sym('layers'), 'F.Cu', 'B.Cu'], [Sym('net'), net], [Sym('uuid'), uid()]]))
    if zone:
        m = 1.0
        pts = [Sym('pts')] + [[Sym('xy'), x, y] for x, y in ((X0 + m, Y0 + m), (X0 + W - m, Y0 + m), (X0 + W - m, Y0 + L - m), (X0 + m, Y0 + L - m))]
        for ly, nm in (('B.Cu', 'DGND_B'), ('F.Cu', 'DGND_F')):
            out.append(sexp.dumps([Sym('zone'), [Sym('net'), '/DGND'], [Sym('layer'), ly], [Sym('uuid'), uid()], [Sym('name'), nm],
                               [Sym('hatch'), Sym('edge'), 0.5], [Sym('priority'), 0],
                               ([Sym('connect_pads'), Sym('no'), [Sym('clearance'), 0.6]] if ly == 'F.Cu' else [Sym('connect_pads'), [Sym('clearance'), 0.6]]), [Sym('min_thickness'), 0.25],
                               [Sym('filled_areas_thickness'), Sym('no')],
                               [Sym('fill'), Sym('yes'), [Sym('thermal_gap'), 0.6], [Sym('thermal_bridge_width'), 0.55], [Sym('island_removal_mode'), 0]],
                               [Sym('polygon'), pts]]))
    return out


def main(tlimit=90, via_cost=60.0, fmult=1.8):
    sk = f'{OUT}/{NAME}.kicad_pcb'
    P.write_pcb(sk)            # fresh skeleton (no tracks)
    R = Router(sk)
    route_nets = [n for n in R.names if len(R.nets[n]) >= 2 and (n != '/DGND' or os.environ.get('DGND_EXPLICIT') == '1')]
    base = sorted(route_nets, key=lambda n: (span(R.nets[n]) * (0.7 if len(R.nets[n]) == 2 else 1.0)))
    base = [n for n in base if n != '/DGND'] + [n for n in base if n == '/DGND']
    own, items, bad, routed = R.pathfinder(base, tlimit, via_cost=via_cost, fmult=fmult)
    print('nets bad:', bad, 'vias', len(items['via']))
    ok2, nbad, lab, mainc = R.dgnd_fix(routed)
    print('dgnd ok', ok2, 'bad pads', nbad)
    st = R.stitch_vias(routed, lab, mainc) if ok2 else 0
    print('stitch vias', st)
    items = {'seg': [], 'via': []}
    for net, it in routed.items():
        items['seg'] += it['seg']; items['via'] += it['via']
    print('cleanup removed', cleanup(items, R.pads), 'stub/dup segments')
    P.write_pcb(sk, extra=emit(items))
    json.dump({'bad': bad, 'vias': len(items['via']), 'segs': len(items['seg']), 'dgnd_ok': ok2}, open(f'{OUT}/scripts/route_result.json', 'w'))
    print('wrote', sk, 'bad', bad, 'vias', len(items['via']))


if __name__ == '__main__':
    a = sys.argv[1:]
    main(float(a[0]) if a else 90, float(a[1]) if len(a) > 1 else 60.0, float(a[2]) if len(a) > 2 else 1.8)
