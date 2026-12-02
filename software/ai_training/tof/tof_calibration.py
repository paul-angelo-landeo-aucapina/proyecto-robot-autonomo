#!/usr/bin/env python3
"""Calibrate the ToF obstacle detector from labelled distance readings.

The VL53L0X sensors are not a neural network: "training" here means fitting the
per-sensor distance threshold and the temporal filter that separate free space
from an obstacle, using labelled samples. The resulting JSON is consumed by
``robot_camera_tof_demo.py``.

Typical use on the robot (Raspberry Pi / ESP32 over USB serial):

    python tof_calibration.py collect --port COM5 --out tof_data.csv
    python tof_calibration.py train --data tof_data.csv --out tof_model.json

On a laptop without the sensors you can verify the whole pipeline with the
reproducible synthetic set:

    python tof_calibration.py simulate --out tof_synthetic.csv
    python tof_calibration.py train --data tof_synthetic.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SENSORS = ("izquierda", "centro", "derecha")
FIELDS = ("timestamp", *SENSORS, "label")
MAX_RANGE_CM = 120.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    simulate = sub.add_parser("simulate", help="Generate a labelled synthetic dataset")
    simulate.add_argument("--out", type=Path, default=Path("tof_synthetic.csv"))
    simulate.add_argument("--samples", type=int, default=6000)
    simulate.add_argument("--seed", type=int, default=42)

    collect = sub.add_parser("collect", help="Record labelled samples from a serial ToF stream")
    collect.add_argument("--port", required=True, help="Serial port, e.g. COM5 or /dev/ttyUSB0")
    collect.add_argument("--baud", type=int, default=115200)
    collect.add_argument("--out", type=Path, default=Path("tof_data.csv"))
    collect.add_argument("--seconds", type=float, default=60.0)
    collect.add_argument("--label", type=int, choices=(0, 1), help="Fixed label for the whole capture")
    collect.add_argument("--keys", action="store_true", help="Press L=free, O=obstacle, Q=stop (Windows console)")

    train = sub.add_parser("train", help="Fit thresholds and temporal filter")
    train.add_argument("--data", type=Path, required=True)
    train.add_argument("--out", type=Path, default=Path("tof_model.json"))
    train.add_argument("--min-range", type=float, default=8.0)
    train.add_argument("--safety-margin", type=float, default=8.0)
    train.add_argument("--val-fraction", type=float, default=0.2, help="Held-out fraction for honest metrics")

    replay = sub.add_parser("replay", help="Print decisions from a recorded CSV")
    replay.add_argument("--data", type=Path, required=True)
    replay.add_argument("--model", type=Path, default=Path("tof_model.json"))
    replay.add_argument("--sleep", type=float, default=0.0)
    return parser.parse_args()


def write_rows(path: Path, rows: list[dict], append: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"
    exists = path.exists() and path.stat().st_size > 0
    with path.open(mode, newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if not append or not exists:
            writer.writeheader()
        writer.writerows(rows)


def simulate(args: argparse.Namespace) -> int:
    rng = random.Random(args.seed)
    rows = []
    now = time.time()
    for index in range(args.samples):
        # Hidden scenario decides the label; distances are noisy observations.
        scenario = rng.choices(
            ("libre", "frontal", "lateral_izq", "lateral_der", "estrecho"),
            weights=(0.52, 0.20, 0.10, 0.10, 0.08),
        )[0]
        base = {sensor: rng.uniform(80.0, 120.0) for sensor in SENSORS}
        label = 0
        if scenario == "frontal":
            base["centro"] = rng.uniform(8.0, 48.0)
            base["izquierda"] = rng.uniform(45.0, 120.0)
            base["derecha"] = rng.uniform(45.0, 120.0)
            label = 1
        elif scenario == "lateral_izq":
            base["izquierda"] = rng.uniform(10.0, 42.0)
            label = 1
        elif scenario == "lateral_der":
            base["derecha"] = rng.uniform(10.0, 42.0)
            label = 1
        elif scenario == "estrecho":
            base["izquierda"] = rng.uniform(12.0, 40.0)
            base["derecha"] = rng.uniform(12.0, 40.0)
            base["centro"] = rng.uniform(35.0, 90.0)
            label = 1
        # Sensor noise, occasional dropouts and out-of-range echoes.
        row = {"timestamp": f"{now + index * 0.05:.3f}", "label": label}
        for sensor in SENSORS:
            value = base[sensor] + rng.gauss(0.0, 3.0)
            if rng.random() < 0.02:
                value = MAX_RANGE_CM
            row[sensor] = round(min(MAX_RANGE_CM, max(3.0, value)), 1)
        rows.append(row)
    write_rows(args.out, rows)
    print(f"Dataset sintético: {len(rows)} muestras -> {args.out.resolve()}")
    print("Etiquetas: 0=libre, 1=obstáculo. Sustitúyelo por 'collect' con los VL53L0X reales.")
    return 0


def read_serial_distances(port: str, baud: int) -> dict:
    """Read one JSON line such as {"izquierda": 42.1, "centro": 30, "derecha": 90}."""
    try:
        import serial
    except ImportError as exc:  # pragma: no cover - depends on host
        raise SystemExit("Falta pyserial: .venv\\Scripts\\pip.exe install pyserial") from exc
    with serial.Serial(port, baud, timeout=2) as link:
        line = link.readline().decode("utf-8", "replace").strip()
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        parts = line.replace(";", ",").split(",")
        if len(parts) < 3:
            raise ValueError(f"Línea de serie no reconocida: {line!r}")
        payload = dict(zip(SENSORS, (float(v) for v in parts[:3])))
    return {sensor: float(payload[sensor]) for sensor in SENSORS}


def collect(args: argparse.Namespace) -> int:
    try:
        import serial  # noqa: F401
    except ImportError:
        print("Falta pyserial: .venv\\Scripts\\pip.exe install pyserial", file=sys.stderr)
        return 2
    rows: list[dict] = []
    label = args.label
    deadline = time.time() + args.seconds
    print("Capturando. Etiqueta actual:", label if label is not None else "teclas L/O")
    try:
        import serial

        with serial.Serial(args.port, args.baud, timeout=2) as link:
            while time.time() < deadline:
                if args.keys:
                    import msvcrt

                    if msvcrt.kbhit():
                        key = msvcrt.getwch().lower()
                        if key == "l":
                            label = 0
                            print("Etiqueta -> libre")
                        elif key == "o":
                            label = 1
                            print("Etiqueta -> obstáculo")
                        elif key == "q":
                            break
                if label is None:
                    time.sleep(0.05)
                    continue
                line = link.readline().decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                    distances = {sensor: float(payload[sensor]) for sensor in SENSORS}
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue
                row = {"timestamp": f"{time.time():.3f}", "label": label}
                row.update({sensor: round(distances[sensor], 1) for sensor in SENSORS})
                rows.append(row)
                if len(rows) % 50 == 0:
                    print(f"{len(rows)} muestras", flush=True)
    except KeyboardInterrupt:
        pass
    write_rows(args.out, rows)
    print(f"Guardadas {len(rows)} muestras en {args.out.resolve()}")
    return 0 if rows else 2


def load_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    cleaned = []
    for row in rows:
        try:
            label = int(float(row["label"]))
            values = {sensor: float(row[sensor]) for sensor in SENSORS}
        except (KeyError, TypeError, ValueError):
            continue
        if label not in (0, 1):
            continue
        cleaned.append({"label": label, **values})
    return cleaned


def best_threshold(rows: list[dict], sensor: str, minimum: float) -> tuple[float, dict]:
    """Set the caution distance from the high percentile of close-range samples.

    Only scenes where this sensor is the closest one count as positives, so a
    chair on the left does not force the right sensor to trigger. The 95th
    percentile keeps the threshold just beyond the observed obstacle range
    instead of midway into free space.
    """
    positives = []
    for row in rows:
        if row["label"] != 1:
            continue
        if row[sensor] == min(row[other] for other in SENSORS):
            positives.append(row[sensor])
    if not positives:
        positives = [row[sensor] for row in rows if row["label"] == 1]
    negatives = [row[sensor] for row in rows if row["label"] == 0]
    if not positives or not negatives:
        raise ValueError(f"La columna {sensor} necesita muestras libres y con obstáculo.")
    ordered = sorted(positives)
    index = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    threshold = round(max(minimum, ordered[index] + 2.0), 1)
    tp = sum(1 for value in positives if value <= threshold)
    fn = len(positives) - tp
    fp = sum(1 for value in negatives if value <= threshold)
    tn = len(negatives) - fp
    sensitivity = tp / max(1, tp + fn)
    specificity = tn / max(1, tn + fp)
    precision = tp / max(1, tp + fp)
    f1 = 2 * precision * sensitivity / max(1e-9, precision + sensitivity)
    return threshold, {
        "balanced_accuracy": round(float((sensitivity + specificity) / 2), 4),
        "precision": round(float(precision), 4),
        "recall": round(float(sensitivity), 4),
        "f1": round(float(f1), 4),
        "positive_samples": len(positives),
        "negative_samples": len(negatives),
    }


def evaluate_threshold(rows: list[dict], sensor: str, threshold: float) -> dict:
    positives = [row[sensor] for row in rows if row["label"] == 1
                 and row[sensor] == min(row[other] for other in SENSORS)]
    if not positives:
        positives = [row[sensor] for row in rows if row["label"] == 1]
    negatives = [row[sensor] for row in rows if row["label"] == 0]
    tp = sum(1 for value in positives if value <= threshold)
    fn = len(positives) - tp
    fp = sum(1 for value in negatives if value <= threshold)
    tn = len(negatives) - fp
    sensitivity = tp / max(1, tp + fn)
    specificity = tn / max(1, tn + fp)
    precision = tp / max(1, tp + fp)
    f1 = 2 * precision * sensitivity / max(1e-9, precision + sensitivity)
    return {
        "balanced_accuracy": round(float((sensitivity + specificity) / 2), 4),
        "precision": round(float(precision), 4),
        "recall": round(float(sensitivity), 4),
        "f1": round(float(f1), 4),
        "positive_samples": len(positives),
        "negative_samples": len(negatives),
    }


def train(args: argparse.Namespace) -> int:
    rows = load_rows(args.data)
    if len(rows) < 50:
        print("Se necesitan al menos 50 muestras válidas.", file=sys.stderr)
        return 2
    labels = {row["label"] for row in rows}
    if labels != {0, 1}:
        print("El CSV debe contener muestras libres (0) y con obstáculo (1).", file=sys.stderr)
        return 2
    if not 0.0 <= args.val_fraction < 0.5:
        print("val-fraction debe estar en [0, 0.5).", file=sys.stderr)
        return 2

    # Deterministic held-out split to report metrics on samples not used to fit.
    shuffled = list(rows)
    random.Random(42).shuffle(shuffled)
    val_size = round(len(shuffled) * args.val_fraction)
    val_rows = shuffled[:val_size] if val_size >= 20 else []
    train_rows = shuffled[val_size:] if val_rows else shuffled

    thresholds = {}
    metrics = {}
    for sensor in SENSORS:
        threshold, sensor_metrics = best_threshold(train_rows, sensor, args.min_range)
        thresholds[sensor] = threshold
        metrics[sensor] = sensor_metrics

    # Caution is the calibrated obstacle range; critical is a close-range band.
    caution = {sensor: round(max(args.min_range, value + args.safety_margin * 0.25), 1) for sensor, value in thresholds.items()}
    critical = {sensor: round(max(6.0, caution[sensor] * 0.55), 1) for sensor in SENSORS}
    val_metrics = {sensor: evaluate_threshold(val_rows, sensor, caution[sensor]) for sensor in SENSORS} if val_rows else {}
    model = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_csv": str(args.data.resolve()),
        "samples": len(rows),
        "train_samples": len(train_rows),
        "val_samples": len(val_rows),
        "sensors": list(SENSORS),
        "caution_cm": caution,
        "critical_cm": critical,
        "raw_thresholds_cm": thresholds,
        "temporal_filter": {"window": 5, "min_consecutive": 3, "expire_seconds": 0.6},
        "metrics": val_metrics or metrics,
        "metrics_train": metrics,
        "notes": "Umbrales supervisados sobre VL53L0X. Recalibrar con el robot real y luz solar/IR del entorno.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Modelo ToF -> {args.out.resolve()} | train={len(train_rows)} val={len(val_rows)}")
    for sensor in SENSORS:
        m = model["metrics"][sensor]
        source = "val" if val_rows else "train"
        print(
            f"  {sensor:10s} caution={caution[sensor]:5.1f} cm | critical={critical[sensor]:5.1f} cm | "
            f"{source}: F1={m['f1']:.3f} recall={m['recall']:.3f} precision={m['precision']:.3f}"
        )
    return 0


def decide(distances: dict, model: dict) -> str:
    caution, critical = model["caution_cm"], model["critical_cm"]
    if distances["centro"] <= critical["centro"]:
        return "DETENER_OBSTACULO"
    if distances["centro"] <= caution["centro"]:
        return "EVITAR_FRONTAL"
    if distances["izquierda"] <= critical["izquierda"] and distances["derecha"] <= critical["derecha"]:
        return "DETENER_ATRAPADO"
    if distances["izquierda"] <= caution["izquierda"]:
        return "GIRAR_DERECHA"
    if distances["derecha"] <= caution["derecha"]:
        return "GIRAR_IZQUIERDA"
    return "AVANZAR"


def replay(args: argparse.Namespace) -> int:
    rows = load_rows(args.data)
    model = json.loads(args.model.read_text(encoding="utf-8"))
    if not rows:
        print("CSV vacío.", file=sys.stderr)
        return 2
    for row in rows:
        distances = {sensor: row[sensor] for sensor in SENSORS}
        action = decide(distances, model)
        print(f"I={distances['izquierda']:5.1f} C={distances['centro']:5.1f} "
              f"D={distances['derecha']:5.1f} -> {action}")
        if args.sleep:
            time.sleep(args.sleep)
    return 0


def main() -> int:
    args = parse_args()
    return {"simulate": simulate, "collect": collect, "train": train, "replay": replay}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
