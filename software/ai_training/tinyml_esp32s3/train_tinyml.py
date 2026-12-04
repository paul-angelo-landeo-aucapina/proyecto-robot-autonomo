#!/usr/bin/env python3
"""Train a compact PyTorch MLP (8 -> 24 -> 16 -> 4) for ESP32-S3 INT8 TinyML deployment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from dataset_builder import CLASS_NAMES, FEATURE_NAMES


class TinyMLToFNavNet(nn.Module):
    """Compact 3-layer MLP sized to fit < 4 KB in INT8 flash on ESP32-S3."""

    def __init__(self, in_dim: int = 8, num_classes: int = 4) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, 24),
            nn.ReLU(),
            nn.Linear(24, 16),
            nn.ReLU(),
            nn.Linear(16, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def train_model(
    dataset_path: Path,
    out_dir: Path,
    epochs: int = 45,
    batch_size: int = 128,
    lr: float = 3e-3,
    seed: int = 42,
) -> dict[str, float]:
    """Train, evaluate, and persist checkpoint + validation metrics."""
    torch.manual_seed(seed)
    np.random.seed(seed)

    data = np.load(dataset_path)
    x = data["x"].astype(np.float32)
    y = data["y"].astype(np.int64)

    n = len(y)
    split = int(0.8 * n)
    x_train, x_val = x[:split], x[split:]
    y_train, y_val = y[:split], y[split:]

    # Standardize zero-mean / unit-variance using train split only
    mean = x_train.mean(axis=0)
    std = np.maximum(x_train.std(axis=0), 1e-4)
    x_train_n = (x_train - mean) / std
    x_val_n = (x_val - mean) / std

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = TinyMLToFNavNet(in_dim=x.shape[1], num_classes=len(CLASS_NAMES)).to(device)

    # Extra weight on EMERGENCY_STOP (class 3) and AVOID_TURN (class 2) to minimize missed obstacles
    class_weights = torch.tensor([1.0, 1.15, 1.35, 1.6], dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    loader = DataLoader(
        TensorDataset(torch.from_numpy(x_train_n), torch.from_numpy(y_train)),
        batch_size=batch_size,
        shuffle=True,
    )

    for _ in range(epochs):
        model.train()
        for bx, by in loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            loss = criterion(model(bx), by)
            loss.backward()
            optimizer.step()

    model.eval()
    with torch.no_grad():
        logits = model(torch.from_numpy(x_val_n).to(device)).cpu().numpy()
    preds = logits.argmax(axis=1)
    val_acc = float((preds == y_val).mean())
    stop_mask = y_val == 3
    stop_recall = float((preds[stop_mask] == 3).mean()) if stop_mask.any() else 1.0

    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = out_dir / "tinyml_tof_nav.pt"
    torch.save(
        {
            "state_dict": model.cpu().state_dict(),
            "mean": mean.tolist(),
            "std": std.tolist(),
            "feature_names": list(FEATURE_NAMES),
            "class_names": list(CLASS_NAMES),
        },
        ckpt_path,
    )

    metrics = {
        "val_accuracy": round(val_acc, 4),
        "emergency_stop_recall": round(stop_recall, 4),
        "train_samples": int(len(y_train)),
        "val_samples": int(len(y_val)),
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (out_dir / "scaler.json").write_text(
        json.dumps({"mean": mean.tolist(), "std": std.tolist()}, indent=2),
        encoding="utf-8",
    )
    print(f"[OK] Trained TinyML MLP on {device} | val_acc={val_acc:.4f} | stop_recall={stop_recall:.4f}")
    return metrics


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=base / "data" / "tof_route_dataset.npz")
    parser.add_argument("--out-dir", type=Path, default=base / "artifacts")
    parser.add_argument("--epochs", type=int, default=45)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    train_model(dataset_path=args.dataset, out_dir=args.out_dir, epochs=args.epochs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
