"""Temporary dataset that oversamples the four hard FOTOS shoe images."""

import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dataset_shoes"
DST = ROOT / "work" / "dataset_shoes_hard"
COPIES = 10
HARD = ["fotos_2", "fotos_3", "fotos_4", "fotos_foto_1"]


def link_or_copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def main() -> None:
    for split in ("train", "val"):
        for kind in ("images", "labels"):
            (DST / kind / split).mkdir(parents=True, exist_ok=True)
            for source in (SRC / kind / split).iterdir():
                if source.is_file():
                    link_or_copy(source, DST / kind / split / source.name)
    for stem in HARD:
        image = SRC / "images" / "train" / f"{stem}.jpg"
        label = SRC / "labels" / "train" / f"{stem}.txt"
        for index in range(COPIES - 1):
            link_or_copy(image, DST / "images" / "train" / f"{stem}_x{index:02d}.jpg")
            link_or_copy(label, DST / "labels" / "train" / f"{stem}_x{index:02d}.txt")
    (DST / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnc: 1\nnames:\n  0: shoe\n", encoding="utf-8"
    )
    print("dataset hard:", DST)
    print("train:", len(list((DST / "images/train").glob("*.jpg"))), "val:", len(list((DST / "images/val").glob("*.jpg"))))


if __name__ == "__main__":
    main()
