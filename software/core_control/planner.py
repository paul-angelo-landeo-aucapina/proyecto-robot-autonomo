"""Global A* pathfinder and local obstacle-aware motion controller."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from floorplan_map import FloorplanMap
from localizer import Pose2D, _wrap_angle


@dataclass
class MotionCommand:
    """Normalized differential drive PWM command for ESP32 UART2."""

    linear_pwm: int
    steer_pwm: int
    status: str  # AUTONOMO | EVADIENDO | ESPERA


class AStarPlanner:
    """8-connected A* path planner on the inflated static + learned occupancy grid."""

    _NEIGHBORS = [
        (-1, 0, 1.0),
        (1, 0, 1.0),
        (0, -1, 1.0),
        (0, 1, 1.0),
        (-1, -1, math.sqrt(2.0)),
        (-1, 1, math.sqrt(2.0)),
        (1, -1, math.sqrt(2.0)),
        (1, 1, math.sqrt(2.0)),
    ]

    def __init__(self, floorplan: FloorplanMap) -> None:
        self.floorplan = floorplan

    def plan(
        self,
        start_xy: Tuple[float, float],
        goal_xy: Tuple[float, float],
        grid: Optional[np.ndarray] = None,
    ) -> List[Tuple[float, float]]:
        """Compute a smoothed path in world meters from start_xy to goal_xy."""
        occ = grid if grid is not None else self.floorplan.build_navigation_grid()
        sr, sc = self.floorplan.world_to_grid(*start_xy)
        gr, gc = self.floorplan.world_to_grid(*goal_xy)

        start_cell = self._find_nearest_free(occ, sr, sc)
        goal_cell = self._find_nearest_free(occ, gr, gc)
        if start_cell is None or goal_cell is None:
            return []
        if start_cell == goal_cell:
            return [goal_xy]

        rows, cols = occ.shape
        open_heap: List[Tuple[float, float, Tuple[int, int]]] = []
        heapq.heappush(open_heap, (self._heuristic(start_cell, goal_cell), 0.0, start_cell))
        came_from: dict[Tuple[int, int], Tuple[int, int]] = {}
        g_score: dict[Tuple[int, int], float] = {start_cell: 0.0}

        while open_heap:
            _, cur_g, cur = heapq.heappop(open_heap)
            if cur == goal_cell:
                raw_cells = self._reconstruct(came_from, cur)
                world_pts = [self.floorplan.grid_to_world(r, c) for r, c in raw_cells]
                world_pts[-1] = goal_xy
                return self._smooth_path(occ, world_pts)

            if cur_g > g_score.get(cur, float("inf")):
                continue

            cr, cc = cur
            for dr, dc, cost in self._NEIGHBORS:
                nr, nc = cr + dr, cc + dc
                if not (0 <= nr < rows and 0 <= nc < cols) or occ[nr, nc]:
                    continue
                # Prevent corner-cutting through diagonal adjacent walls
                if dr != 0 and dc != 0 and (occ[cr + dr, cc] or occ[cr, cc + dc]):
                    continue
                nxt = (nr, nc)
                tentative_g = cur_g + cost
                if tentative_g < g_score.get(nxt, float("inf")):
                    came_from[nxt] = cur
                    g_score[nxt] = tentative_g
                    f_score = tentative_g + self._heuristic(nxt, goal_cell)
                    heapq.heappush(open_heap, (f_score, tentative_g, nxt))

        return []

    @staticmethod
    def _heuristic(a: Tuple[int, int], b: Tuple[int, int]) -> float:
        dr = abs(a[0] - b[0])
        dc = abs(a[1] - b[1])
        return (dr + dc) + (math.sqrt(2.0) - 2.0) * min(dr, dc)

    @staticmethod
    def _reconstruct(
        came_from: dict[Tuple[int, int], Tuple[int, int]], cur: Tuple[int, int]
    ) -> List[Tuple[int, int]]:
        path = [cur]
        while cur in came_from:
            cur = came_from[cur]
            path.append(cur)
        path.reverse()
        return path

    @staticmethod
    def _find_nearest_free(
        occ: np.ndarray, row: int, col: int, max_radius: int = 5
    ) -> Optional[Tuple[int, int]]:
        if not occ[row, col]:
            return (row, col)
        rows, cols = occ.shape
        for rad in range(1, max_radius + 1):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    nr, nc = row + dr, col + dc
                    if 0 <= nr < rows and 0 <= nc < cols and not occ[nr, nc]:
                        return (nr, nc)
        return None

    def _smooth_path(
        self, occ: np.ndarray, points: List[Tuple[float, float]]
    ) -> List[Tuple[float, float]]:
        if len(points) <= 2:
            return points
        smoothed = [points[0]]
        anchor_idx = 0
        while anchor_idx < len(points) - 1:
            next_idx = len(points) - 1
            while next_idx > anchor_idx + 1:
                if self._line_of_sight(occ, points[anchor_idx], points[next_idx]):
                    break
                next_idx -= 1
            smoothed.append(points[next_idx])
            anchor_idx = next_idx
        return smoothed

    def _line_of_sight(
        self, occ: np.ndarray, p0: Tuple[float, float], p1: Tuple[float, float]
    ) -> bool:
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(2, int(math.ceil(dist / (self.floorplan.resolution_m * 0.5))))
        for i in range(steps + 1):
            t = i / steps
            x = p0[0] + t * (p1[0] - p0[0])
            y = p0[1] + t * (p1[1] - p0[1])
            r, c = self.floorplan.world_to_grid(x, y)
            if occ[r, c]:
                return False
        return True


def prune_reached_waypoints(
    pose: Pose2D,
    path: List[Tuple[float, float]],
    waypoint_tolerance_m: float,
    goal_tolerance_m: float,
) -> Tuple[List[Tuple[float, float]], bool]:
    """Prune intermediate waypoints within tolerance and report if final goal is reached."""
    if not path:
        return [], True

    remaining = list(path)
    while len(remaining) > 1:
        wx, wy = remaining[0]
        if math.hypot(wx - pose.x, wy - pose.y) <= waypoint_tolerance_m:
            remaining.pop(0)
        else:
            break

    tx, ty = remaining[0]
    dist_to_target = math.hypot(tx - pose.x, ty - pose.y)
    if len(remaining) == 1 and dist_to_target <= goal_tolerance_m:
        return [], True
    return remaining, False


def safety_evade_command(
    front_mm: int,
    rear_mm: int,
    tof_stop_mm: int,
    visual_blocked: bool,
) -> Optional[MotionCommand]:
    """Return immediate evasive command when ToF or close vision detects imminent collision."""
    if front_mm >= tof_stop_mm and not visual_blocked:
        return None
    turn_dir = 1 if (front_mm % 2 == 0) else -1
    if rear_mm > 150 and front_mm < 100:
        return MotionCommand(-125, turn_dir * 60, "EVADIENDO")
    return MotionCommand(0, turn_dir * 120, "EVADIENDO")


class WaypointFollower:
    """Follows an A* waypoint list while enforcing ToF and visual safety margins."""

    def __init__(
        self,
        goal_tolerance_m: float = 0.20,
        waypoint_tolerance_m: float = 0.22,
        cruise_pwm: int = 155,
        max_steer_pwm: int = 135,
        tof_slow_mm: int = 340,
        tof_stop_mm: int = 185,
    ) -> None:
        self.goal_tolerance_m = goal_tolerance_m
        self.waypoint_tolerance_m = waypoint_tolerance_m
        self.cruise_pwm = cruise_pwm
        self.max_steer_pwm = max_steer_pwm
        self.tof_slow_mm = tof_slow_mm
        self.tof_stop_mm = tof_stop_mm

    def step(
        self,
        pose: Pose2D,
        path: List[Tuple[float, float]],
        front_mm: int,
        rear_mm: int,
        visual_blocked: bool = False,
    ) -> Tuple[MotionCommand, List[Tuple[float, float]]]:
        """Compute motor PWMs and prune reached intermediate waypoints."""
        remaining, done = prune_reached_waypoints(
            pose, path, self.waypoint_tolerance_m, self.goal_tolerance_m
        )
        if done:
            return MotionCommand(0, 0, "ESPERA"), []

        evade = safety_evade_command(front_mm, rear_mm, self.tof_stop_mm, visual_blocked)
        if evade is not None:
            return evade, remaining

        tx, ty = remaining[0]
        dist_to_target = math.hypot(tx - pose.x, ty - pose.y)
        desired_heading = math.atan2(ty - pose.y, tx - pose.x)
        err_rad = _wrap_angle(desired_heading - pose.theta_rad)

        # Positive err_rad => turn CCW (Left) => in main.cpp: left = lin - steer, right = lin + steer
        steer_pwm = int(max(-self.max_steer_pwm, min(self.max_steer_pwm, err_rad * 115.0)))

        # Pivot in place if heading error exceeds ~40 degrees
        if abs(err_rad) > 0.70:
            lin_pwm = 0
            if abs(steer_pwm) < 95:
                steer_pwm = 95 if steer_pwm >= 0 else -95
        else:
            scale = 1.0
            if front_mm < self.tof_slow_mm:
                scale = max(0.55, (front_mm - self.tof_stop_mm) / max(1, self.tof_slow_mm - self.tof_stop_mm))
            if len(remaining) == 1 and dist_to_target < 0.45:
                scale = min(scale, max(0.65, dist_to_target / 0.45))
            lin_pwm = int(self.cruise_pwm * scale)

        return MotionCommand(lin_pwm, steer_pwm, "AUTONOMO"), remaining
