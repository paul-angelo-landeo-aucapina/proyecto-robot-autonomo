"""gen_etch_coupon.py [fab_dir]  -- 30 x 30 mm etch / registration test coupon for toner transfer + FeCl3.

Builds a throw-away .kicad_pcb in a temp dir (never in the repo) and plots it with kicad-cli using the same
conventions as the board's toner sheets (1:1, black-and-white, --drill-shape-opt 1):

    fab/etch_test_coupon.pdf/.svg             B.Cu, NOT mirrored   (same convention as B_Cu_toner_transfer.*)
    fab/etch_test_coupon_F_mirrored.pdf/.svg  F.Cu, mirrored       (same convention as F_Cu_toner_transfer_mirrored.*)
    fab/etch_test_coupon_legend.pdf           B.Cu + labels, for reading only (NOT for transfer: labels would print as toner)

Content (all values are FIXED test values, independent of the DIY_PROFILE; the profile values they bracket are printed):
  (a) B.Cu parallel track pairs: horizontal (0 deg) FULL matrix, widths 0.4 .. 0.8 mm x gaps 0.35 .. 0.60 mm (25 pairs, 5.0 mm long),
      plus a 45 deg set (widths 0.4/0.5/0.6 x gaps 0.40/0.45/0.50, 3.5 mm long).
      Labels are gr_text on Dwgs.User only (legend file); the toner/etch files carry NO text, so no stray copper.
      Label code on the legend: "<w tenths of mm>/<gap hundredths of mm>", prefix "d" = 45 deg set. Example "5/45" = 0.5 track, 0.45 gap.
  (b) via rings O1.8 / O2.0 / O2.2, drill 0.9, three each, as copper pads on BOTH F.Cu and B.Cu (judge face-to-face registration after drilling).
  (c) registration crosses (+/-3 mm arms, 0.3 wide) on both layers at two opposite corners, each with a 1.0 mm drill mark.
  (d) Edge.Cuts 30 x 30 mm. Every copper feature is >= 1.0 mm from the edge.
The 30 mm square cannot hold 8 mm long pairs for every combination in both orientations (the packer keeps >= 0.8 mm copper
separation between different test features), so pair lengths are shorter than the ~8 mm wished for; see PREFERRED/LENGTHS_* below.
Legend labels sit in the nearest free spot and can be ambiguous: the run prints a coordinate map of every pair.

Usage: python3 scripts/gen_etch_coupon.py        (writes into <project>/fab/)
"""
import os, sys, math, subprocess, tempfile, uuid, shutil, re, random
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diy_rules as DR

S = 30.0                  # coupon size (mm)
OX, OY = 100.0, 100.0     # coupon origin in the temp board (arbitrary)
RES = 0.1                 # packer raster (mm)
SEP = 0.8                 # min copper-to-copper separation between different test blocks / rings / crosses (mm)
EDGE_MIN = 1.0            # copper to Edge.Cuts
WIDTHS = [0.4, 0.5, 0.6, 0.7, 0.8]
GAPS = [0.35, 0.40, 0.45, 0.50, 0.60]
RINGS = [1.8, 2.0, 2.2]
RING_DRILL = 0.9
CROSS_ARM, CROSS_W, CROSS_DRILL = 3.0, 0.3, 1.0
CROSS_C = [(4.5, 4.5), (S - 4.5, S - 4.5)]      # opposite corners; arms end 1.5 mm from the edge
TEXT_SIZE = 0.6
# Candidate (horizontal, 45 deg) lengths tried longest-first; the first combination that packs is used.
# The 30 x 30 mm coupon cannot hold the 5x5 horizontal matrix at ~8 mm plus a 45 deg set: PREFERRED is the combination the
# packer found offline (full 5x5 horizontal matrix at 5.0 mm + 3x3 45 deg set at 3.5 mm), tried first as the fast path.
LENGTHS_H = [8.0, 7.0, 6.0, 5.5, 5.0]
LENGTHS_D = [6.0, 5.0, 4.5, 4.0, 3.5]
PREFERRED = (5.0, 3.5)
N_RESTARTS = 12            # deterministic randomised orderings tried after the area-sorted one
# the 45 deg set is the subset that matters most around the profile-A values (0.5 / 0.45)
D_WIDTHS = [0.4, 0.5, 0.6]
D_GAPS = [0.40, 0.45, 0.50]


