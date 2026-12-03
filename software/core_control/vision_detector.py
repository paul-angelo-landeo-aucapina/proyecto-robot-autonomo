"""Real-time person & indoor obstacle detection optimized for Raspberry Pi Zero 2 W."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

# COCO class IDs relevant for indoor mobile robot obstacle avoidance
DEFAULT_INDOOR_CLASSES: Dict[int, str] = {
    0: "person",
    24: "backpack",
    28: "suitcase",
    39: "bottle",
    56: "chair",
    57: "couch",
    58: "potted_plant",
    59: "bed",
    60: "dining_table",
    62: "tv",
    63: "laptop",
}

# Additional custom indoor classes not present in COCO 2017
EXTRA_INDOOR_NAMES: Tuple[str, ...] = ("shoe", "leg", "hand")

# Approximate real-world object heights (meters) for monocular range estimation
CLASS_HEIGHT_M: Dict[str, float] = {
    "person": 1.65,
    "chair": 0.85,
    "couch": 0.80,
    "potted_plant": 0.70,
    "bed": 0.60,
    "dining_table": 0.75,
    "tv": 0.55,
    "suitcase": 0.60,
    "backpack": 0.45,
    "bottle": 0.25,
    "laptop": 0.25,
    "shoe": 0.14,
    "leg": 0.80,
    "hand": 0.18,
    "obstacle": 0.50,
}


@dataclass
class Detection:
    """Single detected object or person in image and approximate robot coordinates."""

    label: str
    conf: float
    bbox: Tuple[int, int, int, int]
    dist_est_m: float
    bearing_rad: float

    def to_public_dict(self) -> dict:
        return {
            "label": self.label,
            "conf": round(self.conf, 2),
            "bbox": list(self.bbox),
            "dist_est_m": round(self.dist_est_m, 2),
        }


class CameraStream:
    """Non-blocking camera reader supporting Picamera2 (CSI-2) or V4L2 OpenCV."""

    def __init__(self, src: str = "0", width: int = 320, height: int = 240, use_picamera2: bool = True) -> None:
        self.width = width
        self.height = height
        self.picam2 = None
        self.cap = None
        self.frame: Optional[np.ndarray] = None
        self.running = False
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

        if use_picamera2:
            try:
                import cv2
                from picamera2 import Picamera2

                self.picam2 = Picamera2()
                cfg = self.picam2.create_video_configuration(
                    main={"size": (width, height), "format": "RGB888"}
                )
                self.picam2.configure(cfg)
                self.picam2.start()
                self.frame = cv2.cvtColor(self.picam2.capture_array(), cv2.COLOR_RGB2BGR)
            except Exception:
                self.picam2 = None

        if self.picam2 is None:
            import cv2

            src_val: object = int(src) if str(src).isdigit() else str(src)
            self.cap = cv2.VideoCapture(src_val)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            ok, frm = self.cap.read()
            self.frame = frm if ok else None

    def start(self) -> "CameraStream":
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def _loop(self) -> None:
        import cv2

        while self.running:
            if self.picam2 is not None:
                arr = self.picam2.capture_array()
                frm = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                ok = True
            elif self.cap is not None:
                ok, frm = self.cap.read()
            else:
                ok, frm = False, None

            if ok and frm is not None:
                with self._lock:
                    self.frame = frm
            time.sleep(0.01)

    def read(self) -> Optional[np.ndarray]:
        with self._lock:
            return None if self.frame is None else self.frame.copy()

    def stop(self) -> None:
        self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        if self.picam2 is not None:
            self.picam2.stop()
        if self.cap is not None:
            self.cap.release()


class VisionDetector:
    """
    Detector using native NCNN, with optional Ultralytics ONNX/PT support on PC
    and an optional mock mode for simulation or offline testing.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        imgsz: int = 256,
        conf: float = 0.45,
        hfov_deg: float = 62.2,
        target_classes: Optional[Dict[int, str]] = None,
        mock: bool = False,
    ) -> None:
        self.imgsz = imgsz
        self.conf = conf
        self.hfov_rad = math.radians(hfov_deg)
        self.target_classes = target_classes or DEFAULT_INDOOR_CLASSES
        self.mock = mock
        self._model = None
        self._native_ncnn = False
        self._active_class_map: Dict[int, str] = dict(self.target_classes)

        if not self.mock and model_path:
            if Path(model_path).is_dir():
                from ncnn_detector import NCNNDetector

                self._model = NCNNDetector(model_path, imgsz)
                self._native_ncnn = True
            else:
                from ultralytics import YOLO

                self._model = YOLO(model_path, task="detect")
            self._active_class_map = self._resolve_model_classes(getattr(self._model, "names", None))

    def _resolve_model_classes(self, model_names: object) -> Dict[int, str]:
        """Match model class IDs against target indoor names for both COCO and custom datasets."""
        if not isinstance(model_names, dict) or not model_names:
            return dict(self.target_classes)
        # Normalize spaces/underscores so COCO "dining table" matches "dining_table"
        canonical_by_norm = {
            name.lower().replace(" ", "_"): name for name in self.target_classes.values()
        }
        if self.target_classes is DEFAULT_INDOOR_CLASSES:
            for extra in EXTRA_INDOOR_NAMES:
                canonical_by_norm.setdefault(extra, extra)
        matched: Dict[int, str] = {}
        for cid, cname in model_names.items():
            norm = str(cname).strip().lower().replace(" ", "_")
            if norm in canonical_by_norm:
                matched[int(cid)] = canonical_by_norm[norm]
        return matched if matched else dict(self.target_classes)

    def detect(self, frame: Optional[np.ndarray]) -> List[Detection]:
        """Run object/person inference and estimate bearing + distance."""
        if self.mock:
            return []
        if frame is None or self._model is None:
            return []

        h, w = frame.shape[:2]
        class_ids = list(self._active_class_map.keys())
        if self._native_ncnn:
            predictions = self._model.predict(frame, conf=self.conf, classes=class_ids)
        else:
            results = self._model.predict(
                frame, imgsz=self.imgsz, conf=self.conf, classes=class_ids, verbose=False,
            )
            predictions = [
                (*box.xyxy[0].tolist(), float(box.conf[0].item()), int(box.cls[0].item()))
                for box in results[0].boxes
            ] if results else []
        detections: List[Detection] = []
        focal_px = (w * 0.5) / math.tan(self.hfov_rad * 0.5)
        for *bbox, score, cls_id in predictions:
            cls_id, score = int(cls_id), float(score)
            x1, y1, x2, y2 = [int(round(v)) for v in bbox]
            label = self._active_class_map.get(cls_id, f"class_{cls_id}")
            dist_m = estimate_monocular_distance(label, y2 - y1, h, focal_px)
            cx = 0.5 * (x1 + x2)
            # Negative bearing = target to the right of image center (clockwise)
            bearing_rad = -math.atan2(cx - (w * 0.5), focal_px)
            detections.append(
                Detection(
                    label=label,
                    conf=score,
                    bbox=(x1, y1, x2, y2),
                    dist_est_m=dist_m,
                    bearing_rad=bearing_rad,
                )
            )
        return detections


def estimate_monocular_distance(
    label: str, box_height_px: int, img_height_px: int, focal_px: float
) -> float:
    """Rough pinhole distance estimate bounded to [0.25 m, 6.0 m]."""
    ref_h = CLASS_HEIGHT_M.get(label, 0.70)
    px_h = max(8, box_height_px)
    # Approximate vertical focal length matching 4:3 CSI-2 sensor
    est = (ref_h * focal_px * 0.85) / float(px_h)
    return max(0.25, min(6.0, est))
