"""Sanity tests for diy_rules.py and its wiring into gen_lib.py (run: python3 scripts/test_diy_rules.py).

1. profile table / helper invariants (ring, WCLS, rule names, min_width)
2. gen_lib output for the ACTIVE profile (DIY_PROFILE, default per diy_rules) is byte-identical to the
   project's committed .kicad_pro / .kicad_dru, i.e. the generated project files are in sync with the rules.
   Files are generated into a temp dir; the repo is never modified.
"""
import os, sys, tempfile, importlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diy_rules as R
import gen_lib


def check(ok, msg):
    print(f"[{'PASS' if ok else 'FAIL'}] {msg}")
    return ok


def main():
    res = []
    res.append(check(R.WCLS == [R.SIG_W, R.MID_W, R.HI_W, R.VIA_D], f'WCLS {R.WCLS}'))
    res.append(check((R.VIA_D - R.VIA_DR) / 2 >= R.MIN_RING - 1e-9, f'via ring {(R.VIA_D - R.VIA_DR) / 2:.3f} >= MIN_RING {R.MIN_RING}'))
    res.append(check(R.min_width('/VM') == R.HI_W and R.min_width('+5V') == R.MID_W and R.min_width('/FOO') == R.SIG_W, 'min_width HI/MID/signal'))
    res.append(check(R.fmt(0.5) == '0.5' and R.fmt(1.0) == '1.0' and R.fmt(0.55) == '0.55' and R.fmt(1.8) == '1.8', 'fmt helper'))
    n = R.names()
    res.append(check(n['via_min'] == f'via_min_{R.fmt(R.VIA_D)}mm' and n['signal_track'] == f'signal_track_{R.fmt(R.SIG_W)}mm', f"rule names {n['via_min']}, {n['signal_track']}"))
    prof_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    with tempfile.TemporaryDirectory() as tmp:
        real_out = gen_lib.OUT
        gen_lib.OUT = tmp
        try:
            gen_lib.write_project()
            open(f'{tmp}/{gen_lib.NAME}.kicad_dru', 'w').write(gen_lib.build_dru())
        finally:
            gen_lib.OUT = real_out
        for ext in ('kicad_pro', 'kicad_dru'):
            a = open(f'{tmp}/{gen_lib.NAME}.{ext}', 'rb').read()
            b = open(f'{prof_dir}/{gen_lib.NAME}.{ext}', 'rb').read()
            res.append(check(a == b, f'profile {R.PROFILE}: generated .{ext} byte-identical to the repository file'))
    print(f'{len(res)} checks, {res.count(False)} failures')
    return 1 if False in res else 0


if __name__ == '__main__':
    sys.exit(main())
