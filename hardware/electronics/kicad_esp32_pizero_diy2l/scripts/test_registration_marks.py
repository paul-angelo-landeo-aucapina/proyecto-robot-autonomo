"""Registration marks at H1-H4: internal placement and front/back mirror symmetry."""
from collections import Counter
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("export_fab", SCRIPTS / "export_fab.py")
export_fab = importlib.util.module_from_spec(spec)
with patch.object(sys, "argv", [str(SCRIPTS / "export_fab.py")]):
    spec.loader.exec_module(export_fab)
import pcbparse
import sexp


def _round(value, places=6):
    return round(float(value), places)


def _pilot_dots(svg_path):
    root = ET.parse(svg_path).getroot()
    return {
        (_round(circle.get("cx")), _round(circle.get("cy")))
        for circle in root.iter()
        if circle.tag.endswith("circle")
        and 0.499 <= float(circle.get("r", "0")) <= 0.502
    }


class RegistrationMarks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = pcbparse.Board(str(SCRIPTS.parent))
        cls.x0, cls.x1, cls.y0, cls.y1 = cls.board.bbox
        cls.holes = {
            (_round(cls.board.fps[ref]["x"]), _round(cls.board.fps[ref]["y"]))
            for ref in ("H1", "H2", "H3", "H4")
        }

    def test_marks_are_internal_and_use_the_four_m3_centres(self):
        self.assertAlmostEqual(self.x1 - self.x0, 100.0, places=6)
        self.assertAlmostEqual(self.y1 - self.y0, 150.0, places=6)
        shapes = sexp.parse("(marks " + "\n".join(export_fab.crosshairs(self.board)) + ")")
        lines = sexp.find(shapes, "gr_line")
        dots = sexp.find(shapes, "gr_circle")
        self.assertEqual(len(lines), 8)
        self.assertEqual(len(dots), 4)

        line_centres = []
        for line in lines:
            start = tuple(map(float, sexp.find1(line, "start")[1:3]))
            end = tuple(map(float, sexp.find1(line, "end")[1:3]))
            line_centres.append((_round((start[0] + end[0]) / 2), _round((start[1] + end[1]) / 2)))
            for x, y in (start, end):
                self.assertTrue(self.x0 < x < self.x1 and self.y0 < y < self.y1)
            self.assertAlmostEqual(abs(start[0] - end[0]) + abs(start[1] - end[1]), 4.0)
        self.assertEqual(Counter(line_centres), Counter({hole: 2 for hole in self.holes}))

        dot_centres = set()
        for dot in dots:
            centre = tuple(_round(v) for v in sexp.find1(dot, "center")[1:3])
            edge = tuple(map(float, sexp.find1(dot, "end")[1:3]))
            dot_centres.add(centre)
            self.assertTrue(self.x0 < centre[0] < self.x1 and self.y0 < centre[1] < self.y1)
            self.assertAlmostEqual(((edge[0] - centre[0]) ** 2 + (edge[1] - centre[1]) ** 2) ** 0.5, 0.5)
            self.assertEqual(sexp.find1(dot, "fill")[1], "yes")
            self.assertEqual(sexp.find1(dot, "layer")[1], "Dwgs.User")
        self.assertEqual(dot_centres, self.holes)

        local = {(_round(x - self.x0), _round(y - self.y0)) for x, y in self.holes}
        self.assertEqual(local, {(13.0, 26.0), (87.0, 26.0), (13.0, 132.0), (87.0, 132.0)})
        self.assertEqual({(_round(100.0 - x), y) for x, y in local}, local)

    def test_rendered_sheets_have_the_same_mirrored_centres(self):
        back = _pilot_dots(SCRIPTS.parent / "fab" / "B_Cu_toner_transfer.svg")
        front = _pilot_dots(SCRIPTS.parent / "fab" / "F_Cu_toner_transfer_mirrored.svg")
        expected = {
            (_round(x - self.x0), _round(y - self.y0)) for x, y in self.holes
        }
        self.assertEqual(back, expected)
        self.assertEqual(len(front), 4)
        page_width, page_height = 99.9998, 149.9870
        self.assertTrue(all(0 < x < page_width and 0 < y < page_height for x, y in front))
        # KiCad writes a 99.9998 mm page for nominal 100 mm artwork. The artwork is
        # exactly symmetric about that declared page width; the nominal 100 mm
        # reflection leaves the documented 0.0002 mm page-size rounding offset.
        self.assertEqual({(_round(page_width - x), y) for x, y in front}, back)
        nominal = sorted((100.0 - x, y) for x, y in front)
        reference = sorted(back)
        nominal_delta = max(
            abs(fx - bx) + abs(fy - by)
            for (fx, fy), (bx, by) in zip(nominal, reference)
        )
        self.assertLessEqual(nominal_delta, 0.001)


if __name__ == "__main__":
    unittest.main()
