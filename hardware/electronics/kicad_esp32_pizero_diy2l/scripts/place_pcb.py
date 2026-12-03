"""Part B: deterministic zoned placement + PCB skeleton (no tracks). Board-local mm, origin = top-left."""
import os, sys, math, uuid, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp
from sexp import Sym, find, find1
from gen_lib import OUT, SRC, NAME, LIB

U = 0.254
X0, Y0 = 101.6, 50.8            # board origin (world) - multiple of 0.254
W, L = 100.0, 150.0
CR = 2.0                        # corner radius
NETFILE = os.environ.get('CLAUDE_JOB_DIR', '/tmp') + '/diy.net'


def rot(x, y, a):
    a = int(a) % 360
    if a == 0: return x, y
    if a == 90: return y, -x
    if a == 180: return -x, -y
    if a == 270: return -y, x
    raise ValueError(a)


def load_netlist():
    t = sexp.parse(open(NETFILE).read())
    comps = {}
    for c in find(find1(t, 'components'), 'comp'):
        ref = find1(c, 'ref')[1]
        comps[ref] = {'fp': find1(c, 'footprint')[1].split(':')[1], 'value': find1(c, 'value')[1],
                      'uuid': (find1(c, 'tstamps') or ['', ''])[1]}
    pinnet = {}
    for n in find(find1(t, 'nets'), 'net'):
        name = find1(n, 'name')[1]
        for nd in find(n, 'node'):
            pinnet[(find1(nd, 'ref')[1], find1(nd, 'pin')[1])] = name
    return comps, pinnet


def load_fp(name):
    return sexp.parse(open(f'{OUT}/{LIB}.pretty/{name}.kicad_mod').read())


def court_bbox(t):
    xs, ys = [], []
    for g in t:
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
        for p in find(t, 'pad'):
            a = find1(p, 'at'); s = find1(p, 'size')
            xs += [float(a[1]) - float(s[1]) / 2 - .5, float(a[1]) + float(s[1]) / 2 + .5]
            ys += [float(a[2]) - float(s[2]) / 2 - .5, float(a[2]) + float(s[2]) / 2 + .5]
    return min(xs), max(xs), min(ys), max(ys)


def rect_after(bb, a):
    pts = [rot(x, y, a) for x in (bb[0], bb[1]) for y in (bb[2], bb[3])]
    return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)


# ---- fixed placement: ref -> (court centre x, y, rot) board-local --------------------------------
# Front of robot = y=0 (top), rear = y=150 (bottom).
# U4, J5, J6 sit physically on B.Cu (soldered from F.Cu); keeping their XY courtyards in FIXED prevents top parts from blocking solder access.
FIXED = {
    'U1': (21.0, 58.0, 270), 'U6': (78.0, 71.0, 90), 'U4': (50.0, 75.0, 0),
    'U3': (19.0, 99.0, 0), 'U2': (50.0, 105.0, 0),
    'F1': (21.0, 113.5, 0),
    'J5': (50.0, 7.0, 90), 'J6': (50.0, 144.0, 90),
}
# court left/top coordinates for the terminal row (court x-left, y-top)
TERM = {'J1': 24.6, 'J2': 37.8, 'J3': 51.0, 'J4': 64.2}
TERM_TOP = 123.0
# MDF chassis standoff pattern: 106.0 x 74.0 mm ((18, +/-37) & (124, +/-37) mapped to y=150-X_chasis, x=50+/-Y_chasis)
HOLES = {'H1': (13.0, 26.0), 'H2': (87.0, 26.0), 'H3': (13.0, 132.0), 'H4': (87.0, 132.0)}
PARTNERS = {
    'R9': ['U1', 'U6'], 'R8': ['U1', 'U6'],
    'J9': ['U6', 'U4'],
    'R1': ['U1', 'U4'], 'R2': ['U1', 'U4'],
    'C6': ['U4'], 'C5': ['U1', 'U2'], 'C8': ['R6', 'R5'], 'R5': ['F1', 'U3'], 'R6': ['U1', 'R5'],
    'C4': ['J9', 'U6'], 'C3': ['U3'], 'D1': ['U1'], 'R7': ['D1', 'U1'], 'R10': ['U1', 'U2'],
    'D2': ['U3', 'F1'], 'C10': ['U3', 'D2'], 'C2': ['U3', 'D2'], 'C1': ['U2', 'F1'], 'C7': ['U2'],
    'NT1': ['J1', 'U2'], 'NT2': ['U3', 'C10'],
}
ORDER = ['R9', 'R8', 'D2', 'C10', 'C2', 'C1', 'C3', 'C7', 'NT1', 'NT2', 'C4', 'C5', 'C6', 'C8',
         'R1', 'R2', 'R5', 'R6', 'R10', 'R7', 'D1', 'J9']
