#!/usr/bin/env python3
"""Build labeled TinyML training datasets for dual-ToF obstacle avoidance and phone route following."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Sequence

import numpy as np

CLASS_NAMES = ("FOLLOW_ROUTE", "CAUTION_SLOW", "AVOID_TURN", "EMERGENCY_STOP")
FEATURE_NAMES = (
    "tof_front_norm",
    "tof_rear_norm",
    "d_tof_front_dt",
    "d_tof_rear_dt",
    "tof_front_min3",
    "sin_heading_err",
    "cos_heading_err",
    "route_speed_norm",
)

MAX_TOF_MM = 2000.0
MAX_RATE_MMS = 1200.0
CRITICAL_FRONT_MM = 90.0
AVOID_FRONT_MM = 200.0
CAUTION_FRONT_MM = 420.0
SAFE_REAR_MM = 120.0


def encode_features(
    tof_front_mm: float,
    tof_rear_mm: float,
    d_front_mms: float,
    d_rear_mms: float,
    tof_front_min3_mm: float,
    heading_err_deg: float,
    route_speed_norm: float,
) -> np.ndarray:
    """Encode raw ToF + phone route telemetry into the 8 normalized model inputs."""
    f_front = float(np.clip(tof_front_mm, 20.0, MAX_TOF_MM)) / MAX_TOF_MM
    f_rear = float(np.clip(tof_rear_mm, 20.0, MAX_TOF_MM)) / MAX_TOF_MM
    df = float(np.clip(d_front_mms, -MAX_RATE_MMS, MAX_RATE_MMS)) / MAX_RATE_MMS
    dr = float(np.clip(d_rear_mms, -MAX_RATE_MMS, MAX_RATE_MMS)) / MAX_RATE_MMS
    f_min3 = float(np.clip(tof_front_min3_mm, 20.0, MAX_TOF_MM)) / MAX_TOF_MM
    rad = math.radians(heading_err_deg)
    spd = float(np.clip(route_speed_norm, 0.0, 1.0))
    return np.array(
        [f_front, f_rear, df, dr, f_min3, math.sin(rad), math.cos(rad), spd],
        dtype=np.float32,
    )


def label_navigation_state(
    tof_front_mm: float,
    tof_rear_mm: float,
    d_front_mms: float,
    tof_front_min3_mm: float,
    route_speed_norm: float,
) -> int:
    """Assign ground-truth navigation state from physical clearance and closing speed."""
    eff_front = min(tof_front_mm, tof_front_min3_mm)
    if eff_front < CRITICAL_FRONT_MM or (eff_front < AVOID_FRONT_MM and tof_rear_mm < SAFE_REAR_MM):
        return 3  # EMERGENCY_STOP
    # Fast closing obstacle triggers early avoidance/slowdown before nominal threshold
    ttc_front = eff_front / max(1.0, -d_front_mms) if d_front_mms < -150.0 else 99.0
    if eff_front < AVOID_FRONT_MM or ttc_front < 0.35:
        return 2  # AVOID_TURN
    if eff_front < CAUTION_FRONT_MM or (ttc_front < 0.85 and route_speed_norm > 0.25):
        return 1  # CAUTION_SLOW
    return 0  # FOLLOW_ROUTE


def generate_synthetic_dataset(samples: int = 12000, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Generate a class-balanced synthetic dataset simulating real VL53L0X + phone-route scenarios."""
    rng = np.random.default_rng(seed)
    per_class = samples // 4
    feats: list[np.ndarray] = []
    labels: list[int] = []

    scenarios = [
        # (target_class, front_range, rear_range, df_range)
        (0, (460.0, 2000.0), (160.0, 2000.0), (-120.0, 400.0)),
        (1, (215.0, 410.0), (140.0, 2000.0), (-500.0, 80.0)),
        (2, (98.0, 195.0), (135.0, 2000.0), (-800.0, 50.0)),
        (3, (25.0, 85.0), (25.0, 1800.0), (-1000.0, 20.0)),
    ]

    for cls_idx, f_rng, r_rng, df_rng in scenarios:
        count = per_class if cls_idx < 3 else (samples - 3 * per_class)
        for i in range(count):
            # Include 15% boxed-in front+rear cases inside EMERGENCY_STOP
            if cls_idx == 3 and (i % 7 == 0):
                front = float(rng.uniform(95.0, 185.0))
                rear = float(rng.uniform(30.0, 110.0))
            else:
                front = float(rng.uniform(*f_rng))
                rear = float(rng.uniform(*r_rng))
            # Simulate VL53L0X occasional 8190mm dropout only in clear open-space samples
            if cls_idx == 0 and rng.random() < 0.08:
                front = 8190.0
            d_front = float(rng.uniform(*df_rng))
            d_rear = float(rng.uniform(-350.0, 350.0))
            noise = float(rng.normal(0.0, 4.0))
            min3 = max(20.0, min(front, front - abs(noise)))
            heading_err = float(rng.uniform(-180.0, 180.0))
            speed = float(rng.uniform(0.2, 1.0))

            true_lbl = label_navigation_state(front, rear, d_front, min3, speed)
            if true_lbl != cls_idx:
                # Re-center boundary samples to keep clean ground truth per bucket
                if cls_idx == 0:
                    front = max(470.0, front)
                    min3 = max(470.0, min3)
                    d_front = max(-100.0, d_front)
                elif cls_idx == 1:
                    front = float(np.clip(front, 215.0, 405.0))
                    min3 = front - 3.0
                    d_front = float(np.clip(d_front, -400.0, 60.0))
                elif cls_idx == 2:
                    front = float(np.clip(front, 98.0, 190.0))
                    rear = max(140.0, rear)
                    min3 = front - 2.0
                else:
                    front = min(84.0, front)
                    min3 = min(84.0, min3)
                true_lbl = label_navigation_state(front, rear, d_front, min3, speed)

            feats.append(encode_features(front, rear, d_front, d_rear, min3, heading_err, speed))
            labels.append(true_lbl)

    x = np.vstack(feats)
    y = np.array(labels, dtype=np.int64)
    perm = rng.permutation(len(y))
    return x[perm], y[perm]


