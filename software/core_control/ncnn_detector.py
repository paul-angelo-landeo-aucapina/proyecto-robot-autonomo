"""CPU-only inference for decoded, non-end-to-end YOLO NCNN exports."""

from pathlib import Path

import numpy as np


class NCNNDetector:
    """Return rows of x1, y1, x2, y2, confidence, class in frame coordinates."""

    def __init__(self, model_path: str, imgsz: int):
        import ncnn
        import yaml

        self._ncnn = ncnn
        path = Path(model_path)
        for name in ("metadata.yaml", "model.ncnn.param", "model.ncnn.bin"):
            if not (path / name).is_file():
                raise ValueError(f"Missing NCNN model file: {path / name}")
        metadata = yaml.safe_load((path / "metadata.yaml").read_text(encoding="utf-8"))
        if metadata.get("task") != "detect" or metadata.get("end2end", False):
            raise ValueError("NCNN requires a decoded detection export without end-to-end NMS")
        if metadata.get("imgsz") != [imgsz, imgsz]:
            raise ValueError(f"NCNN export requires imgsz={metadata.get('imgsz')}, not {imgsz}")
        names = metadata["names"]
        self.names = dict(enumerate(names)) if isinstance(names, list) else names
        if set(self.names) != set(range(len(self.names))) or not self.names:
            raise ValueError("NCNN metadata names must have contiguous class IDs starting at zero")
        self.imgsz = imgsz
        self.net = ncnn.Net()
        self.net.opt.use_vulkan_compute = False
        self.net.opt.num_threads = 2
        if self.net.load_param(str(path / "model.ncnn.param")) != 0:
            raise RuntimeError(f"Cannot load NCNN parameters: {path}")
        if self.net.load_model(str(path / "model.ncnn.bin")) != 0:
            raise RuntimeError(f"Cannot load NCNN weights: {path}")

    def predict(self, frame: np.ndarray, conf: float, classes: list[int]) -> np.ndarray:
        import cv2

        height, width = frame.shape[:2]
        gain = min(self.imgsz / height, self.imgsz / width)
        resized = (round(width * gain), round(height * gain))
        pad_x, pad_y = (self.imgsz - resized[0]) / 2, (self.imgsz - resized[1]) / 2
        image = cv2.resize(frame, resized, interpolation=cv2.INTER_LINEAR)
        image = cv2.copyMakeBorder(
            image, round(pad_y - .1), round(pad_y + .1),
            round(pad_x - .1), round(pad_x + .1), cv2.BORDER_CONSTANT, value=(114, 114, 114),
        )
        # Keep this contiguous buffer alive while NCNN borrows its memory.
        tensor = np.ascontiguousarray(image[:, :, ::-1].transpose(2, 0, 1), dtype=np.float32)
        tensor /= 255
        ex = self.net.create_extractor()
        if ex.input("in0", self._ncnn.Mat(tensor)) != 0:
            raise RuntimeError("NCNN input in0 failed")
        ret, output = ex.extract("out0")
        if ret != 0:
            raise RuntimeError("NCNN extraction of out0 failed")
        predictions = np.array(output, copy=True)
        if predictions.ndim != 2 or predictions.shape[0] != 4 + len(self.names):
            raise ValueError(f"Unsupported NCNN detection output shape: {predictions.shape}")
        # DFL, stride decoding and sigmoid are already in the exported graph.
        rows = predictions.T
        labels = rows[:, 4:].argmax(axis=1)
        scores = rows[np.arange(len(rows)), labels + 4]
        valid = (scores > conf) & np.isin(labels, classes) & np.isfinite(rows).all(axis=1)
        xywh, scores, labels = rows[valid, :4], scores[valid], labels[valid]
        boxes = np.column_stack((xywh[:, :2] - xywh[:, 2:] / 2,
                                 xywh[:, :2] + xywh[:, 2:] / 2))
        # Match the previous class-aware YOLO defaults: IoU .7, max_det 300.
        order = np.argsort(-scores, kind="stable")[:30000]
        keep = []
        areas = np.maximum(boxes[:, 2:] - boxes[:, :2], 0).prod(axis=1)
        while order.size and len(keep) < 300:
            i, rest = order[0], order[1:]
            keep.append(i)
            overlap = np.maximum(
                np.minimum(boxes[i, 2:], boxes[rest, 2:]) -
                np.maximum(boxes[i, :2], boxes[rest, :2]), 0,
            ).prod(axis=1)
            iou = overlap / (areas[i] + areas[rest] - overlap + 1e-7)
            order = rest[(labels[rest] != labels[i]) | (iou <= .7)]
        boxes = boxes[keep]
        # Resize rounds each axis independently; undo its actual gains,
        # preserving the previous scale_boxes geometry for odd frame sizes.
        gain_x, gain_y = resized[0] / width, resized[1] / height
        boxes[:, [0, 2]] = np.clip((boxes[:, [0, 2]] - round(pad_x - .1)) / gain_x, 0, width)
        boxes[:, [1, 3]] = np.clip((boxes[:, [1, 3]] - round(pad_y - .1)) / gain_y, 0, height)
        return np.column_stack((boxes, scores[keep], labels[keep]))