GAP_MOD = 2.0
GAP_PASS = 1.0
MODS = {'U1', 'U2', 'U3', 'U4', 'U6', 'J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'F1', 'D2'}
# explicit R8/R9 spots aligned with U1 TX/RX and U6 RX/TX; J9 in upper-center clear of UART highway
PRESET = {'R9': (49.5, 55.5, 0), 'R8': (49.5, 59.5, 180), 'J9': (50.0, 32.0, 90)}


# optional experiment overrides: PLACE_JSON='{"FIXED":{"U4":[50.0,75.0,180]},"HOLES":{"H1":[5.5,5.5]}}'
if os.environ.get('PLACE_JSON'):
    _o = json.loads(os.environ['PLACE_JSON'])
    for _k, _v in _o.get('FIXED', {}).items(): FIXED[_k] = tuple(_v)
    for _k, _v in _o.get('HOLES', {}).items(): HOLES[_k] = tuple(_v)
    for _k, _v in _o.get('PRESET', {}).items(): PRESET[_k] = tuple(_v)
    for _k, _v in _o.get('PARTNERS', {}).items(): PARTNERS[_k] = _v
    if 'ORDER' in _o: ORDER[:] = _o['ORDER']


def keepout_rects():
    """antenna (U1 rot270): board-local rectangles"""
    cx, cy = FIXED['U1'][0], FIXED['U1'][1]
    r1 = (cx - 10.4, cx + 10.4, cy - 26.5, cy - 11.5)
    r2 = (cx - 15.0, cx + 15.0, cy - 26.5, cy - 19.7)
    return [r1, r2]


def plan():
    comps, pinnet = load_netlist()
    fps = {r: load_fp(c['fp']) for r, c in comps.items()}
    bb = {r: court_bbox(fps[r]) for r in comps}
    place = {}   # ref -> (ox, oy, rot) origin board-local
    rects = {}   # ref -> occupied court rect board-local

    def put(ref, ccx, ccy, a):
        b = rect_after(bb[ref], a)
        cxl, cyl = (b[0] + b[1]) / 2, (b[2] + b[3]) / 2
        ox, oy = ccx - cxl, ccy - cyl
        ox = round(ox / U) * U; oy = round(oy / U) * U
        place[ref] = (ox, oy, a)
        rects[ref] = (ox + b[0], ox + b[1], oy + b[2], oy + b[3])
    for r, (x, y, a) in FIXED.items(): put(r, x, y, a)
    for r, x in TERM.items():
        b = rect_after(bb[r], 0)
        put(r, x + (b[1] - b[0]) / 2, TERM_TOP + (b[3] - b[2]) / 2, 0)
    for r, (x, y, a) in PRESET.items(): put(r, x, y, a)

    def gap(a, b):
        return GAP_MOD if (a in MODS and b in MODS) else GAP_PASS

    def csi_corridor():
        # Face-down Pi on rot 270 (-90): the CSI-2 flex exits the top end (y = r[2]) of U6; keep that corridor free
        cx, cy, a = FIXED['U6']
        r = rects.get('U6')
        if r is None: return None
        if a == 270:
            return (cx - 8.5, cx + 8.5, r[2] - 8.0, r[2])
        if a == 90:
            return (cx - 8.5, cx + 8.5, r[3], r[3] + 8.0)
        return None

    def microsd_corridor():
        # Keep clearance in front of U6 microSD slot (bottom edge if rot=270, top edge if rot=90)
        cx, cy, a = FIXED['U6']
        r = rects.get('U6')
        if r is None: return None
        if a == 270:
            return (cx - 8.0, cx + 8.0, r[3], r[3] + 10.0)
        if a == 90:
            return (cx - 8.0, cx + 8.0, r[2] - 10.0, r[2])
        return None

    def ok(ref, rect):
        cor = csi_corridor()
        if cor and ref != 'U6' and rect[0] < cor[1] and rect[1] > cor[0] and rect[2] < cor[3] and rect[3] > cor[2]: return False
        sd = microsd_corridor()
        if sd and ref != 'U6' and rect[0] < sd[1] and rect[1] > sd[0] and rect[2] < sd[3] and rect[3] > sd[2]: return False
        if rect[0] < 3.0 or rect[1] > W - 3.0 or rect[2] < 3.0 or rect[3] > L - 3.0: return False
        for o, r2 in rects.items():
            g = gap(ref, o)
            if rect[0] < r2[1] + g and rect[1] > r2[0] - g and rect[2] < r2[3] + g and rect[3] > r2[2] - g: return False
        for h in HOLES.values():
            if rect[0] < h[0] + 3.6 and rect[1] > h[0] - 3.6 and rect[2] < h[1] + 3.6 and rect[3] > h[1] - 3.6: return False
        for k in keepout_rects():
            if rect[0] < k[1] + 1 and rect[1] > k[0] - 1 and rect[2] < k[3] + 1 and rect[3] > k[2] - 1: return False
        return True
    for ref in ORDER:
        if ref in place: continue
        best = None
        for a in (0, 90):
            b = rect_after(bb[ref], a)
            w, h = b[1] - b[0], b[3] - b[2]
            y = 3.0
            while y + h <= L - 3.0:
                x = 3.0
                while x + w <= W - 3.0:
                    rect = (x, x + w, y, y + h)
                    if ok(ref, rect):
                        cx, cy = x + w / 2, y + h / 2
                        cost = sum(abs(cx - (rects[p][0] + rects[p][1]) / 2) + abs(cy - (rects[p][2] + rects[p][3]) / 2)
                                   for p in PARTNERS.get(ref, []) if p in rects)
                        if best is None or cost < best[0] - 1e-9: best = (cost, cx, cy, a)
                    x += 1.016
                y += 1.016
        if best is None:
            raise SystemExit(f'cannot place {ref}')
        put(ref, best[1], best[2], best[3])
    # mounting holes (exact mm without 0.254 snap so MDF 106.0 x 74.0 mm template matches)
    for r, (x, y) in HOLES.items():
        place[r] = (x, y, 0); rects[r] = (x - 1.6, x + 1.6, y - 1.6, y + 1.6)
    return comps, pinnet, fps, place, rects, bb


def U4_fix(place):
    return place


def uid():
    return str(uuid.uuid4())


def build_fp(ref, comps, pinnet, t, pl):
    ox, oy, a = pl
    name = comps[ref]['fp']
    ly = find1(t, 'layer')
    fp_layer = str(ly[1]) if ly and len(ly) > 1 else 'F.Cu'
    out = [Sym('footprint'), f'{LIB}:{name}', [Sym('layer'), fp_layer], [Sym('uuid'), uid()],
           [Sym('at'), round(X0 + ox, 4), round(Y0 + oy, 4)] + ([a] if a else [])]
    for c in t[2:]:
        if not isinstance(c, list): continue
        h = c[0]
        if h in ('version', 'generator', 'generator_version', 'layer', 'uuid', 'at'): continue
        if h == 'property':
            if c[1] == 'Reference':
                c[2] = ref
            elif c[1] == 'Value':
                c[2] = comps[ref]['value']
                if not find1(c, 'hide'): c.append([Sym('hide'), Sym('yes')])
            out.append(c); continue
        if h == 'pad':
            at = find1(c, 'at')
            if a: del at[3:]; at.append(a)
            pin = c[1]
            net = pinnet.get((ref, pin))
            for old in find(c, 'net'): c.remove(old)
            if net is not None and pin != '':
                c.append([Sym('net'), net])
            c.append([Sym('uuid'), uid()])
            out.append(c); continue
        out.append(c)
    return out


def edge_items():
    x0, y0, x1, y1 = X0, Y0, X0 + W, Y0 + L
    r = CR
    items = []
    def line(a, b):
        items.append([Sym('gr_line'), [Sym('start'), round(a[0], 4), round(a[1], 4)], [Sym('end'), round(b[0], 4), round(b[1], 4)],
                      [Sym('stroke'), [Sym('width'), 0.05], [Sym('type'), Sym('solid')]], [Sym('layer'), 'Edge.Cuts'], [Sym('uuid'), uid()]])
    def arc(s, m, e):
        items.append([Sym('gr_arc'), [Sym('start'), *[round(v, 4) for v in s]], [Sym('mid'), *[round(v, 4) for v in m]], [Sym('end'), *[round(v, 4) for v in e]],
                      [Sym('stroke'), [Sym('width'), 0.05], [Sym('type'), Sym('solid')]], [Sym('layer'), 'Edge.Cuts'], [Sym('uuid'), uid()]])
    line((x0 + r, y0), (x1 - r, y0)); line((x1, y0 + r), (x1, y1 - r)); line((x1 - r, y1), (x0 + r, y1)); line((x0, y1 - r), (x0, y0 + r))
    k = r * (1 - math.sqrt(0.5))
    arc((x1 - r, y0), (x1 - k, y0 + k), (x1, y0 + r)); arc((x1, y1 - r), (x1 - k, y1 - k), (x1 - r, y1))
    arc((x0 + r, y1), (x0 + k, y1 - k), (x0, y1 - r)); arc((x0, y0 + r), (x0 + k, y0 + k), (x0 + r, y0))
    return items


def keepout_zone(poly, name):
    pts = [Sym('pts')] + [[Sym('xy'), round(x, 4), round(y, 4)] for x, y in poly]
    return [Sym('zone'), [Sym('net'), 0], [Sym('net_name'), ''], [Sym('layers'), 'F.Cu', 'B.Cu'], [Sym('uuid'), uid()], [Sym('name'), name],
            [Sym('hatch'), Sym('edge'), 0.5],
            [Sym('connect_pads'), [Sym('clearance'), 0]], [Sym('min_thickness'), 0.25],
            [Sym('keepout'), [Sym('tracks'), Sym('not_allowed')], [Sym('vias'), Sym('not_allowed')], [Sym('pads'), Sym('allowed')],
             [Sym('copperpour'), Sym('not_allowed')], [Sym('footprints'), Sym('allowed')]],
            [Sym('fill'), Sym('yes')], [Sym('polygon'), pts]]


def circle_poly(cx, cy, r, n=24):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def header_text():
    src = open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_pcb').read()
    i = src.find('\t(setup')
    # layers + setup block from source (drop the board's footprints/graphics)
    j = src.find('(footprint ')
    head = src[:i]
    k = src.find('\n', src.find('(nets', 0)) if '(nets' in src else None
    return src


def write_pcb(path, extra=None, W_=None):
    comps, pinnet, fps, place, rects, bb = plan()
    src = open(f'{SRC}/ajv_esp32_pizero_baquelita.kicad_pcb').read()
    head = src[:src.find('\t(footprint ')]   # up to setup end (incl. layers, setup, empty net decl if any)
    head = head.replace('(net 0 "")', '')
    body = []
    for ref in sorted(comps):
        body.append(sexp.dumps(build_fp(ref, comps, pinnet, fps[ref], place[ref])))
    for e in edge_items(): body.append(sexp.dumps(e))
    for r, (x, y) in HOLES.items():
        body.append(sexp.dumps(keepout_zone(circle_poly(X0 + place[r][0], Y0 + place[r][1], 3.0), f'KO_{r}')))
    for i, (a, b, c, d) in enumerate(keepout_rects()):
        body.append(sexp.dumps(keepout_zone([(X0 + a, Y0 + c), (X0 + b, Y0 + c), (X0 + b, Y0 + d), (X0 + a, Y0 + d)], f'ANTENNA_KO{i+1}')))
    for e in (extra or []): body.append(e)
    txt = head + '\n'.join('\t' + b for b in body) + '\n)\n'
    open(path, 'w').write(txt)
    return comps, pinnet, place, rects


if __name__ == '__main__':
    comps, pinnet, place, rects = write_pcb(f'{OUT}/{NAME}.kicad_pcb')
    for r in sorted(place): print(r, [round(v, 2) for v in place[r]], [round(v, 1) for v in rects[r]])
