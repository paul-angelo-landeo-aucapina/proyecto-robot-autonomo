"""Regression tests for saving copper fills before any fabrication export."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import mock_open, patch

import textwrap


SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("export_fab", SCRIPTS / "export_fab.py")
export_fab = importlib.util.module_from_spec(spec)
with patch.object(sys, "argv", [str(SCRIPTS / "export_fab.py")]):
    spec.loader.exec_module(export_fab)


class StopAfterRefill(Exception):
    """Stop a successful preflight before performing any actual export."""


class ExportPreflightTests(unittest.TestCase):
    def setUp(self):
        export_fab.fails.clear()
        self.command = [
            "pcb", "drc", "--refill-zones", "--save-board",
            "-o", f"{export_fab.FAB}/drc.rpt", export_fab.PCB,
        ]

    def test_refill_failure_aborts_before_reading_or_replacing_outputs(self):
        with (
            patch.object(export_fab.os, "makedirs"),
            patch.object(export_fab, "run", return_value=False) as run,
            patch.object(export_fab.PP, "Board") as board,
            patch.object(export_fab.shutil, "rmtree") as remove,
            patch.object(export_fab.gen_etch_coupon, "export") as coupon,
        ):
            with self.assertRaises(SystemExit) as stopped:
                export_fab.main()
            self.assertEqual(stopped.exception.code, 1)
            run.assert_called_once_with(self.command, "refill/save zones")
            board.assert_not_called()
            remove.assert_not_called()
            coupon.assert_not_called()

    def test_saved_refill_precedes_board_read_and_all_exports(self):
        events = []
        with (
            patch.object(export_fab.os, "makedirs"),
            patch.object(
                export_fab, "run",
                side_effect=lambda *args: events.append(args) or True,
            ),
            patch.object(
                export_fab.PP, "Board", side_effect=StopAfterRefill,
            ),
        ):
            with self.assertRaises(StopAfterRefill):
                export_fab.main()
        self.assertEqual(events, [(self.command, "refill/save zones")])

    def test_run_preserves_nonzero_status_and_reports_failure(self):
        result = subprocess.CompletedProcess([], 5, "", "cannot save board")
        output = io.StringIO()
        with (
            patch.object(export_fab.subprocess, "run", return_value=result) as run,
            contextlib.redirect_stdout(output),
        ):
            self.assertFalse(export_fab.run(self.command, "refill/save zones"))
        run.assert_called_once_with(
            ["kicad-cli"] + self.command, capture_output=True, text=True,
        )
        self.assertEqual(export_fab.fails, ["refill/save zones"])
        self.assertIn("[FAIL] refill/save zones: rc=5 cannot save board", output.getvalue())

    def test_drill_template_keeps_outline_after_kicad_multiline_save(self):
        source = textwrap.dedent('''\
            (kicad_pcb (version 20260101)
            \t(footprint "test" (layer "F.Cu"))
            \t(gr_line
                (start 0 0)
                (end 10 0)
                (stroke (width 0.05) (type solid))
                (layer "Edge.Cuts")
                (uuid "line-id")
            )
            \t(gr_line (start 1 1) (end 2 2) (layer "Dwgs.User") (uuid "other"))
            \t(gr_arc
                (start 10 0) (mid 11 1) (end 10 2)
                (stroke (width 0.05) (type solid))
                (layer "Edge.Cuts")
                (uuid "arc-id")
            )
            )
        ''')
        import sexp
        expected = [
            item for item in sexp.parse(source)
            if isinstance(item, list) and item[0] in ("gr_line", "gr_arc")
            and sexp.find1(item, "layer") == ["layer", "Edge.Cuts"]
        ]
        for data in (source, source.replace("\n", " ")):
            # Retain the header delimiter used by the existing derived-board helper.
            with self.subTest(multiline=data == source):
                opened = mock_open(read_data=data)
                with patch("builtins.open", opened):
                    export_fab.with_extras([], "unused-output", edge_only=True)
                output = opened().write.call_args.args[0]
                actual = [
                    item for item in sexp.parse(output)
                    if isinstance(item, list) and item[0] in ("gr_line", "gr_arc")
                ]
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
