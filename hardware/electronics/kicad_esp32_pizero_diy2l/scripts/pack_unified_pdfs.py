"""Compose 1:1 vector A4-landscape unified fabrication sheets without overlap.

Usage: python3 pack_unified_pdfs.py [fab_dir]
"""
import os
import re
import subprocess
import sys
import tempfile

MM = 72.0 / 25.4
PAGE_W_MM = 297.0
PAGE_H_MM = 210.0
PAGE_W = PAGE_W_MM * MM
PAGE_H = PAGE_H_MM * MM

_EPS_PROLOGUE = (
    '%!PS-Adobe-3.0',
    f'<< /PageSize [{PAGE_W:.3f} {PAGE_H:.3f}] >> setpagedevice',
    '/BeginEPSF { /b4_Inc_state save def /dict_count countdictstack def '
    '/op_count count 1 sub def userdict begin /showpage { } def 0 setgray '
    '0 setlinecap 1 setlinewidth 0 setlinejoin 10 setmiterlimit [ ] 0 setdash '
    'newpath /languagelevel where { pop languagelevel 1 ne '
    '{ false setstrokeadjust false setoverprint } if } if } bind def',
    '/EndEPSF { count op_count sub { pop } repeat countdictstack dict_count sub '
    '{ end } repeat b4_Inc_state restore } bind def',
)

TONER_ITEMS = (
    ('B_Cu_toner_transfer.pdf', 12.0, 30.0, 'B.Cu (SIN ESPEJAR)'),
    ('F_Cu_toner_transfer_mirrored.pdf', 124.0, 30.0, 'F.Cu (ESPEJADA)'),
    ('etch_test_coupon.pdf', 236.0, 115.0, 'CUPON FeCl3 B.Cu'),
    ('etch_test_coupon_F_mirrored.pdf', 236.0, 65.0, 'CUPON F.Cu ESP.'),
)

ASSEMBLY_ITEMS = (
    ('F_Silkscreen_assembly.pdf', 12.0, 30.0, 'F.Silkscreen (CARA SUPERIOR)'),
    ('B_Silkscreen_assembly.pdf', 124.0, 30.0, 'B.Silkscreen (INFERIOR ESPEJADA)'),
    ('etch_test_coupon_legend.pdf', 236.0, 115.0, 'LEYENDA CUPON FeCl3'),
)


def measure_pdf_bbox(pdf_path):
    """Return rendered (x0, y0, x1, y1) bounding box in PDF points at 1:1 scale."""
    res = subprocess.run(
        ['gs', '-q', '-dNOPAUSE', '-dBATCH', '-sDEVICE=bbox', pdf_path],
        capture_output=True, text=True, check=True,
    )
    m = re.search(
        r'%%HiResBoundingBox:\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)',
        res.stderr,
    )
    if not m:
        m = re.search(
            r'%%BoundingBox:\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)',
            res.stderr,
        )
    if not m:
        raise RuntimeError(f'Cannot determine Ghostscript bbox for {pdf_path}')
    return tuple(float(v) for v in m.groups())


def compute_placed_rects_mm(fab_dir, items):
    """Return placed (name, x0_mm, y0_mm, x1_mm, y1_mm) rectangles and point bboxes."""
    rects = []
    bboxes = []
    for fname, tx_mm, ty_mm, _label in items:
        bbox = measure_pdf_bbox(os.path.join(fab_dir, fname))
        w_mm = (bbox[2] - bbox[0]) / MM
        h_mm = (bbox[3] - bbox[1]) / MM
        rects.append((fname, tx_mm, ty_mm, tx_mm + w_mm, ty_mm + h_mm))
        bboxes.append(bbox)
    return rects, bboxes


