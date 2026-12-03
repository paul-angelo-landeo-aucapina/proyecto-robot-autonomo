"""Shared canonical class schema, image hashing, and YOLO layout helpers."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import cv2
import numpy as np
import yaml

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent / "class_schema.yaml"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def load_class_schema(schema_path: Optional[Path] = None) -> dict:
    """Load canonical class taxonomy, aliases, and COCO mappings from YAML."""
    path = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    names = {int(k): str(v).strip() for k, v in data["names"].items()}
    aliases = {
        _norm_key(k): _norm_key(v)
        for k, v in (data.get("aliases") or {}).items()
    }
    coco_map = {int(k): int(v) for k, v in (data.get("coco_id_to_canonical") or {}).items()}
    heights = {str(k): float(v) for k, v in (data.get("reference_heights_m") or {}).items()}
    prompts = {str(k): str(v) for k, v in (data.get("open_vocab_prompts") or {}).items()}
    return {
        "names": names,
        "aliases": aliases,
        "coco_id_to_canonical": coco_map,
        "reference_heights_m": heights,
        "open_vocab_prompts": prompts,
    }


def build_open_vocab_prompts(schema: dict) -> List[str]:
    """Return ordered open-vocabulary prompt strings aligned with canonical class IDs."""
    custom_prompts = schema.get("open_vocab_prompts") or {}
    return [
        custom_prompts.get(schema["names"][k], schema["names"][k].replace("_", " "))
        for k in sorted(schema["names"].keys())
    ]


def load_teacher_model(weights: str, schema: dict, open_vocab: bool = False):
    """Load either a standard YOLO teacher or an open-vocabulary YOLOWorld teacher."""
    use_open_vocab = open_vocab or ("world" in Path(weights).name.lower())
    if use_open_vocab:
        from ultralytics import YOLOWorld

        model = YOLOWorld(weights)
        model.set_classes(build_open_vocab_prompts(schema))
        return model, True
    from ultralytics import YOLO

    return YOLO(weights), False


def _norm_key(name: str) -> str:
    return str(name).strip().lower().replace("-", "_").replace(" ", "_")


def build_name_to_id(schema: dict) -> Dict[str, int]:
    """Return normalized canonical name -> integer class ID."""
    return {_norm_key(name): int(cid) for cid, name in schema["names"].items()}


def normalize_class_name(raw_name: str, schema: dict) -> Optional[str]:
    """Map an external class label (or alias) to a canonical class name, or None."""
    norm = _norm_key(raw_name)
    name_to_id = build_name_to_id(schema)
    if norm in name_to_id:
        return schema["names"][name_to_id[norm]]
    aliased = schema.get("aliases", {}).get(norm)
    if aliased and aliased in name_to_id:
        return schema["names"][name_to_id[aliased]]
    return None


def resolve_source_class_map(
    source_names: object, schema: dict, strict: bool = False
) -> Dict[int, int]:
    """Map external dataset class IDs (list or dict) to canonical 0..N-1 IDs."""
    if isinstance(source_names, list):
        items = list(enumerate(source_names))
    elif isinstance(source_names, dict):
        items = [(int(k), v) for k, v in source_names.items()]
    else:
        raise ValueError(f"Unsupported names structure in dataset YAML: {type(source_names)}")

    name_to_id = build_name_to_id(schema)
    mapping: Dict[int, int] = {}
    unmapped: List[str] = []
    for src_id, raw_name in items:
        canonical = normalize_class_name(str(raw_name), schema)
        if canonical is not None:
            mapping[int(src_id)] = name_to_id[_norm_key(canonical)]
        else:
            unmapped.append(f"{src_id}:{raw_name}")
    if strict and unmapped:
        raise ValueError(f"Unmapped external classes: {', '.join(unmapped)}")
    return mapping


def write_data_yaml(target_dir: Path, names: Dict[int, str], has_test: bool = False) -> Path:
    """Write a portable YOLO data.yaml omitting `path` so Ultralytics resolves relative to YAML parent."""
    ordered = {int(k): str(names[k]) for k in sorted(names.keys())}
    payload = {
        "train": "images/train",
        "val": "images/val",
    }
    if has_test:
        payload["test"] = "images/test"
    payload["nc"] = len(ordered)
    payload["names"] = ordered

    yaml_path = target_dir / "data.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(payload, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
    return yaml_path


def ensure_yolo_dirs(base_dir: Path, splits: Iterable[str] = ("train", "val")) -> None:
    """Create standard images/<split> and labels/<split> directories."""
    for split in splits:
        (base_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (base_dir / "labels" / split).mkdir(parents=True, exist_ok=True)


def transfer_file(src: Path, dst: Path, mode: str = "copy") -> None:
    """Copy or hardlink an image/label file safely."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    if mode == "hardlink":
        try:
            dst.hardlink_to(src)
            return
        except OSError:
            pass
    shutil.copy2(src, dst)


def compute_dhash(image_path: Path, hash_size: int = 8) -> Optional[int]:
    """Compute 64-bit difference hash (dHash) for near-duplicate image detection."""
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None or img.size == 0:
        return None
    resized = cv2.resize(img, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    value = 0
    for bit in diff.flatten():
        value = (value << 1) | int(bool(bit))
    return value


def extract_session_id(stem: str, default_session: str) -> str:
    """Extract session ID from `<session>__<frame>` naming, or return default."""
    if "__" in stem:
        prefix = stem.split("__", 1)[0].strip()
        if prefix:
            return prefix
    return default_session


def parse_yolo_split_dirs(base_dir: Path, split_value: str) -> Tuple[Path, Path]:
    """Resolve both Ultralytics (`images/train`) and Roboflow (`train/images`) layouts."""
    rel = Path(split_value)
    img_dir = rel if rel.is_absolute() else (base_dir / rel)
    if not img_dir.exists() and (base_dir / "images" / split_value).exists():
        img_dir = base_dir / "images" / split_value

    parts = list(img_dir.parts)
    if "images" in parts:
        idx = len(parts) - 1 - parts[::-1].index("images")
        lbl_parts = parts[:idx] + ["labels"] + parts[idx + 1 :]
        lbl_dir = Path(*lbl_parts)
    else:
        lbl_dir = img_dir.parent / "labels"
    return img_dir, lbl_dir


def frame_mean_diff(frame_a: np.ndarray, frame_b: np.ndarray) -> float:
    """Compute lightweight grayscale MAE between two frames for deduplication."""
    small_a = cv2.resize(frame_a, (64, 48), interpolation=cv2.INTER_AREA)
    small_b = cv2.resize(frame_b, (64, 48), interpolation=cv2.INTER_AREA)
    gray_a = cv2.cvtColor(small_a, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_b = cv2.cvtColor(small_b, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return float(np.mean(np.abs(gray_a - gray_b)))
