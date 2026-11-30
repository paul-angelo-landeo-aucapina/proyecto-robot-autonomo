"""Pure-NumPy DQN policy inference for Raspberry Pi Zero 2 W navigation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np

from localizer import Pose2D, _wrap_angle
from planner import MotionCommand, prune_reached_waypoints, safety_evade_command
from vision_detector import Detection


@dataclass
class _LinearLayer:
    weight: np.ndarray
    bias: np.ndarray
    activation: str


class RLNavigator:
    """
    Lightweight pure-NumPy MLP policy runner compatible with nav_dqn_salon.json.

    Consumes real hardware sensors (Front/Rear ToF, MPU6050 yaw, and monocular
    camera FOV sectors) without requiring PyTorch at runtime on the Pi Zero 2 W.
    """

    def __init__(
        self,
        policy_path: Path,
        goal_tolerance_m: float = 0.22,
        waypoint_tolerance_m: float = 0.24,
        tof_stop_mm: int = 185,
    ) -> None:
        raw = json.loads(Path(policy_path).read_text(encoding="utf-8"))
        if raw.get("format") != "mlp_dqn_v1":
            raise ValueError(f"Unsupported RL policy format: {raw.get('format')}")

        self.state_dim = int(raw["state_dim"])
        self.hfov_rad = math.radians(float(raw.get("hfov_deg", 62.2)))
        self.max_tof_mm = int(raw.get("max_tof_mm", 2000))
        self.max_cam_m = float(raw.get("max_cam_m", 2.5))
        self.goal_scale_m = float(raw.get("goal_scale_m", 4.0))
        self.omega_scale_rad_s = float(raw.get("omega_scale_rad_s", 3.0))
        self.actions: List[Tuple[int, int]] = [(int(a[0]), int(a[1])) for a in raw["actions"]]
        self.layers: List[_LinearLayer] = [
            _LinearLayer(
                weight=np.asarray(layer["weight"], dtype=np.float32),
                bias=np.asarray(layer["bias"], dtype=np.float32),
                activation=str(layer.get("activation", "linear")),
            )
            for layer in raw["layers"]
        ]

        self.goal_tolerance_m = goal_tolerance_m
        self.waypoint_tolerance_m = waypoint_tolerance_m
        self.tof_stop_mm = tof_stop_mm

    def build_observation(
        self,
        pose: Pose2D,
        target_xy: Tuple[float, float],
        front_mm: int,
        rear_mm: int,
        detections: Sequence[Detection] = (),
        omega_rad_s: float = 0.0,
    ) -> np.ndarray:
        """Construct the 8-dim normalized sensor vector matching Salon4x4NavEnv."""
        tx, ty = target_xy
        dist = math.hypot(tx - pose.x, ty - pose.y)
        heading_err = _wrap_angle(math.atan2(ty - pose.y, tx - pose.x) - pose.theta_rad)

        cam_left = self.max_cam_m
        cam_center = self.max_cam_m
        cam_right = self.max_cam_m
        half_fov = 0.5 * self.hfov_rad
        center_half = math.radians(10.0)

        for det in detections:
            if det.conf < 0.45:
                continue
            d_est = max(0.25, min(self.max_cam_m, float(det.dist_est_m)))
            b = float(det.bearing_rad)
            if abs(b) <= center_half:
                cam_center = min(cam_center, d_est)
            elif center_half < b <= half_fov:
                cam_left = min(cam_left, d_est)
            elif -half_fov <= b < -center_half:
                cam_right = min(cam_right, d_est)

        front_clamped = max(0, min(self.max_tof_mm, int(front_mm)))
        rear_clamped = max(0, min(self.max_tof_mm, int(rear_mm)))

        return np.array(
            [
                min(dist / self.goal_scale_m, 1.0),
                heading_err / math.pi,
                front_clamped / float(self.max_tof_mm),
                rear_clamped / float(self.max_tof_mm),
                cam_left / self.max_cam_m,
                cam_center / self.max_cam_m,
                cam_right / self.max_cam_m,
                max(-1.0, min(1.0, omega_rad_s / self.omega_scale_rad_s)),
            ],
            dtype=np.float32,
        )

    def predict_action_index(self, obs: np.ndarray) -> int:
        """Run forward MLP pass and return greedy Q-value action index."""
        x = np.asarray(obs, dtype=np.float32)
        for layer in self.layers:
            x = layer.weight @ x + layer.bias
            if layer.activation == "relu":
                x = np.maximum(x, 0.0)
        return int(np.argmax(x))

    def step(
        self,
        pose: Pose2D,
        path: List[Tuple[float, float]],
        front_mm: int,
        rear_mm: int,
        detections: Sequence[Detection] = (),
        visual_blocked: bool = False,
        omega_rad_s: float = 0.0,
    ) -> Tuple[MotionCommand, List[Tuple[float, float]]]:
        """Compute safe differential-drive PWM command from RL policy and hardware guards."""
        remaining, done = prune_reached_waypoints(
            pose, path, self.waypoint_tolerance_m, self.goal_tolerance_m
        )
        if done:
            return MotionCommand(0, 0, "ESPERA"), []

        evade = safety_evade_command(front_mm, rear_mm, self.tof_stop_mm, visual_blocked)
        if evade is not None:
            return evade, remaining

        obs = self.build_observation(
            pose=pose,
            target_xy=remaining[0],
            front_mm=front_mm,
            rear_mm=rear_mm,
            detections=detections,
            omega_rad_s=omega_rad_s,
        )
        action_idx = self.predict_action_index(obs)
        lin_pwm, steer_pwm = self.actions[action_idx]

        # Enforce rear safety limit if policy selects reverse near a rear obstacle
        if lin_pwm < 0 and rear_mm < 150:
            turn_dir = 1 if (front_mm % 2 == 0) else -1
            return MotionCommand(0, turn_dir * 120, "EVADIENDO"), remaining

        status = "EVADIENDO" if lin_pwm <= 0 else "AUTONOMO"
        return MotionCommand(lin_pwm, steer_pwm, status), remaining
