"""Layout, scale, and non-overlap tests for unified 1:1 A4 fabrication PDFs."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parent
FAB = SCRIPTS.parent / 'fab'
sys.path.insert(0, str(SCRIPTS))
import pack_unified_pdfs as pack


def _overlaps(a, b, min_gap_mm=10.0):
    _, ax0, ay0, ax1, ay1 = a
    _, bx0, by0, bx1, by1 = b
    x_gap = max(bx0 - ax1, ax0 - bx1)
    y_gap = max(by0 - ay1, ay0 - by1)
    return max(x_gap, y_gap) < min_gap_mm


class UnifiedPdfTests(unittest.TestCase):
    def test_no_overlap_and_fits_letter_and_a4_margins(self):
        for name, items in (
            ('toner', pack.TONER_ITEMS),
            ('assembly', pack.ASSEMBLY_ITEMS),
        ):
            with self.subTest(sheet=name):
                rects, _ = pack.compute_placed_rects_mm(str(FAB), items)
                for i in range(len(rects)):
                    _, x0, y0, x1, y1 = rects[i]
                    self.assertGreaterEqual(x0, 10.0)
                    self.assertGreaterEqual(y0, 10.0)
                    self.assertLessEqual(x1, 269.0)  # fits inside US Letter (279.4 mm) and A4 (297 mm)
                    self.assertLessEqual(y1, 195.0)  # fits inside A4 (210 mm)
                    for j in range(i + 1, len(rects)):
                        self.assertFalse(
                            _overlaps(rects[i], rects[j], min_gap_mm=10.0),
                            f'{rects[i]} too close to {rects[j]}',
                        )

    def test_unified_pdfs_single_page_a4_landscape_exact_scale(self):
        for fname in ('toner_transfer_unified_1_1.pdf', 'assembly_silkscreen_unified_1_1.pdf'):
            pdf = FAB / fname
            self.assertTrue(pdf.exists(), f'missing {pdf}')
            info = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
            self.assertRegex(info, r'Pages:\s+1\b')
            m = re.search(r'Page size:\s+([\d.]+)\s+x\s+([\d.]+)\s+pts', info)
            self.assertIsNotNone(m, info)
            self.assertAlmostEqual(float(m.group(1)), pack.PAGE_W, delta=0.5)
            self.assertAlmostEqual(float(m.group(2)), pack.PAGE_H, delta=0.5)


if __name__ == '__main__':
    unittest.main()
