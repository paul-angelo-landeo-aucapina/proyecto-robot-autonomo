"""Independent probes for the saved-fill export boundary and MDF outline."""
import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
with patch.object(sys, "argv", [__file__]):
    import export_fab as e
import sexp


class PipelineRegression(unittest.TestCase):
    def test_preflight_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            pcb = Path(tmp) / "board.kicad_pcb"
            pcb.write_bytes(b"unchanged source")
            before = hashlib.sha256(pcb.read_bytes()).digest()
            for rc in (0, 2, 5):
                with self.subTest(rc=rc):
                    out = io.StringIO()
                    result = subprocess.CompletedProcess([], rc, "", "probe refusal")
                    with (
                        patch.object(e, "PCB", str(pcb)),
                        patch.object(e, "FAB", tmp),
                        patch.object(e, "fails", []),
                        patch.object(e.subprocess, "run", return_value=result) as cli,
                        patch.object(e.PP, "Board", side_effect=RuntimeError("boundary")) as board,
                        patch.object(e.shutil, "rmtree") as delete,
                        contextlib.redirect_stdout(out),
                    ):
                        with self.assertRaises(RuntimeError if rc == 0 else SystemExit) as err:
                            e.main()
                        self.assertEqual(cli.call_args.args[0], [
                            "kicad-cli", "pcb", "drc", "--refill-zones", "--save-board",
                            "-o", tmp + "/drc.rpt", str(pcb),
                        ])
                        self.assertEqual(board.call_count, int(rc == 0))
                        delete.assert_not_called()
                        if rc:
                            self.assertEqual(err.exception.code, 1)
                            self.assertEqual(
                                out.getvalue(), f"[FAIL] refill/save zones: rc={rc} probe refusal\n",
                            )
                        else:
                            self.assertEqual(out.getvalue(), "[ OK ] refill/save zones\n")
                    self.assertEqual(hashlib.sha256(pcb.read_bytes()).digest(), before)

    def test_outline_serialization(self):
        shapes = [
            f'(gr_line (start {i} 0) (end {i} 1) (layer "Edge.Cuts"))'
            for i in range(4)
        ]
        shapes += [
            f'(gr_arc (start {i} 0) (mid {i} 1) (end {i} 2) (layer "Edge.Cuts"))'
            for i in range(4)
        ]
        body = "\n".join(shapes)
        expected = sexp.parse("(root " + body + ")")[1:]
        with tempfile.TemporaryDirectory() as tmp:
            pcb = Path(tmp) / "in.kicad_pcb"
            dest = Path(tmp) / "out.kicad_pcb"
            for text in (body, body.replace(") (", ")\n(")):
                pcb.write_text('(kicad_pcb\n\t(footprint "probe")\n' + text + "\n)")
                with patch.object(e, "PCB", str(pcb)):
                    e.with_extras([], str(dest), edge_only=True)
                self.assertEqual(sexp.parse(dest.read_text())[1:], expected)


if __name__ == "__main__":
    unittest.main()