def u():
    return str(uuid.uuid4())


# ---------------------------------------------------------------- geometry / packer
class Grid:
    def __init__(self):
        self.n = int(round(S / RES))
        self.occ = np.zeros((self.n, self.n), dtype=bool)
        m = int(round(EDGE_MIN / RES))
        # the copper-plus-half-separation mask of a block must stay inside [EDGE_MIN - SEP/2, S - EDGE_MIN + SEP/2]
        k = max(0, m - int(round(SEP / 2 / RES)))
        self.occ[:k, :] = True; self.occ[-k:, :] = True; self.occ[:, :k] = True; self.occ[:, -k:] = True

    def stamp(self, mask, i0, j0):
        h, w = mask.shape
        self.occ[j0:j0 + h, i0:i0 + w] |= mask

    def fits(self, mask, i0, j0):
        h, w = mask.shape
        if i0 < 0 or j0 < 0 or j0 + h > self.n or i0 + w > self.n: return False
        return not (self.occ[j0:j0 + h, i0:i0 + w] & mask).any()

    def first_fit(self, mask, step=2):
        h, w = mask.shape
        for j0 in range(0, self.n - h + 1, step):
            for i0 in range(0, self.n - w + 1, step):
                if self.fits(mask, i0, j0): return i0, j0
        return None


def capsule_mask(segs, pad):
    """boolean raster (RES) of the points within `pad` of any segment [(x1,y1,x2,y2)]; returns (mask, xmin, ymin)"""
    xs = [v for s in segs for v in (s[0], s[2])]; ys = [v for s in segs for v in (s[1], s[3])]
    ext = pad + max(sg[4] for sg in segs)          # mask extends half-width + pad beyond the centrelines
    x0, y0 = min(xs) - ext, min(ys) - ext
    w = int(math.ceil((max(xs) + ext - x0) / RES)) + 1; h = int(math.ceil((max(ys) + ext - y0) / RES)) + 1
    gx = x0 + (np.arange(w) + 0.5) * RES; gy = y0 + (np.arange(h) + 0.5) * RES
    X, Y = np.meshgrid(gx, gy)
    best = np.full(X.shape, 1e9)
    for (ax, ay, bx, by, hw) in segs:
        vx, vy = bx - ax, by - ay; L2 = vx * vx + vy * vy
        t = np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1) if L2 > 0 else np.zeros_like(X)
        d = np.hypot(X - (ax + t * vx), Y - (ay + t * vy)) - hw
        best = np.minimum(best, d)
    return best <= pad, x0, y0


def pair_segments(w, g, ang_deg, L):
    """two parallel centrelines (x1,y1,x2,y2,halfwidth) centred on (0,0), rotated by ang (KiCad Y points down)"""
    a = math.radians(ang_deg); c, s = math.cos(a), math.sin(a)
    off = (g + w) / 2.0
    out = []
    for o in (-off, off):
        pts = [(-L / 2, o), (L / 2, o)]
        r = [(x * c - y * s, x * s + y * c) for x, y in pts]
        out.append((r[0][0], r[0][1], r[1][0], r[1][1], w / 2))
    return out


def label_text(w, g, diag):
    return ('d' if diag else '') + f'{int(round(w * 10))}/{int(round(g * 100))}'


def text_rect_w(txt):
    return 0.95 * TEXT_SIZE * len(txt) + 0.4


