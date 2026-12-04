"""Fab bundle exporter for the DIY 2-layer board (kicad-cli 10.x). Usage: python3 -I export_fab.py [root]"""
import os, sys, math, glob, shutil, subprocess, csv, tempfile, re, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbparse as PP
import gen_etch_coupon
import pack_unified_pdfs

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
NAME = PP.NAME
PCB = f'{ROOT}/{NAME}.kicad_pcb'
FAB = f'{ROOT}/fab'
fails = []


def run(args, step):
    r = subprocess.run(['kicad-cli'] + args, capture_output=True, text=True)
    if r.returncode != 0:
        fails.append(step); print(f'[FAIL] {step}: rc={r.returncode} {r.stderr.strip()[-300:]}')
        return False
    print(f'[ OK ] {step}')
    return True


def u():
    return str(uuid.uuid4())


def gr_line(a, b, layer='Dwgs.User', w=0.15):
    return f'(gr_line (start {a[0]:.4f} {a[1]:.4f}) (end {b[0]:.4f} {b[1]:.4f}) (stroke (width {w}) (type solid)) (layer "{layer}") (uuid "{u()}"))'


def gr_text(txt, p, layer='F.SilkS', size=1.0):
    return (f'(gr_text "{txt}" (at {p[0]:.4f} {p[1]:.4f} 0) (layer "{layer}") (uuid "{u()}") '
            f'(effects (font (size {size} {size}) (thickness 0.15)) (justify left)))')


def gr_circle(c, r, layer='Dwgs.User', w=0.15, fill='no'):
    return f'(gr_circle (center {c[0]:.4f} {c[1]:.4f}) (end {c[0] + r:.4f} {c[1]:.4f}) (stroke (width {w}) (type solid)) (fill {fill}) (layer "{layer}") (uuid "{u()}"))'


def with_extras(extra, dest, edge_only=False):
    txt = open(PCB).read()
    if edge_only:
        import sexp
        head = txt[:txt.index('\t(footprint ')]
        # KiCad's save-board reformats shapes across lines; parse their structure.
        body = [sexp.dumps(item) for item in sexp.parse(txt)
                if isinstance(item, list) and item[0] in ('gr_line', 'gr_arc')
                and sexp.find1(item, 'layer') == ['layer', 'Edge.Cuts']]
        txt = head + '\n'.join(body) + '\n' + '\n'.join(extra) + '\n)\n'
    else:
        txt = txt.rstrip()[:-1] + '\n' + '\n'.join(extra) + '\n)\n'
    open(dest, 'w').write(txt)


def crosshairs(b):
    """Registration crosses and 1.0 mm pilot dots at the four internal M3 centres."""
    out = []
    for ref in ('H1', 'H2', 'H3', 'H4'):
        cx, cy = b.fps[ref]['x'], b.fps[ref]['y']
        out.append(gr_line((cx - 2, cy), (cx + 2, cy))); out.append(gr_line((cx, cy - 2), (cx, cy + 2)))
        out.append(gr_circle((cx, cy), 0.5, w=0.001, fill='yes'))
    return out


