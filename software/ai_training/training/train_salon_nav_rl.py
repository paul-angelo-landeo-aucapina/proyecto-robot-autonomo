#!/usr/bin/env python3
"""
Hardware-aligned Double DQN navigation trainer for Raspberry Pi Zero 2 W.

Simulates a 4.0 x 4.0 m indoor room populated with randomized tables (boxes)
and chairs (circles), matching the physical AJV-PiZero v3.0 sensor suite:
  - Front VL53L0X ToF (0 deg, 40..2000 mm, 7 cm forward offset)
  - Rear VL53L0X ToF (180 deg, 40..2000 mm, 7 cm rear offset)
  - Monocular CSI-2 camera sectors across 62.2 deg HFOV (Left / Center / Right)
  - MPU6050 IMU heading & yaw rate

Exports both a PyTorch checkpoint (.pt) and a lightweight pure-NumPy JSON
policy (<100 KB) for low-RAM deployment on Raspberry Pi Zero 2 W.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

ACTION_TABLE: List[Tuple[int, int]] = [
    (155, 0),     # 0: Forward cruise
    (135, 75),    # 1: Curve left (CCW)
    (135, -75),   # 2: Curve right (CW)
    (0, 125),     # 3: Pivot left (CCW)
    (0, -125),    # 4: Pivot right (CW)
    (-125, 0),    # 5: Safety reverse
]

HFOV_DEG = 62.2
MAX_TOF_MM = 2000
MAX_CAM_M = 2.5
GOAL_SCALE_M = 4.0
OMEGA_SCALE_RAD_S = 3.0
SENSOR_OFFSET_M = 0.07
ROBOT_RADIUS_M = 0.12


@dataclass
class CircleObstacle:
    cx: float
    cy: float
    radius: float


@dataclass
class BoxObstacle:
    cx: float
    cy: float
    half_w: float
    half_h: float


def _wrap_angle(rad: float) -> float:
    return math.atan2(math.sin(rad), math.cos(rad))


def _ray_box_intersection(
    ox: float, oy: float, dx: float, dy: float, box: BoxObstacle
) -> Optional[float]:
    """Slab method ray-AABB intersection distance in meters."""
    min_x, max_x = box.cx - box.half_w, box.cx + box.half_w
    min_y, max_y = box.cy - box.half_h, box.cy + box.half_h

    tmin = 0.0
    tmax = float("inf")
    for o, d, bmin, bmax in ((ox, dx, min_x, max_x), (oy, dy, min_y, max_y)):
        if abs(d) < 1e-9:
            if o < bmin or o > bmax:
                return None
        else:
            t1 = (bmin - o) / d
            t2 = (bmax - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin if tmin >= 0.0 else None


def _ray_circle_intersection(
    ox: float, oy: float, dx: float, dy: float, circle: CircleObstacle
) -> Optional[float]:
    fx = circle.cx - ox
    fy = circle.cy - oy
    proj = fx * dx + fy * dy
    if proj <= 0.0:
        return None
    perp_sq = (fx * fx + fy * fy) - proj * proj
    r2 = circle.radius * circle.radius
    if perp_sq > r2:
        return None
    hit = proj - math.sqrt(max(0.0, r2 - perp_sq))
    return hit if hit >= 0.0 else None


class Salon4x4NavEnv:
    """10 Hz kinematic 4x4 m room simulator with chairs, tables, ToF, and camera FOV."""

    def __init__(
        self,
        width_m: float = 4.0,
        height_m: float = 4.0,
        max_steps: int = 240,
        domain_rand: bool = True,
        seed: Optional[int] = None,
    ) -> None:
        self.width_m = width_m
        self.height_m = height_m
        self.max_steps = max_steps
        self.domain_rand = domain_rand
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)

        self.state_dim = 8
        self.action_dim = len(ACTION_TABLE)

        self.x = 0.5
        self.y = 0.5
        self.theta = 0.0
        self.omega = 0.0
        self.goal_x = 3.2
        self.goal_y = 3.2
        self.steps = 0
        self.prev_dist = 0.0
        self.vel_scale = 1.0
        self.boxes: List[BoxObstacle] = []
        self.circles: List[CircleObstacle] = []

    def reset(self) -> np.ndarray:
        self.steps = 0
        self.omega = 0.0
        self.vel_scale = self.rng.uniform(0.90, 1.10) if self.domain_rand else 1.0
        self.boxes = []
        self.circles = []

        # Sample start first so obstacles never spawn on top of robot
        self.x = self.rng.uniform(0.45, self.width_m - 0.45)
        self.y = self.rng.uniform(0.45, self.height_m - 0.45)
        self.theta = self.rng.uniform(-math.pi, math.pi)

        # Sample goal at a meaningful distance
        for _ in range(40):
            gx = self.rng.uniform(0.45, self.width_m - 0.45)
            gy = self.rng.uniform(0.45, self.height_m - 0.45)
            if math.hypot(gx - self.x, gy - self.y) >= 1.35:
                self.goal_x, self.goal_y = gx, gy
                break
        else:
            self.goal_x, self.goal_y = self.width_m - 0.6, self.height_m - 0.6

        # Populate randomized tables (boxes) and chairs (circles)
        n_tables = self.rng.randint(1, 3) if self.domain_rand else 2
        n_chairs = self.rng.randint(2, 6) if self.domain_rand else 4

        for _ in range(n_tables * 6):
            if len(self.boxes) >= n_tables:
                break
            hw = self.rng.uniform(0.32, 0.55)
            hh = self.rng.uniform(0.24, 0.40)
            cx = self.rng.uniform(hw + 0.45, self.width_m - hw - 0.45)
            cy = self.rng.uniform(hh + 0.45, self.height_m - hh - 0.45)
            if self._clear_of_endpoints(cx, cy, max(hw, hh) + 0.38):
                self.boxes.append(BoxObstacle(cx, cy, hw, hh))

        for _ in range(n_chairs * 6):
            if len(self.circles) >= n_chairs:
                break
            rad = self.rng.uniform(0.18, 0.27)
            cx = self.rng.uniform(rad + 0.35, self.width_m - rad - 0.35)
            cy = self.rng.uniform(rad + 0.35, self.height_m - rad - 0.35)
            if self._clear_of_endpoints(cx, cy, rad + 0.34):
                self.circles.append(CircleObstacle(cx, cy, rad))

        self.prev_dist = math.hypot(self.goal_x - self.x, self.goal_y - self.y)
        return self._get_observation()

    def _clear_of_endpoints(self, cx: float, cy: float, min_dist: float) -> bool:
        d_start = math.hypot(cx - self.x, cy - self.y)
        d_goal = math.hypot(cx - self.goal_x, cy - self.goal_y)
        return d_start >= min_dist and d_goal >= min_dist

    def _raycast(self, angle_rad: float, max_range_m: float = 4.5) -> float:
        dx = math.cos(angle_rad)
        dy = math.sin(angle_rad)
        best = max_range_m

        # Outer 4x4 walls
        for denom, num in (
            (dx, -self.x),
            (dx, self.width_m - self.x),
            (dy, -self.y),
            (dy, self.height_m - self.y),
        ):
            if abs(denom) > 1e-8:
                t = num / denom
                if 0.0 < t < best:
                    best = t

        for box in self.boxes:
            t = _ray_box_intersection(self.x, self.y, dx, dy, box)
            if t is not None and t < best:
                best = t

        for circle in self.circles:
            t = _ray_circle_intersection(self.x, self.y, dx, dy, circle)
            if t is not None and t < best:
                best = t

        return best

    def _sense_tof_mm(self, angle_rad: float) -> int:
        dist_m = self._raycast(angle_rad, max_range_m=2.1)
        tof_mm = (dist_m - SENSOR_OFFSET_M) * 1000.0
        if self.domain_rand:
            tof_mm += float(self.np_rng.normal(0.0, 12.0))
        return int(max(40, min(MAX_TOF_MM, round(tof_mm))))

    def _sense_camera_sectors(self) -> Tuple[float, float, float]:
        """
        Simulate left / center / right monocular clearances within 62.2 deg HFOV.
        Matches vision_detector.py sign convention: positive bearing = Left (CCW).
        """
        sector_rays = {
            "left": (12.0, 21.0, 30.0),
            "center": (-8.0, 0.0, 8.0),
            "right": (-30.0, -21.0, -12.0),
        }
        clearances: Dict[str, float] = {}
        for name, offsets_deg in sector_rays.items():
            best = MAX_CAM_M
            for deg in offsets_deg:
                d = self._raycast(self.theta + math.radians(deg), max_range_m=MAX_CAM_M)
                if self.domain_rand:
                    d *= float(self.np_rng.uniform(0.90, 1.10))
                best = min(best, max(0.25, min(MAX_CAM_M, d)))
            clearances[name] = best
        return clearances["left"], clearances["center"], clearances["right"]

    def _min_obstacle_clearance(self) -> float:
        min_d = min(
            self.x,
            self.width_m - self.x,
            self.y,
            self.height_m - self.y,
        )
        for box in self.boxes:
            dx = max(abs(self.x - box.cx) - box.half_w, 0.0)
            dy = max(abs(self.y - box.cy) - box.half_h, 0.0)
            min_d = min(min_d, math.hypot(dx, dy))
        for c in self.circles:
            min_d = min(min_d, math.hypot(self.x - c.cx, self.y - c.cy) - c.radius)
        return min_d

    def _get_observation(self) -> np.ndarray:
        dx = self.goal_x - self.x
        dy = self.goal_y - self.y
        dist = math.hypot(dx, dy)
        heading_err = _wrap_angle(math.atan2(dy, dx) - self.theta)

        front_mm = self._sense_tof_mm(self.theta)
        rear_mm = self._sense_tof_mm(_wrap_angle(self.theta + math.pi))
        cam_l, cam_c, cam_r = self._sense_camera_sectors()

        return np.array(
            [
                min(dist / GOAL_SCALE_M, 1.0),
                heading_err / math.pi,
                min(front_mm, MAX_TOF_MM) / float(MAX_TOF_MM),
                min(rear_mm, MAX_TOF_MM) / float(MAX_TOF_MM),
                min(cam_l, MAX_CAM_M) / MAX_CAM_M,
                min(cam_c, MAX_CAM_M) / MAX_CAM_M,
                min(cam_r, MAX_CAM_M) / MAX_CAM_M,
                max(-1.0, min(1.0, self.omega / OMEGA_SCALE_RAD_S)),
            ],
            dtype=np.float32,
        )

    def step(self, action_idx: int) -> Tuple[np.ndarray, float, bool, Dict[str, object]]:
        self.steps += 1
        dt = 0.10  # 10 Hz matching robot_runtime.py

        lin_pwm, steer_pwm = ACTION_TABLE[action_idx]
        left_pwm = max(-255, min(255, lin_pwm - steer_pwm))
        right_pwm = max(-255, min(255, lin_pwm + steer_pwm))
        avg_pwm = 0.5 * (left_pwm + right_pwm)
        diff_pwm = 0.5 * (right_pwm - left_pwm)

        v_lin = 0.0 if abs(avg_pwm) < 75 else (avg_pwm / 255.0) * 0.35 * self.vel_scale
        omega = (diff_pwm / 135.0) * 2.2 * self.vel_scale

        self.theta = _wrap_angle(self.theta + omega * dt)
        self.omega = omega
        nx = self.x + v_lin * math.cos(self.theta) * dt
        ny = self.y + v_lin * math.sin(self.theta) * dt
        self.x = max(0.05, min(self.width_m - 0.05, nx))
        self.y = max(0.05, min(self.height_m - 0.05, ny))

        clearance = self._min_obstacle_clearance()
        dist = math.hypot(self.goal_x - self.x, self.goal_y - self.y)
        heading_err = abs(_wrap_angle(math.atan2(self.goal_y - self.y, self.goal_x - self.x) - self.theta))

        progress = self.prev_dist - dist
        self.prev_dist = dist

        reward = progress * 18.0 + 0.12 * math.cos(heading_err) - 0.05
        if action_idx in (3, 4, 5):
            reward -= 0.08  # Discourage spinning/reversing unnecessarily
        if clearance < 0.25:
            reward -= 1.2 * (0.25 - clearance) / 0.25

        done = False
        outcome = "running"

        if clearance <= ROBOT_RADIUS_M:
            reward -= 25.0
            done = True
            outcome = "collision"
        elif dist <= 0.24:
            reward += 40.0
            done = True
            outcome = "goal"
        elif self.steps >= self.max_steps:
            done = True
            outcome = "timeout"

        return self._get_observation(), reward, done, {"outcome": outcome, "dist": dist}


class RobotNavDQN(nn.Module):
    def __init__(self, state_dim: int = 8, action_dim: int = 6) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(state_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 64),
            nn.ReLU(),
            nn.Linear(64, action_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def export_policy_json(model: RobotNavDQN, json_path: Path) -> None:
    """Export trained MLP weights to a pure-NumPy JSON policy for RPi Zero 2 W."""
    layers = []
    linears = [m for m in model.net if isinstance(m, nn.Linear)]
    for idx, layer in enumerate(linears):
        layers.append(
            {
                "weight": layer.weight.detach().cpu().numpy().tolist(),
                "bias": layer.bias.detach().cpu().numpy().tolist(),
                "activation": "relu" if idx < len(linears) - 1 else "linear",
            }
        )

    payload = {
        "format": "mlp_dqn_v1",
        "state_dim": 8,
        "action_dim": len(ACTION_TABLE),
        "hfov_deg": HFOV_DEG,
        "max_tof_mm": MAX_TOF_MM,
        "max_cam_m": MAX_CAM_M,
        "goal_scale_m": GOAL_SCALE_M,
        "omega_scale_rad_s": OMEGA_SCALE_RAD_S,
        "actions": [list(a) for a in ACTION_TABLE],
        "layers": layers,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload), encoding="utf-8")


def train_salon_dqn(
    episodes: int,
    max_steps: int,
    out_dir: Path,
    seed: int = 42,
    device_str: str = "",
) -> Dict[str, object]:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    device = torch.device(
        device_str if device_str else ("cuda" if torch.cuda.is_available() else "cpu")
    )
    env = Salon4x4NavEnv(max_steps=max_steps, domain_rand=True, seed=seed)

    policy_net = RobotNavDQN(env.state_dim, env.action_dim).to(device)
    target_net = RobotNavDQN(env.state_dim, env.action_dim).to(device)
    target_net.load_state_dict(policy_net.state_dict())
    target_net.eval()

    optimizer = optim.Adam(policy_net.parameters(), lr=8e-4)
    loss_fn = nn.SmoothL1Loss()
    memory: deque = deque(maxlen=40000)

    batch_size = 64
    gamma = 0.98
    epsilon = 1.0
    epsilon_min = 0.05
    epsilon_decay = max(0.985, 0.05 ** (1.0 / max(1, int(episodes * 0.80))))

    recent_outcomes: deque = deque(maxlen=50)
    best_success_rate = -1.0
    out_dir.mkdir(parents=True, exist_ok=True)
    pt_path = out_dir / "nav_dqn_salon.pt"
    json_path = out_dir / "nav_dqn_salon.json"

    for ep in range(1, episodes + 1):
        state = env.reset()
        ep_reward = 0.0
        outcome = "timeout"

        while True:
            if random.random() < epsilon:
                action = random.randrange(env.action_dim)
            else:
                with torch.no_grad():
                    st = torch.from_numpy(state).unsqueeze(0).to(device)
                    action = int(policy_net(st).argmax(dim=1).item())

            next_state, reward, done, info = env.step(action)
            ep_reward += reward
            outcome = str(info["outcome"])
            memory.append((state, action, reward, next_state, float(done)))
            state = next_state

            if len(memory) >= batch_size:
                batch = random.sample(memory, batch_size)
                b_s, b_a, b_r, b_ns, b_d = zip(*batch)

                t_s = torch.from_numpy(np.asarray(b_s, dtype=np.float32)).to(device)
                t_a = torch.tensor(b_a, dtype=torch.long, device=device).unsqueeze(1)
                t_r = torch.tensor(b_r, dtype=torch.float32, device=device).unsqueeze(1)
                t_ns = torch.from_numpy(np.asarray(b_ns, dtype=np.float32)).to(device)
                t_d = torch.tensor(b_d, dtype=torch.float32, device=device).unsqueeze(1)

                cur_q = policy_net(t_s).gather(1, t_a)
                with torch.no_grad():
                    # Double DQN target action selection
                    next_actions = policy_net(t_ns).argmax(dim=1, keepdim=True)
                    next_q = target_net(t_ns).gather(1, next_actions)
                    target_q = t_r + (1.0 - t_d) * gamma * next_q

                loss = loss_fn(cur_q, target_q)
                optimizer.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(policy_net.parameters(), 5.0)
                optimizer.step()

            if done:
                break

        recent_outcomes.append(1 if outcome == "goal" else 0)
        epsilon = max(epsilon_min, epsilon * epsilon_decay)

        if ep % 10 == 0:
            target_net.load_state_dict(policy_net.state_dict())

        success_rate = sum(recent_outcomes) / len(recent_outcomes)
        if ep >= min(50, episodes) and success_rate >= best_success_rate:
            best_success_rate = success_rate
            torch.save(policy_net.state_dict(), pt_path)
            export_policy_json(policy_net, json_path)

        if ep % max(1, min(25, episodes // 5 or 1)) == 0 or ep == episodes:
            print(
                f"Episode {ep:4d}/{episodes} | Reward: {ep_reward:7.2f} | "
                f"Outcome: {outcome:9s} | Eps: {epsilon:.3f} | "
                f"RecentGoalRate: {success_rate * 100:5.1f}%"
            )

    if not pt_path.exists():
        torch.save(policy_net.state_dict(), pt_path)
        export_policy_json(policy_net, json_path)

    return {
        "episodes": episodes,
        "device": str(device),
        "best_recent_goal_rate": round(best_success_rate, 3),
        "pt_path": str(pt_path),
        "json_path": str(json_path),
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    default_out = Path(__file__).resolve().parents[1] / "policies"
    parser = argparse.ArgumentParser(
        description="Train hardware-aligned 4x4 m RL navigation policy for Raspberry Pi Zero 2 W"
    )
    parser.add_argument("--episodes", type=int, default=500, help="Number of training episodes")
    parser.add_argument("--max-steps", type=int, default=240, help="Max 10 Hz steps per episode")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--out-dir", type=Path, default=default_out, help="Output directory for .pt and .json")
    parser.add_argument("--device", type=str, default="", help="PyTorch device ('cuda', 'cpu', or auto)")
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    summary = train_salon_dqn(
        episodes=args.episodes,
        max_steps=args.max_steps,
        out_dir=args.out_dir,
        seed=args.seed,
        device_str=args.device,
    )
    print(f"[OK] Training complete: {json.dumps(summary)}")


if __name__ == "__main__":
    main()