def build_block(w, g, ang, L, diag):
    """copper pair + half-separation margin (the label is placed afterwards in free space, see place_labels)"""
    segs = pair_segments(w, g, ang, L)
    mask, mx, my = capsule_mask(segs, SEP / 2)
    return {'w': w, 'g': g, 'ang': ang, 'L': L, 'diag': diag, 'segs': segs, 'mask': mask, 'gx1': mx, 'gy1': my,
            'txt': label_text(w, g, diag)}


def fixed_items(grid):
    """stamp rings and crosses (fixed positions); returns the lists used for emission"""
    # rings: 3 x 3 grid (one row per diameter), pitch 3.4 mm, bottom edge band clear of the (25.5, 25.5) cross
    rings = []
    pitch = 3.4
    ox, oy = 11.0, S - EDGE_MIN - max(RINGS) / 2 - 2 * pitch - 0.1
    for r, d in enumerate(RINGS):
        for k in range(3):
            rings.append((ox + k * pitch, oy + r * pitch, d))
    for (x, y, d) in rings:
        m, mx, my = capsule_mask([(x, y, x, y, d / 2)], SEP / 2)
        i0, j0 = int(round(mx / RES)), int(round(my / RES))
        grid.stamp(m, i0, j0)
    for (cx, cy) in CROSS_C:
        segs = [(cx - CROSS_ARM, cy, cx + CROSS_ARM, cy, CROSS_W / 2), (cx, cy - CROSS_ARM, cx, cy + CROSS_ARM, CROSS_W / 2),
                (cx, cy, cx, cy, 0.8)]
        m, mx, my = capsule_mask(segs, SEP / 2)
        grid.stamp(m, int(round(mx / RES)), int(round(my / RES)))
    return rings


def plan(l_h, l_d, step=2, restarts=N_RESTARTS):
    """first-fit packing; ordering 0 = 45 deg blocks first then by area, then `restarts` deterministic randomised orderings"""
    blocks0 = [build_block(w, g, 0, l_h, False) for w in WIDTHS for g in GAPS] + \
              [build_block(w, g, 45, l_d, True) for w in D_WIDTHS for g in D_GAPS]
    rnd = random.Random(1)
    for attempt in range(restarts + 1):
        grid = Grid()
        rings = fixed_items(grid)
        if attempt == 0: order = sorted(blocks0, key=lambda b: (not b['diag'], -int(b['mask'].sum())))
        else: order = sorted(blocks0, key=lambda b: -int(b['mask'].sum()) * rnd.uniform(0.6, 1.4))
        placed = []
        for b in order:
            pos = grid.first_fit(b['mask'], step)
            if pos is None: break
            grid.stamp(b['mask'], *pos)
            placed.append((b, pos))
        else:
            return rings, placed, place_labels(rings, placed)
    return None


def block_origin(b, pos):
    """block centre in coupon coordinates (the raster corner (gx1, gy1) is at pos * RES)"""
    return pos[0] * RES - b['gx1'], pos[1] * RES - b['gy1']