def build_unified_pdf(fab_dir, items, out_name, footer_text, ruler=False):
    """Compose `items` onto one 1:1 A4-landscape vector PDF inside `fab_dir`."""
    out_path = os.path.join(fab_dir, out_name)
    _rects, bboxes = compute_placed_rects_mm(fab_dir, items)
    ps_parts = list(_EPS_PROLOGUE)

    with tempfile.TemporaryDirectory(prefix='diy2l_pack_') as tmp:
        for idx, ((fname, tx_mm, ty_mm, label), bbox) in enumerate(zip(items, bboxes)):
            src_pdf = os.path.join(fab_dir, fname)
            eps_path = os.path.join(tmp, f'item_{idx}.eps')
            subprocess.run(
                ['gs', '-q', '-dNOPAUSE', '-dBATCH', '-sDEVICE=eps2write',
                 f'-sOutputFile={eps_path}', src_pdf],
                check=True,
            )
            bx0, by0, _bx1, by1 = bbox
            eps_body = open(eps_path, 'r', errors='ignore').read()
            ps_parts.append('BeginEPSF')
            ps_parts.append(f'{tx_mm * MM - bx0:.4f} {ty_mm * MM - by0:.4f} translate')
            ps_parts.append(eps_body)
            ps_parts.append('EndEPSF')
            label_y = (ty_mm * MM) + (by1 - by0) + (4.0 * MM)
            ps_parts.append(
                f'/Helvetica-Bold findfont {3.2 * MM:.2f} scalefont setfont '
                f'0 setgray {tx_mm * MM:.2f} {label_y:.2f} moveto ({label}) show'
            )

        ps_parts.append(f'/Helvetica findfont {2.6 * MM:.2f} scalefont setfont 0 setgray')
        ps_parts.append(f'{12.0 * MM:.2f} {18.0 * MM:.2f} moveto ({footer_text}) show')
        if ruler:
            ps_parts.append(
                f'0.3 setlinewidth {12.0 * MM:.2f} {11.0 * MM:.2f} moveto '
                f'{112.0 * MM:.2f} {11.0 * MM:.2f} lineto stroke'
            )
            for k in range(11):
                xk = (12.0 + k * 10.0) * MM
                th = (4.0 if k in (0, 5, 10) else 2.2) * MM
                ps_parts.append(
                    f'{xk:.2f} {11.0 * MM:.2f} moveto {xk:.2f} {11.0 * MM + th:.2f} lineto stroke'
                )
        ps_parts.append('showpage')

        ps_path = os.path.join(tmp, 'sheet.ps')
        open(ps_path, 'w').write('\n'.join(ps_parts))
        subprocess.run(
            ['gs', '-q', '-dNOPAUSE', '-dBATCH', '-sDEVICE=pdfwrite',
             '-dAutoRotatePages=/None',
             f'-dDEVICEWIDTHPOINTS={PAGE_W:.3f}',
             f'-dDEVICEHEIGHTPOINTS={PAGE_H:.3f}',
             '-dFIXEDMEDIA', f'-sOutputFile={out_path}', ps_path],
            check=True,
        )
    print(f'[ OK ] {out_name}')
    return out_path


def export_all(fab_dir):
    """Generate both 1:1 unified print sheets in `fab_dir`."""
    build_unified_pdf(
        fab_dir,
        TONER_ITEMS,
        'toner_transfer_unified_1_1.pdf',
        'AJV-PiZero v3.2 DIY2L  |  IMPRIMIR AL 100% / SIN ESCALAR  |  CALIBRACION: BARRA = 100.0 mm EXACTOS',
        ruler=True,
    )
    build_unified_pdf(
        fab_dir,
        ASSEMBLY_ITEMS,
        'assembly_silkscreen_unified_1_1.pdf',
        'AJV-PiZero v3.2 DIY2L  |  GUIA DE ARMADO / SERIGRAFIA 1:1  |  NO USAR PARA PLANCHADO',
        ruler=False,
    )


if __name__ == '__main__':
    root = os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    )
    fab = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(root, 'fab')
    export_all(fab)
