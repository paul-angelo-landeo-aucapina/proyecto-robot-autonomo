#!/usr/bin/env python3
"""Capture training frames from the same camera that will run on the robot.

The frames are stored raw (no automatic labels) so they can be reviewed and
annotated before training. This avoids the biased COCO pseudo-labels that
misclassified shoes/hands as "person" in earlier runs.

Windows uses DirectShow (CAP_DSHOW), which is the most reliable backend for
built-in and USB cameras. It also accepts an HTTP/RTSP stream from the robot.

Examples:
    # Interactive preview: s=save, a=auto, q=quit
    python capture_camera_frames.py --camera 0

    # Headless: one frame every 0.7 s for 3 minutes
    python capture_camera_frames.py --camera 0 --no-display --interval 0.7 --duration 180

    # Robot stream
    python capture_camera_frames.py --source "http://192.168.1.50:8080/video"
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image_utils import imwrite

ROOT = Path(__file__).resolve().parents[3]
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--camera", type=int, default=0, help="Camera index (0 laptop, 1 USB)")
    parser.add_argument("--source", help="HTTP/RTSP/video path; overrides --camera")
    parser.add_argument("--out", type=Path, default=None, help="Output folder (default work/camera_capture/<timestamp>)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between automatic saves")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop after N seconds (0 = until q)")
    parser.add_argument("--max-frames", type=int, default=0, help="Stop after N saved frames")
    parser.add_argument("--min-diff", type=float, default=6.0, help="Skip frames too similar to the last saved one")
    parser.add_argument("--no-display", action="store_true", help="Headless mode (useful over SSH)")
    parser.add_argument("--list-cameras", action="store_true", help="Probe camera indices 0-5 and exit")
    return parser.parse_args()


def probe_cameras() -> list[int]:
    found = []
    for index in range(6):
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        if cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None:
                found.append(index)
                print(f"  cámara {index}: {frame.shape[1]}x{frame.shape[0]}")
        cap.release()
    return found


def open_source(args: argparse.Namespace) -> cv2.VideoCapture:
    if args.source:
        cap = cv2.VideoCapture(args.source)
    else:
        cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
    if not cap.isOpened():
        raise SystemExit(f"No se pudo abrir la cámara/fuente: {args.source or args.camera}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    cap.set(cv2.CAP_PROP_FPS, args.fps)
    return cap


def main() -> int:
    args = parse_args()
    if args.list_cameras:
        print("Cámaras disponibles:")
        found = probe_cameras()
        print("Índices:", found if found else "ninguno")
        return 0 if found else 2

    if args.out is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.out = ROOT / "work" / "camera_capture" / stamp
    args.out.mkdir(parents=True, exist_ok=True)
    cap = open_source(args)
    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Cámara abierta: {actual_w}x{actual_h} -> {args.out}")
    print("Controles: s=guardar, a=auto ON/OFF, q=salir")

    saved = 0
    auto = args.no_display
    last_save = 0.0
    last_gray = None
    started = time.time()
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                print("[WARN] No se pudo leer un fotograma.")
                break
            now = time.time()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray_small = cv2.resize(gray, (160, 120))
            difference = 999.0 if last_gray is None else float(np.mean(cv2.absdiff(gray_small, last_gray)))
            save = False
            if auto and now - last_save >= args.interval and difference >= args.min_diff:
                save = True
            if args.no_display:
                save = save or (saved == 0)
            else:
                preview = frame.copy()
                cv2.putText(preview, f"Guardadas: {saved} | Auto: {'ON' if auto else 'OFF'} | diff: {difference:.1f}",
                            (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
                cv2.putText(preview, "s=guardar  a=auto  q=salir", (16, 62),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 230), 1)
                cv2.imshow("Captura de dataset - cámara del robot", preview)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("s"):
                    save = True
                elif key == ord("a"):
                    auto = not auto
                    print(f"Auto: {'ON' if auto else 'OFF'}")
            if save:
                name = f"frame_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}"
                imwrite(args.out / f"{name}.jpg", frame)
                # Keep a sidecar with the camera metadata, useful when reviewing.
                (args.out / f"{name}.json").write_text(
                    f'{{"camera": "{args.source or args.camera}", "width": {frame.shape[1]}, '
                    f'"height": {frame.shape[0]}, "timestamp": {now:.3f}, "diff": {difference:.2f}}}\n',
                    encoding="utf-8")
                saved += 1
                last_save = now
                last_gray = gray_small
                print(f"[{saved:04d}] {name}.jpg")
                if args.max_frames and saved >= args.max_frames:
                    break
            if args.duration and now - started >= args.duration:
                break
            if not auto and not args.no_display:
                time.sleep(0.005)
    except KeyboardInterrupt:
        print("Captura interrumpida.")
    finally:
        cap.release()
        if not args.no_display:
            cv2.destroyAllWindows()

    (args.out / "README.txt").write_text(
        "Fotogramas crudos de la cámara del robot.\n"
        "No tienen etiquetas: anótalos antes de entrenar.\n"
        "Recomendado: 300-500 imágenes con personas, zapatos, mochilas y sillas, "
        "a la altura e inclinación reales del robot, con distintas luces y distancias.\n",
        encoding="utf-8",
    )
    print(f"Guardadas {saved} imágenes en {args.out}")
    return 0 if saved else 2


if __name__ == "__main__":
    raise SystemExit(main())