def place_labels(rings, placed):
    """legend labels: nearest free spot (no copper, no other label) around each block; returns {txt: (cx, cy)} (None if no room)"""
    cu = Grid(); cu.occ[:] = False
    for (x, y, d) in rings:
        m, mx, my = capsule_mask([(x, y, x, y, d / 2)], 0.15); cu.stamp(m, int(round(mx / RES)), int(round(my / RES)))
    for (cx, cy) in CROSS_C:
        segs = [(cx - CROSS_ARM, cy, cx + CROSS_ARM, cy, CROSS_W / 2), (cx, cy - CROSS_ARM, cx, cy + CROSS_ARM, CROSS_W / 2), (cx, cy, cx, cy, 0.8)]
        m, mx, my = capsule_mask(segs, 0.15); cu.stamp(m, int(round(mx / RES)), int(round(my / RES)))
    for b, pos in placed:
        bx, by = block_origin(b, pos)
        segs = [(bx + a, by + c, bx + e, by + f, hw) for (a, c, e, f, hw) in b['segs']]
        m, mx, my = capsule_mask(segs, 0.15); cu.stamp(m, int(round(mx / RES)), int(round(my / RES)))
    out = {}
    for b, pos in placed:
        bx, by = block_origin(b, pos)
        tw, th = text_rect_w(b["txt"]), TEXT_SIZE + 0.5
        wi, hi = int(round(tw / RES)), int(round(th / RES))
        # integral image: a window is free when it contains no occupied cell
        ii = np.pad(np.cumsum(np.cumsum(cu.occ.astype(np.int32), 0), 1), ((1, 0), (1, 0)))
        nj, ni = cu.n - hi + 1, cu.n - wi + 1
        win = ii[hi:hi + nj, wi:wi + ni] - ii[:nj, wi:wi + ni] - ii[hi:hi + nj, :ni] + ii[:nj, :ni]
        free = win == 0
        free[:2, :] = False; free[:, :2] = False; free[-2:, :] = False; free[:, -2:] = False
        jj, ii_ = np.mgrid[0:nj, 0:ni]
        dist = np.hypot((ii_ + wi / 2) * RES - bx, (jj + hi / 2) * RES - by)
        dist[~free] = 1e9
        k = int(np.argmin(dist))
        j0, i0 = divmod(k, ni)
        if dist[j0, i0] >= 1e9:
            out[b['txt']] = None
        else:
            cu.occ[j0:j0 + hi, i0:i0 + wi] = True
            out[b['txt']] = ((i0 + wi / 2) * RES, (j0 + hi / 2) * RES)
    return out


def best_plan():
    # (6.0, 4.0) is the longest combination the packer found offline; try it first (fast path), else search longest-first
    p = plan(*PREFERRED)
    if p: return PREFERRED + p
    for lh in LENGTHS_H:
        for ld in LENGTHS_D:
            p = plan(lh, ld)
            if p: return (lh, ld) + p
    raise RuntimeError('coupon does not fit in 30 x 30 mm even with the shortest lengths')


def _seg_pt(a, b, p):
    vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy)


def _seg_seg(a, b, c, d):
    def ccw(p, q, r): return (r[1] - p[1]) * (q[0] - p[0]) - (q[1] - p[1]) * (r[0] - p[0])
    if ccw(a, c, d) * ccw(b, c, d) < 0 and ccw(a, b, c) * ccw(a, b, d) < 0: return 0.0
    return min(_seg_pt(a, b, c), _seg_pt(a, b, d), _seg_pt(c, d, a), _seg_pt(c, d, b))


def verify_layout(rings, placed):
    """analytic check of the emitted copper: returns (min copper gap between different features, min copper distance to the board edge)"""
    feats = []                                    # (name, [(a, b, halfwidth)])
    for b, pos in placed:
        bx, by = block_origin(b, pos)
        feats.append((b['txt'], [((bx + ax, by + ay), (bx + ex, by + ey), hw) for (ax, ay, ex, ey, hw) in b['segs']]))
    for i, (x, y, d) in enumerate(rings): feats.append((f'ring{i}', [((x, y), (x, y), d / 2)]))
    for i, (cx, cy) in enumerate(CROSS_C):
        feats.append((f'cross{i}', [((cx - CROSS_ARM, cy), (cx + CROSS_ARM, cy), CROSS_W / 2), ((cx, cy - CROSS_ARM), (cx, cy + CROSS_ARM), CROSS_W / 2),
                                    ((cx, cy), (cx, cy), 0.8)]))
    mingap, minedge = 1e9, 1e9
    for i in range(len(feats)):
        for (a, b, hw) in feats[i][1]:
            minedge = min(minedge, a[0] - hw, a[1] - hw, S - a[0] - hw, S - a[1] - hw, b[0] - hw, b[1] - hw, S - b[0] - hw, S - b[1] - hw)
        for j in range(i + 1, len(feats)):
            for (a, b, hw) in feats[i][1]:
                for (c, d, hw2) in feats[j][1]:
                    mingap = min(mingap, _seg_seg(a, b, c, d) - hw - hw2)
    return mingap, minedge