def main():
    os.makedirs(FAB, exist_ok=True)
    # Persist copper fills before any export or derived board reads the source.
    if not run(['pcb', 'drc', '--refill-zones', '--save-board',
                '-o', f'{FAB}/drc.rpt', PCB], 'refill/save zones'):
        sys.exit(1)
    b = PP.Board(ROOT)
    x0, x1, y0, y1 = b.bbox
    print(f'board {x1 - x0:.2f} x {y1 - y0:.2f} mm, vias {len(b.vias)}, segments {len(b.segs)}')
    tmp = tempfile.mkdtemp(prefix='diy2l_')
    # ---- gerbers + drill
    gd = f'{FAB}/gerbers'; shutil.rmtree(gd, ignore_errors=True); os.makedirs(gd)
    run(['pcb', 'export', 'gerbers', '-l', 'F.Cu,B.Cu,Edge.Cuts', '-o', gd + '/', PCB], 'gerbers')
    run(['pcb', 'export', 'drill', '--format', 'excellon', '--generate-map', '--map-format', 'pdf', '-o', gd + '/', PCB], 'drill')
    for f in os.listdir(gd):   # normalise extensions requested by the spec
        for old, new in (('-F_Cu.gbr', '-F_Cu.gtl'), ('-B_Cu.gbr', '-B_Cu.gbl'), ('-Edge_Cuts.gbr', '-Edge_Cuts.gm1')):
            if f.endswith(old): os.replace(f'{gd}/{f}', f'{gd}/{f[:-len(old)]}{new}')
    print('gerber dir:', sorted(os.listdir(gd)))
    # ---- toner transfer sheets (1:1, crosshairs on Dwgs.User)
    cp = f'{tmp}/toner.kicad_pcb'
    with_extras(crosshairs(b), cp)
    for lay, base, mirror in (('B.Cu', 'B_Cu_toner_transfer', False), ('F.Cu', 'F_Cu_toner_transfer_mirrored', True)):
        layers = f'{lay},Edge.Cuts,Dwgs.User'
        a = ['pcb', 'export', 'pdf', '-l', layers, '--mode-single', '--black-and-white', '--scale', '1', '--drill-shape-opt', '1']
        if mirror: a.append('--mirror')
        run(a + ['-o', f'{FAB}/{base}.pdf', cp], f'{base}.pdf')
        a = ['pcb', 'export', 'svg', '-l', layers, '--black-and-white', '--page-size-mode', '2', '--drill-shape-opt', '1']
        if mirror: a.append('--mirror')
        run(a + ['-o', f'{FAB}/{base}.svg', cp], f'{base}.svg')
        svg = f'{FAB}/{base}.svg'
        if os.path.exists(svg):
            m = re.search(r'<svg[^>]*width="([^"]+)"[^>]*height="([^"]+)"', open(svg).read(2000))
            print(f'  {base}.svg size attrs: width={m.group(1) if m else "?"} height={m.group(2) if m else "?"} (board+crosshair frame expected ~{x1 - x0 + 10:.0f} x {y1 - y0 + 10:.0f} mm)')
    # ---- assembly silk: vias numbered V1..Vk, polarity marks
    order = sorted(range(len(b.vias)), key=lambda i: (round(b.vias[i]['y'], 2), b.vias[i]['x']))
    extra = []
    vlines = ['V# | Net | X mm | Y mm | Drill | Pad']
    for n, i in enumerate(order, 1):
        v = b.vias[i]
        extra.append(gr_text(f'V{n}', (v['x'] + 1.3, v['y'] - 0.3), 'F.SilkS', 0.9))
        vlines.append(f"V{n} | {v['net']} | {v['x'] - x0:.2f} | {v['y'] - y0:.2f} | {v['drill']:.2f} | {v['size']:.2f}")
    for ref in ('C1', 'C2', 'C3', 'C10'):
        for p in b.pads:
            if p['ref'] == ref and p['pin'] in ('1', '2'):
                extra.append(gr_text('+' if p['pin'] == '1' else '-', (p['x'] - 0.5, p['y'] - 2.6), 'F.SilkS', 1.2))
    extra += crosshairs(b)
    ap = f'{tmp}/assembly.kicad_pcb'
    with_extras(extra, ap)
    run(['pcb', 'export', 'pdf', '-l', 'F.Silkscreen,F.Fab,Edge.Cuts,Dwgs.User', '--mode-single', '--black-and-white', '--scale', '1',
         '-o', f'{FAB}/F_Silkscreen_assembly.pdf', ap], 'F_Silkscreen_assembly.pdf')
    run(['pcb', 'export', 'pdf', '-l', 'B.Silkscreen,B.Fab,Edge.Cuts,Dwgs.User', '--mode-single', '--black-and-white', '--mirror', '--scale', '1',
         '-o', f'{FAB}/B_Silkscreen_assembly.pdf', ap], 'B_Silkscreen_assembly.pdf')
    open(f'{FAB}/VIAS.txt', 'w').write('\n'.join(vlines) + '\n')
    print(f'[ OK ] VIAS.txt ({len(b.vias)} vias, origin = board top-left corner)')
    # ---- MDF drill template 1:1
    holes = [(f['x'], f['y']) for r, f in b.fps.items() if r.startswith('H')]
    hxs = sorted(set(round(x, 2) for x, _ in holes)); hys = sorted(set(round(y, 2) for _, y in holes))
    print(f'[ OK ] MDF hole pattern: dx={hxs[-1] - hxs[0]:.2f} mm x dy={hys[-1] - hys[0]:.2f} mm')
    ex = []
    for (hx, hy) in holes:
        ex.append(gr_circle((hx, hy), 1.6)); ex.append(gr_line((hx - 3, hy), (hx + 3, hy))); ex.append(gr_line((hx, hy - 3), (hx, hy + 3)))
    mp = f'{tmp}/mdf.kicad_pcb'
    with_extras(ex, mp, edge_only=True)
    run(['pcb', 'export', 'pdf', '-l', 'Edge.Cuts,Dwgs.User', '--mode-single', '--black-and-white', '--scale', '1',
         '-o', f'{FAB}/MDF_drill_template_1_1.pdf', mp], 'MDF_drill_template_1_1.pdf')
    # ---- BOM
    groups = {}
    for ref, f in b.fps.items():
        if ref.startswith('H'): continue
        prop = {p[1]: p[2] for p in __import__('sexp').find(__import__('sexp').find(b.t, 'footprint')[0], 'property')} if False else None
    import sexp
    vals = {}
    for fp in sexp.find(b.t, 'footprint'):
        d = {p[1]: p[2] for p in sexp.find(fp, 'property')}
        vals[d['Reference']] = (d.get('Value', ''), fp[1].split(':')[-1])
    for ref, (val, fpn) in vals.items():
        groups.setdefault((val, fpn), []).append(ref)
    rows = [['Ref', 'Qty', 'Part', 'Value', 'Footprint', 'Mounting/Notes']]
    for (val, fpn), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        refs = sorted(refs, key=lambda r: (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0)))
        note = 'DIY wire-bridge / hand-drill' if not refs[0].startswith(('U', 'J')) else ('socketed module' if refs[0].startswith('U') else 'screw terminal 5.08 mm' if 'Terminal' in fpn else 'pin header')
        rows.append([' '.join(refs), len(refs), fpn.split('_')[0], val, fpn, note])
    rows += [
        ['U1', 1, 'Header', '2.54 mm female pin header socket (espadines hembra) 2x 1x15', 'for DOIT ESP32 DevKitV1 30P', 'solder on B.Cu side; module plugs in'],
        ['U2', 1, 'Header', '2.54 mm female pin header socket 2x 1x8', 'for TB6612FNG module', 'espadines hembra'],
        ['U3', 1, 'Header', '2.54 mm female pin header socket 4x 1x1 (or 2x 1x2)', 'for MP1584EN buck module', 'espadines hembra'],
        ['U4', 1, 'Header', '2.54 mm female pin header socket 1x8 (mounted B.Cu, solder F.Cu)', 'for MPU6050 GY-521 chip-up', 'espadines hembra B.Cu'],
        ['U6', 1, 'Header', '2.54 mm female 2x20 socket, 8.5 mm tall (Face-Down)', 'for Raspberry Pi Zero 2 W Face-Down', 'espadines hembra'],
        ['U1-U6 modules', 5, 'Header', '2.54 mm male pin header (break-away) for module pins that ship without header', 'pin header male', 'espadines macho'],
        ['J5 J6', 2, 'Header', '2.54 mm pin header 1x6 (CJVL53L0XV2 ToF, mounted B.Cu, solder F.Cu)', 'PinHeader_1x06_P2.54mm_Vertical', 'espadines B.Cu'],
        ['J9', 1, 'Header', '2.54 mm male pin header 1x7 (GPIO expansion)', 'PinHeader_1x07_P2.54mm_Vertical', 'espadines macho'],
        ['J1 J2 J3 J4', 4, 'Terminal', 'KF301 2-pin screw terminal 5.08 mm (bornera)', 'TerminalBlock 5.08 mm', 'borneras'],
        ['F1', 1, 'Fuse clip', '5x20 mm fuse holder clips (pair) + fuse', 'AJV_Fuse_5x20mm_P17_78', ''],
        ['H1-H4', 4, 'Standoff', 'M3 standoff + screw', '', 'corner holes 3.2 mm'],
        ['wire-vias', len(b.vias), 'Wire', 'tinned 0.8 mm wire soldered both sides (drill 0.9 mm)', 'see VIAS.txt', 'DIY via']]
    with open(f'{FAB}/bom.csv', 'w', newline='') as f: csv.writer(f).writerows(rows)
    print(f'[ OK ] bom.csv ({len(rows) - 1} lines)')
    # ---- etch / registration test coupon (30 x 30 mm, fixed test values, not profile dependent); failures are tracked via run()
    gen_etch_coupon.export(FAB, run=run)
    # ---- unified 1:1 A4 sheets (toner transfer + assembly silkscreen)
    pack_unified_pdfs.export_all(FAB)
    # ---- STEP + renders (need filled zones saved in the board)
    if not run(['pcb', 'export', 'step', '--force', '--subst-models', '--no-dnp', '-o', f'{FAB}/{NAME}.step', PCB], 'step'):
        run(['pcb', 'export', 'step', '--force', '--board-only', '-o', f'{FAB}/{NAME}.step', PCB], 'step(board-only)')
    for side in ('top', 'bottom'):
        run(['pcb', 'render', '--side', side, '--width', '1400', '--height', '2200', '--quality', 'basic', '-o', f'{FAB}/board_{side}.png', PCB], f'board_{side}.png')
    shutil.rmtree(tmp, ignore_errors=True)
    print('\nfiles:')
    for p in sorted(glob.glob(f'{FAB}/**/*', recursive=True)):
        if os.path.isfile(p): print(f'  {os.path.relpath(p, ROOT)}  {os.path.getsize(p)} B')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
