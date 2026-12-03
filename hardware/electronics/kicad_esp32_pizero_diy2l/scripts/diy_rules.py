"""Single source of truth for the DIY 2-layer board design rules (toner transfer + FeCl3).

Every script (gen_lib, pcbparse, route_diy2l, audit_norms_diy2l, check_geometry_diy2l, gen_etch_coupon)
reads its numbers from here, so the router, the project/DRU files and the audits can never drift apart.

Profile selection
    env DIY_PROFILE in {BASE, A, B, C}; default is DEFAULT_PROFILE = 'A' (validated: ERC 0, DRC 0/0/0,
    UART <= 45 mm, audit/geometry 0 failures with via_cost=95, fmult=1.15, PF_REPAIR=120).

    profile  SIG_W  CLR   VIA_D  VIA_DR  VIA_HOUSE (audit)  VIA_HOUSE_R (router)
    BASE     0.80   0.60  2.2    0.9     1.50               1.55
    A        0.50   0.45  1.8    0.9     1.30               1.35
    B        0.70   0.50  2.0    0.9     1.40               1.45
    C        0.40   0.33  1.8    0.9     1.30               1.35

Common to all profiles
    MID_W 1.2 / HI_W 1.5 rails, zone clearance 0.6 (kept larger than the track clearance on purpose),
    pad gap 0.55, copper-to-edge 1.0, router grid G 0.254, via target (ADVISORY only) 35.

Usage
    import diy_rules as R            # R.SIG_W, R.CLR, R.min_width(net), R.names(), R.describe()
    from diy_rules import *          # also works (module-level constants only)
"""
import os

DEFAULT_PROFILE = 'A'

# name: (SIG_W, CLR, VIA_D, VIA_DR, VIA_HOUSE, VIA_HOUSE_R)
_PROFILES = {
    'BASE': (0.8, 0.6, 2.2, 0.9, 1.5, 1.55),
    'A': (0.5, 0.45, 1.8, 0.9, 1.3, 1.35),
    'B': (0.7, 0.5, 2.0, 0.9, 1.4, 1.45),
    'C': (0.4, 0.33, 1.8, 0.9, 1.3, 1.35),
}

PROFILE = os.environ.get('DIY_PROFILE', DEFAULT_PROFILE).strip().upper() or DEFAULT_PROFILE
if PROFILE not in _PROFILES:
    raise ValueError(f'DIY_PROFILE={PROFILE!r} unknown; expected one of {sorted(_PROFILES)}')
SIG_W, CLR, VIA_D, VIA_DR, VIA_HOUSE, VIA_HOUSE_R = _PROFILES[PROFILE]

# ---- common to every profile ----
MID_W = 1.2
HI_W = 1.5
ZONE_CLR = 0.6            # DGND pour clearance (deliberately larger than CLR)
ZONE_THERMAL_GAP = 0.6
ZONE_SPOKE = 0.55         # thermal_bridge_width
ZONE_MINW = 0.5           # pour min_thickness
PAD_GAP = 0.55            # pad-to-pad gap rule between different parents
EDGE = 1.0                # copper to board edge
EPS = 0.02                # router safety epsilon
G = 0.254                 # router grid
VIA_TARGET = 35           # ADVISORY via count target (never a failure)
NPTH_CLR = 0.6            # clearance from non-plated mounting holes (not signal-profile dependent)
MIN_RING = 0.4            # minimum via annular ring (VIA_D - VIA_DR) / 2
GAP_FECL3_MIN = 0.40      # minimum real copper-to-copper gap for home etching
MIN_THROUGH_HOLE = 0.85   # project min_through_hole_diameter
MIN_ANNULAR_PROJECT = 0.35  # project min_via_annular_width

# ordered lists keep generated project/DRU files deterministic; the sets are for lookups
HI_LIST = ('/VBAT_RAW', '/VBAT_SW', '/VM', '/VIN_BUCK', '/PGND', '/SW_GND')
MID_LIST = ('+3V3', '+5V', '/MOT_AO1', '/MOT_AO2', '/MOT_BO1', '/MOT_BO2')
HI = set(HI_LIST)
MID = set(MID_LIST)

WCLS = [SIG_W, MID_W, HI_W, VIA_D]   # last = via class


def min_width(net):
    """minimum track width required for a net (HI rails / MID rails / signal)"""
    return HI_W if net in HI else (MID_W if net in MID else SIG_W)


def fmt(v):
    """compact number for rule names: 0.5 -> '0.5', 1.0 -> '1.0', 0.55 -> '0.55', 1.80 -> '1.8'"""
    s = f'{v:.4f}'.rstrip('0')
    if s.endswith('.'):
        s += '0'
    return s


def names():
    """DRU rule names generated from the constants (the audit looks them up by these names)"""
    return {
        'via_min': f'via_min_{fmt(VIA_D)}mm',
        'via_min_drill': f'via_min_drill_{fmt(VIA_DR)}mm',
        'pad_gap': f'pad_gap_{fmt(PAD_GAP)}mm',
        'copper_edge': f'copper_edge_{fmt(EDGE)}mm',
        'power_track': f'power_track_{fmt(HI_W)}mm',
        'logic_power_motor': f'logic_power_motor_{fmt(MID_W)}mm',
        'signal_track': f'signal_track_{fmt(SIG_W)}mm',
        'no_front': 'no_front_track_on_pad',
        'no_back': 'no_back_track_on_bottom_pad',
    }


def describe():
    return (f'profile {PROFILE}: signal {fmt(SIG_W)} / clearance {fmt(CLR)} mm, rails {fmt(MID_W)}/{fmt(HI_W)} mm, '
            f'via O{fmt(VIA_D)}/drill {fmt(VIA_DR)} (ring {fmt((VIA_D - VIA_DR) / 2)}), via-to-housing {fmt(VIA_HOUSE)} audit / '
            f'{fmt(VIA_HOUSE_R)} router, zone clearance {fmt(ZONE_CLR)}')


if __name__ == '__main__':
    print(describe())
    print('WCLS', WCLS)
    print(names())