def ingest_real_csv(csv_path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Load real robot telemetry CSV (timestamp,tof_front_mm,tof_rear_mm,heading_deg,target_heading_deg,route_speed,label)."""
    rows: list[dict[str, str]] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            rows.append(row)
    if not rows:
        raise ValueError(f"Empty telemetry CSV: {csv_path}")

    feats: list[np.ndarray] = []
    labels: list[int] = []
    prev_f = float(rows[0]["tof_front_mm"])
    prev_r = float(rows[0]["tof_rear_mm"])
    prev_t = float(rows[0].get("timestamp", 0.0))
    hist_f: list[float] = [prev_f, prev_f, prev_f]

    for idx, row in enumerate(rows):
        f = float(row["tof_front_mm"])
        r = float(row["tof_rear_mm"])
        t = float(row.get("timestamp", idx * 0.05))
        dt = max(0.01, t - prev_t) if idx > 0 else 0.05
        df = (f - prev_f) / dt
        dr = (r - prev_r) / dt
        hist_f = (hist_f + [f])[-3:]
        err = float(row["target_heading_deg"]) - float(row["heading_deg"])
        spd = float(row.get("route_speed", 0.6))
        feats.append(encode_features(f, r, df, dr, min(hist_f), err, spd))
        labels.append(int(row["label"]))
        prev_f, prev_r, prev_t = f, r, t

    return np.vstack(feats), np.array(labels, dtype=np.int64)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=12000, help="Number of synthetic samples.")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed.")
    parser.add_argument("--ingest-csv", type=Path, default=None, help="Optional real robot CSV to append.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "data" / "tof_route_dataset.npz",
        help="Output compressed NPZ dataset path.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    x, y = generate_synthetic_dataset(samples=args.samples, seed=args.seed)
    if args.ingest_csv is not None:
        rx, ry = ingest_real_csv(args.ingest_csv)
        x = np.vstack([x, rx])
        y = np.concatenate([y, ry])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, x=x, y=y, feature_names=np.array(FEATURE_NAMES), class_names=np.array(CLASS_NAMES))
    counts = {CLASS_NAMES[i]: int((y == i).sum()) for i in range(len(CLASS_NAMES))}
    print(f"[OK] Saved {len(y)} samples to {args.out} | distribution={counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