# ---------------------------------------------------------------- KiCad file
HEAD = '''(kicad_pcb
\t(version 20260206)
\t(generator "pcbnew")
\t(generator_version "10.0")
\t(general (thickness 1.6) (legacy_teardrops no))
\t(paper "A4")
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(25 "Edge.Cuts" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t)
\t(setup (pad_to_mask_clearance 0))
'''


def gr_line(a, b, layer, w):
    return (f'(gr_line (start {a[0]:.4f} {a[1]:.4f}) (end {b[0]:.4f} {b[1]:.4f}) (stroke (width {w}) (type solid)) '
            f'(layer "{layer}") (uuid "{u()}"))')


def gr_text(txt, p, layer, size):
    return (f'(gr_text "{txt}" (at {p[0]:.4f} {p[1]:.4f} 0) (layer "{layer}") (uuid "{u()}") '
            f'(effects (font (size {size} {size}) (thickness 0.1))))')


def thru_pad(x, y, d, drill, name):
    return (f'(footprint "coupon:{name}" (layer "F.Cu") (uuid "{u()}") (at {x:.4f} {y:.4f}) (attr through_hole) '
            f'(pad "1" thru_hole circle (at 0 0) (size {d} {d}) (drill {drill}) (layers "*.Cu" "*.Mask") (uuid "{u()}")))')


def board_text(rings, placed, labels):
    out = []
    # (d) outline
    c = [(OX, OY), (OX + S, OY), (OX + S, OY + S), (OX, OY + S)]
    for i in range(4): out.append(gr_line(c[i], c[(i + 1) % 4], 'Edge.Cuts', 0.1))
    # (a) track pairs on B.Cu; labels on Dwgs.User only (never copper)
    for b, pos in placed:
        bx, by = block_origin(b, pos)
        for (ax, ay, ex, ey, hw) in b['segs']:
            out.append(gr_line((OX + bx + ax, OY + by + ay), (OX + bx + ex, OY + by + ey), 'B.Cu', round(2 * hw, 4)))
        if labels.get(b['txt']):
            lx, ly = labels[b['txt']]
            out.append(gr_text(b['txt'], (OX + lx, OY + ly), 'Dwgs.User', TEXT_SIZE))
    # (b) via rings on both faces (through pads), (c) crosses on both faces + drill marks
    for (x, y, d) in rings:
        out.append(thru_pad(OX + x, OY + y, d, RING_DRILL, f'VIA_O{d}'))
    for (cx, cy) in CROSS_C:
        for ly in ('F.Cu', 'B.Cu'):
            out.append(gr_line((OX + cx - CROSS_ARM, OY + cy), (OX + cx + CROSS_ARM, OY + cy), ly, CROSS_W))
            out.append(gr_line((OX + cx, OY + cy - CROSS_ARM), (OX + cx, OY + cy + CROSS_ARM), ly, CROSS_W))
        out.append(thru_pad(OX + cx, OY + cy, 1.6, CROSS_DRILL, 'REG_DRILL'))
    return HEAD + '\n'.join('\t' + o for o in out) + '\n)\n'


# ---------------------------------------------------------------- export
def kicad(args, step, fails):
    r = subprocess.run(['kicad-cli'] + args, capture_output=True, text=True)
    if r.returncode != 0:
        fails.append(step); print(f'[FAIL] {step}: rc={r.returncode} {r.stderr.strip()[-300:]}')
        return False
    print(f'[ OK ] {step}')
    return True


def svg_size(path):
    m = re.search(r'<svg[^>]*width="([^"]+)"[^>]*height="([^"]+)"', open(path).read(2000))
    return (m.group(1), m.group(2)) if m else ('?', '?')


