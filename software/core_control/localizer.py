"""2D indoor pose estimator fusing IMU heading, PWM kinematics, and ToF wall checks."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional, Tuple

from floorplan_map import FloorplanMap


@dataclass
class Pose2D:
    x: float
    y: float
    theta_rad: float

    @property
    def theta_deg(self) -> float:
        return math.degrees(self.theta_rad)

    def to_public_dict(self) -> dict:
        return {
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "theta_deg": round(self.theta_deg, 1),
        }


class IndoorLocalizer:
    """
    Estimates (x, y, theta) on a known floorplan without wheel encoders.

    Uses:
    - MPU6050 heading (passed from ESP32 telemetry) + offset to align with map frame.
    - Calibrated PWM-to-linear-speed model scaled by 2S battery voltage.
    - Gentle ToF front/rear range snapping against known static walls when error < 0.25 m.
    """

    def __init__(
        self,
        floorplan: FloorplanMap,
        max_linear_vel: float = 0.35,
        pwm_deadzone: int = 75,
        nominal_vbat: float = 7.4,
        trail_step_m: float = 0.08,
    ) -> None:
        self.floorplan = floorplan
        self.max_linear_vel = max_linear_vel
        self.pwm_deadzone = pwm_deadzone
        self.nominal_vbat = nominal_vbat
        self.trail_step_m = trail_step_m

        ox, oy, odeg = floorplan.origin
        self.pose = Pose2D(ox, oy, math.radians(odeg))
        self.heading_offset_rad = math.radians(odeg)
        self.last_imu_deg: Optional[float] = None
        self.trail: Deque[Tuple[float, float]] = deque(maxlen=300)
        self.trail.append((round(ox, 3), round(oy, 3)))

    def set_pose(self, x: float, y: float, theta_deg: float, current_imu_deg: float = 0.0) -> None:
        """Reset robot pose and align IMU offset with the floorplan frame."""
        theta_rad = math.radians(theta_deg)
        self.pose = Pose2D(x, y, _wrap_angle(theta_rad))
        self.heading_offset_rad = _wrap_angle(theta_rad - math.radians(current_imu_deg))
        self.last_imu_deg = current_imu_deg
        self.trail.clear()
        self.trail.append((round(x, 3), round(y, 3)))

    def pwm_to_linear_speed(self, left_pwm: int, right_pwm: int, vbat_volts: float) -> float:
        """Convert applied motor PWMs into estimated forward/reverse velocity (m/s)."""
        avg_pwm = 0.5 * (left_pwm + right_pwm)
        if abs(avg_pwm) <= self.pwm_deadzone:
            return 0.0
        effective = (abs(avg_pwm) - self.pwm_deadzone) / (255.0 - self.pwm_deadzone)
        vbat_scale = max(0.75, min(1.15, vbat_volts / self.nominal_vbat)) if vbat_volts > 4.0 else 1.0
        speed = self.max_linear_vel * effective * vbat_scale
        return speed if avg_pwm >= 0 else -speed

    def update(
        self,
        dt_sec: float,
        imu_heading_deg: float,
        left_pwm: int,
        right_pwm: int,
        vbat_volts: float,
        front_mm: int,
        rear_mm: int,
    ) -> Pose2D:
        """Propagate pose over dt_sec and apply bounded ToF wall correction."""
        dt_sec = max(0.0, min(0.5, dt_sec))
        self.last_imu_deg = imu_heading_deg
        theta_rad = _wrap_angle(math.radians(imu_heading_deg) + self.heading_offset_rad)

        v_lin = self.pwm_to_linear_speed(left_pwm, right_pwm, vbat_volts)
        mid_theta = _wrap_angle(0.5 * (self.pose.theta_rad + theta_rad))

        nx = self.pose.x + v_lin * math.cos(mid_theta) * dt_sec
        ny = self.pose.y + v_lin * math.sin(mid_theta) * dt_sec

        # Clamp within floorplan bounds
        nx = max(0.10, min(self.floorplan.width_m - 0.10, nx))
        ny = max(0.10, min(self.floorplan.height_m - 0.10, ny))

        # Apply subtle wall-matching correction from Front (0°) and Rear (180°) ToF
        nx, ny = self._apply_tof_wall_correction(nx, ny, theta_rad, front_mm, rear_mm)

        self.pose = Pose2D(nx, ny, theta_rad)
        self._append_trail(nx, ny)
        return self.pose

    def _apply_tof_wall_correction(
        self, x: float, y: float, theta_rad: float, front_mm: int, rear_mm: int
    ) -> Tuple[float, float]:
        # Sensor offsets from chassis center (~7 cm forward / 7 cm rear)
        sensor_offset_m = 0.07
        for measured_mm, dir_rad in ((front_mm, theta_rad), (rear_mm, _wrap_angle(theta_rad + math.pi))):
            if not (100 <= measured_mm <= 1100):
                continue
            measured_m = (measured_mm / 1000.0) + sensor_offset_m
            expected_m = self.floorplan.raycast_static_wall(x, y, dir_rad, max_range_m=1.6)
            if expected_m is None:
                continue
            err_m = expected_m - measured_m
            # Only snap when residual matches a static wall (avoids snapping to new obstacles)
            if abs(err_m) <= 0.22:
                gain = 0.15
                x += gain * err_m * math.cos(dir_rad)
                y += gain * err_m * math.sin(dir_rad)
        return x, y

    def _append_trail(self, x: float, y: float) -> None:
        if not self.trail:
            self.trail.append((round(x, 3), round(y, 3)))
            return
        lx, ly = self.trail[-1]
        if math.hypot(x - lx, y - ly) >= self.trail_step_m:
            self.trail.append((round(x, 3), round(y, 3)))

    def get_trail_list(self) -> List[List[float]]:
        return [[px, py] for px, py in self.trail]


def _wrap_angle(rad: float) -> float:
    return math.atan2(math.sin(rad), math.cos(rad))
