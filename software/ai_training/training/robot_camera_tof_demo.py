#!/usr/bin/env python3
"""Fuse the trained multi-class detector with the ToF obstacle model.

Runs on Windows (webcam or video) and on the Raspberry Pi (CSI/USB camera).
Classes: person, shoe, backpack, chair. The VL53L0X model detects low obstacles
such as chair legs. Output is a safe action: AVANZAR, GIRAR_*, EVITAR or DETENER.

Examples:
    python robot_camera_tof_demo.py --source 0
    python robot_camera_tof_demo.py --source 0 --tof-port COM5 --save demo.mp4
    python robot_camera_tof_demo.py --source FOTOS --no-display --save work/fotos_demo
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from collections import deque
from pathlib import Path

import cv2

from image_utils import imread, imwrite

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "software" / "ai_training" / "tof"))
from tof_calibration import SENSORS, decide  # noqa: E402

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", type=Path, default=ROOT / "software/ai_training/models/robot_vision_best.pt")
    parser.add_argument("--source", default="0", help="Camera index, image, video or directory")
    parser.add_argument("--tof-model", type=Path, default=ROOT / "software/ai_training/tof/tof_model.json")
    parser.add_argument("--tof-port", help="Serial port streaming JSON distances; omit to simulate")
    parser.add_argument("--tof-baud", type=int, default=115200)
    parser.add_argument("--tof-csv", type=Path, help="Replay a recorded calibration CSV")
    parser.add_argument("--imgsz", type=int, default=384)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--chairs", action="store_true", help="Also detect chairs with the COCO model")
    parser.add_argument("--chair-model", type=Path, default=ROOT / "yolo11n.pt")
    parser.add_argument("--chair-conf", type=float, default=0.25)
    parser.add_argument("--save", type=Path, help="Write annotated image/video here")
    parser.add_argument("--no-display", action="store_true")
    parser.add_argument("--max-frames", type=int, default=0)
    return parser.parse_args()


class ToFSource:
    def __init__(self, args: argparse.Namespace):
        self.mode = "simulate"
        self.link = None
        self.rows = []
        self.index = 0
        self.started = time.time()
        self.last = {sensor: 90.0 for sensor in SENSORS}
        if args.tof_csv:
            self.mode = "csv"
            with args.tof_csv.open(newline="", encoding="utf-8") as handle:
                self.rows = list(csv.DictReader(handle))
        elif args.tof_port:
            try:
                import serial
            except ImportError as exc:
                raise SystemExit("Falta pyserial: .venv\\Scripts\\pip.exe install pyserial") from exc
            self.mode = "serial"
            self.link = serial.Serial(args.tof_port, args.tof_baud, timeout=0.15)

    def read(self) -> dict:
        if self.mode == "serial":
            line = self.link.readline().decode("utf-8", "replace").strip()
            if line:
                try:
                    payload = json.loads(line)
                    self.last = {sensor: float(payload[sensor]) for sensor in SENSORS}
                except (json.JSONDecodeError, KeyError, ValueError):
                    pass
            return dict(self.last)
        if self.mode == "csv" and self.rows:
            row = self.rows[self.index % len(self.rows)]
            self.index += 1
            return {sensor: float(row[sensor]) for sensor in SENSORS}
        # Simulator: a frontal obstacle approaches every few seconds.
        phase = (time.time() - self.started) % 14.0
        distance = 100.0 - phase * 9.0 if phase < 9.0 else 100.0
        distance = max(12.0, distance) + random.gauss(0.0, 1.5)
        return {
            "izquierda": round(min(120.0, random.gauss(95.0, 8.0)), 1),
            "centro": round(max(5.0, distance), 1),
            "derecha": round(min(120.0, random.gauss(95.0, 8.0)), 1),
        }

    def close(self) -> None:
        if self.link is not None:
            self.link.close()


class TemporalFilter:
    """Requires several consecutive obstacle frames to suppress ToF spikes."""

    def __init__(self, window: int = 5, min_consecutive: int = 3):
        self.window = deque(maxlen=window)
        self.min_consecutive = min_consecutive
        self.hits = 0

    def update(self, is_obstacle: bool) -> bool:
        self.window.append(is_obstacle)
        self.hits = self.hits + 1 if is_obstacle else 0
        return self.hits >= self.min_consecutive


CLASS_COLORS = {
    "person": (0, 220, 0),
    "shoe": (255, 170, 0),
    "backpack": (0, 140, 255),
    "chair": (255, 0, 180),
}


def _near(boxes: list[tuple[float, float, float, float]], width: int, height: int,
          min_area: float, min_bottom: float) -> tuple[float, float] | None:
    best = None
    for x1, y1, x2, y2 in boxes:
        area = ((x2 - x1) * (y2 - y1)) / max(1, width * height)
        bottom = y2 / max(1, height)
        if area >= min_area and bottom >= min_bottom:
            if best is None or area > best[0]:
                best = (area, (x1 + x2) / 2)
    return None if best is None else best[1]


def fuse_action(tof_action: str, detections: dict[str, list[tuple[float, float, float, float]]],
                width: int, height: int) -> tuple[str, str]:
    person = _near(detections.get("person", []), width, height, 0.02, 0.45)
    obstacle = _near(detections.get("chair", []) + detections.get("backpack", []), width, height, 0.025, 0.55)
    shoe = _near(detections.get("shoe", []), width, height, 0.012, 0.55)

    if tof_action.startswith("DETENER"):
        return tof_action, "ToF: obstáculo a distancia crítica"
    if person is not None:
        return "DETENER_PERSONA", "Persona en la trayectoria"
    # Safety first: any ToF caution manoeuvre outranks visual obstacles.
    if tof_action != "AVANZAR":
        return tof_action, "Obstáculo cercano (ToF)"
    if obstacle is not None:
        turn = "GIRAR_DERECHA" if obstacle < width / 2 else "GIRAR_IZQUIERDA"
        return f"EVITAR_OBSTACULO_{turn}", "Silla/mochila en la trayectoria"
    if shoe is not None:
        turn = "GIRAR_DERECHA" if shoe < width / 2 else "GIRAR_IZQUIERDA"
        return f"EVITAR_ZAPATO_{turn}", "Zapato en la trayectoria"
    return tof_action, "Vía libre" if tof_action == "AVANZAR" else "Obstáculo cercano (ToF)"


def load_sources(source: str):
    if source.isdigit():
        cap = cv2.VideoCapture(int(source), cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        return ("camera", cap, None)
    path = Path(source).expanduser().resolve()
    if path.is_dir():
        return ("images", sorted(p for p in path.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES), None)
    if not path.is_file():
        raise SystemExit(f"No existe la fuente: {path}")
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return ("image", path, None)
    return ("video", cv2.VideoCapture(str(path)), path)


def main() -> int:
    args = parse_args()
    if not args.model.is_file():
        print(f"[ERROR] No existe el modelo: {args.model}\n"
              "Usa --model con un .pt existente (p. ej. software/ai_training/models/robot_shoes_best.pt).",
              file=sys.stderr)
        return 2
    if not args.tof_model.is_file():
        print(f"[ERROR] No existe el modelo ToF: {args.tof_model}", file=sys.stderr)
        return 2

    from ultralytics import YOLO

    model = YOLO(str(args.model))
    class_names = {int(index): str(name).lower() for index, name in model.names.items()}
    chair_model = None
    chair_ids = set()
    if args.chairs and "chair" not in class_names.values():
        if not args.chair_model.is_file():
            print(f"[ERROR] No existe el modelo COCO: {args.chair_model}", file=sys.stderr)
            return 2
        chair_model = YOLO(str(args.chair_model))
        chair_ids = {int(index) for index, name in chair_model.names.items()
                     if str(name).lower() in {"chair", "silla"}}
    tof_model = json.loads(args.tof_model.read_text(encoding="utf-8"))
    kind, source, video_path = load_sources(args.source)
    tof = ToFSource(args)
    filters = {sensor: TemporalFilter() for sensor in SENSORS}
    frames = [source] if kind in ("image",) else (source if kind == "images" else None)
    writer = None
    saved_frames = 0
    index = 0
    start = time.time()

    try:
        while True:
            if kind == "camera" or kind == "video":
                ok, frame = source.read()
                if not ok:
                    break
            elif kind == "image":
                frame = imread(frames[0])
                if frame is None:
                    return 2
            else:
                if index >= len(frames):
                    break
                frame = imread(frames[index])
                if frame is None:
                    index += 1
                    continue
            height, width = frame.shape[:2]
            result = model.predict(frame, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
            detections: dict[str, list[tuple[float, float, float, float]]] = {}
            for box in result.boxes:
                cls_name = class_names.get(int(box.cls[0]), f"class_{int(box.cls[0])}")
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
                detections.setdefault(cls_name, []).append((x1, y1, x2, y2))
                color = CLASS_COLORS.get(cls_name, (200, 200, 200))
                cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
                cv2.putText(frame, f"{cls_name} {float(box.conf[0]):.2f}", (int(x1), max(18, int(y1) - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

            if chair_model is not None:
                chair_result = chair_model.predict(frame, imgsz=512, conf=args.chair_conf,
                                                   classes=sorted(chair_ids), verbose=False)[0]
                for box in chair_result.boxes:
                    x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
                    detections.setdefault("chair", []).append((x1, y1, x2, y2))
                    cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), CLASS_COLORS["chair"], 2)
                    cv2.putText(frame, f"chair {float(box.conf[0]):.2f}", (int(x1), max(18, int(y1) - 6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, CLASS_COLORS["chair"], 2)

            distances = tof.read()
            caution = tof_model["caution_cm"]
            critical = tof_model["critical_cm"]
            filtered = {sensor: filters[sensor].update(value <= caution[sensor])
                        for sensor, value in distances.items()}
            effective = {}
            for sensor, value in distances.items():
                if value <= critical[sensor]:
                    effective[sensor] = value  # critical: immediate stop, no filtering
                elif filtered[sensor]:
                    effective[sensor] = min(value, caution[sensor])
                else:
                    # Suppress single-frame caution spikes until 3 consecutive hits.
                    effective[sensor] = max(value, caution[sensor] + 1.0)
            tof_action = decide(effective, tof_model)
            action, reason = fuse_action(tof_action, detections, width, height)

            color = (0, 200, 0) if action == "AVANZAR" else (0, 165, 255) if action.startswith("GIRAR") else (0, 0, 255)
            cv2.rectangle(frame, (0, 0), (width, 78), (24, 24, 24), -1)
            cv2.putText(frame, action, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.85, color, 2)
            cv2.putText(frame, f"ToF I={distances['izquierda']:.0f} C={distances['centro']:.0f} "
                               f"D={distances['derecha']:.0f} cm | {reason}", (12, 62),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1)
            index += 1
            if index % 15 == 0 or kind == "image":
                counts = " ".join(f"{name}={len(values)}" for name, values in sorted(detections.items()))
                print(f"[{index:04d}] {action:26s} I={distances['izquierda']:5.1f} "
                      f"C={distances['centro']:5.1f} D={distances['derecha']:5.1f} {counts}", flush=True)

            if args.save:
                if kind == "image":
                    out = args.save if args.save.suffix else args.save.with_suffix(".jpg")
                    imwrite(out, frame)
                elif kind == "images":
                    out_dir = args.save if args.save.suffix == "" else args.save.with_suffix("")
                    imwrite(out_dir / f"{index:04d}_{frames[index - 1].stem}.jpg", frame)
                else:
                    if writer is None:
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        writer = cv2.VideoWriter(str(args.save), fourcc, 20.0, (width, height))
                    writer.write(frame)
                saved_frames += 1
            if not args.no_display:
                cv2.imshow("Robot sumo - zapatos YOLO + obstaculos ToF", frame)
                if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                    break
            if args.max_frames and index >= args.max_frames:
                break
            if kind == "image":
                break
    finally:
        if kind in ("camera", "video"):
            source.release()
        if writer is not None:
            writer.release()
        tof.close()
        if not args.no_display:
            cv2.destroyAllWindows()

    elapsed = max(1e-6, time.time() - start)
    print(f"Procesados {index} fotogramas en {elapsed:.1f}s ({index / elapsed:.1f} FPS). Guardados: {saved_frames}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