def export(fab_dir, run=None):
    """generate the coupon and write the 5 files into fab_dir. `run(args, step)` -> bool lets export_fab reuse its failure tracker."""
    fails = []
    if run is None:
        run = lambda a, s: kicad(a, s, fails)
    lh, ld, rings, placed, labels = best_plan()
    n_h = sum(1 for b, _ in placed if not b['diag']); n_d = len(placed) - n_h
    print(f'coupon: {S:.0f} x {S:.0f} mm; {n_h} horizontal pairs ({len(WIDTHS)} widths x {len(GAPS)} gaps, L={lh} mm), '
          f'{n_d} pairs at 45 deg (widths {D_WIDTHS} x gaps {D_GAPS}, L={ld} mm), {len(rings)} via rings {RINGS} (drill {RING_DRILL}), 2 registration crosses')
    mg, me = verify_layout(rings, placed)
    print(f'layout check: min copper gap between different features {mg:.2f} mm (>= {SEP - 0.1:.1f} required), min copper-to-edge {me:.2f} mm (>= {EDGE_MIN - 0.05:.2f} required)')
    if mg < SEP - 0.1 or me < EDGE_MIN - 0.05:
        raise RuntimeError('coupon layout violates the separation / edge margins')
    print('block map (label: centre x,y mm from the top-left corner of the coupon; d = 45 deg set; <w tenths of mm>/<gap hundredths of mm>):')
    print('  ' + '; '.join(f"{b['txt']}: {block_origin(b, pos)[0]:.1f},{block_origin(b, pos)[1]:.1f}" for b, pos in sorted(placed, key=lambda t: t[0]['txt'])))
    print(f'legend labels placed: {sum(1 for v in labels.values() if v)}/{len(labels)}')
    print(f'coupon brackets profile {DR.PROFILE}: signal {DR.SIG_W} mm / gap {DR.CLR} mm, via O{DR.VIA_D}/{DR.VIA_DR} '
          f'(fixed test values 0.4-0.8 mm tracks, 0.35-0.60 mm gaps, O1.8-2.2 rings; not profile dependent)')
    os.makedirs(fab_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='diy2l_coupon_')
    try:
        pcb = f'{tmp}/etch_test_coupon.kicad_pcb'
        open(pcb, 'w').write(board_text(rings, placed, labels))
        for lay, base, mirror in (('B.Cu', 'etch_test_coupon', False), ('F.Cu', 'etch_test_coupon_F_mirrored', True)):
            layers = f'{lay},Edge.Cuts'
            a = ['pcb', 'export', 'pdf', '-l', layers, '--mode-single', '--black-and-white', '--scale', '1', '--drill-shape-opt', '1']
            if mirror: a.append('--mirror')
            run(a + ['-o', f'{fab_dir}/{base}.pdf', pcb], f'{base}.pdf')
            a = ['pcb', 'export', 'svg', '-l', layers, '--black-and-white', '--page-size-mode', '2', '--drill-shape-opt', '1']
            if mirror: a.append('--mirror')
            run(a + ['-o', f'{fab_dir}/{base}.svg', pcb], f'{base}.svg')
            if os.path.exists(f'{fab_dir}/{base}.svg'):
                wd, ht = svg_size(f'{fab_dir}/{base}.svg')
                print(f'  {base}.svg size attrs: width={wd} height={ht} (expected ~{S:.0f} x {S:.0f} mm)')
        run(['pcb', 'export', 'pdf', '-l', 'B.Cu,Edge.Cuts,Dwgs.User', '--mode-single', '--black-and-white', '--scale', '1', '--drill-shape-opt', '1',
             '-o', f'{fab_dir}/etch_test_coupon_legend.pdf', pcb], 'etch_test_coupon_legend.pdf')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return not fails


if __name__ == '__main__':
    root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else f'{root}/fab'
    sys.exit(0 if export(out) else 1)
