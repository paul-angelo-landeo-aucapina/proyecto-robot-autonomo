"""Static floorplan loading, ToF raycasting, and persistent learned-obstacle grid."""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class WallSegment:
    """Line segment representing a fixed building wall in world meters."""

    x1: float
    y1: float
    x2: float
    y2: float


@dataclass
class Waypoint:
    """Named destination point on the floorplan."""

    id: str
    label: str
    x: float
    y: float


@dataclass
class FurnitureRect:
    """Axis-aligned rectangular furniture footprint (desks/tables) in world meters."""

    id: str
    label: str
    x: float
    y: float
    width: float
    height: float
    kind: str = "desk"


@dataclass
class DoorSegment:
    """Door opening marker along a perimeter wall in world meters."""

    id: str
    x1: float
    y1: float
    x2: float
    y2: float
    swing_dir: str = "in"


@dataclass
class LearnedObstacle:
    """Dynamic obstacle discovered by ToF or camera during robot operation."""

    x: float
    y: float
    radius_m: float = 0.16
    hits: int = 1
    label: str = "obstacle"
    last_seen_ts: float = 0.0

    def to_public_dict(self) -> Dict[str, object]:
        return {
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "radius_m": round(self.radius_m, 3),
            "hits": int(self.hits),
            "label": self.label,
        }


class FloorplanMap:
    """2D occupancy grid combining fixed building walls with learned obstacles."""

    def __init__(
        self,
        map_id: str,
        name: str,
        width_m: float,
        height_m: float,
        resolution_m: float,
        origin: Tuple[float, float, float],
        walls: List[WallSegment],
        waypoints: List[Waypoint],
        robot_radius_m: float = 0.12,
        learned_path: Optional[Path] = None,
        furniture: Optional[List[FurnitureRect]] = None,
        doors: Optional[List[DoorSegment]] = None,
    ) -> None:
        self.map_id = map_id
        self.name = name
        self.width_m = float(width_m)
        self.height_m = float(height_m)
        self.resolution_m = float(resolution_m)
        self.origin = origin
        self.walls = walls
        self.waypoints = waypoints
        self.furniture: List[FurnitureRect] = list(furniture or [])
        self.doors: List[DoorSegment] = list(doors or [])
        self.robot_radius_m = float(robot_radius_m)
        self.learned_path = learned_path

        self.cols = max(1, int(math.ceil(self.width_m / self.resolution_m)))
        self.rows = max(1, int(math.ceil(self.height_m / self.resolution_m)))

        self.static_raw = np.zeros((self.rows, self.cols), dtype=bool)
        self.static_inflated = np.zeros((self.rows, self.cols), dtype=bool)
        self.learned_obstacles: List[LearnedObstacle] = []

        self._rasterize_walls()
        if self.learned_path and self.learned_path.exists():
            self.load_learned_obstacles(self.learned_path)

    @classmethod
    def from_json(
        cls,
        json_path: Path,
        robot_radius_m: float = 0.12,
        learned_path: Optional[Path] = None,
    ) -> "FloorplanMap":
        """Load a floorplan JSON file matching the shared app/robot schema."""
        data = json.loads(Path(json_path).read_text(encoding="utf-8"))
        bounds = data["bounds_m"]
        org = data.get("origin", {"x": 0.5, "y": 0.5, "theta_deg": 0.0})
        walls = [WallSegment(**w) for w in data.get("walls", [])]
        waypoints = [Waypoint(**wp) for wp in data.get("waypoints", [])]
        furniture = [
            FurnitureRect(
                id=str(item["id"]),
                label=str(item.get("label", item["id"])),
                x=float(item["x"]),
                y=float(item["y"]),
                width=float(item["width"]),
                height=float(item["height"]),
                kind=str(item.get("kind", "desk")),
            )
            for item in data.get("furniture", [])
        ]
        doors = [
            DoorSegment(
                id=str(item["id"]),
                x1=float(item["x1"]),
                y1=float(item["y1"]),
                x2=float(item["x2"]),
                y2=float(item["y2"]),
                swing_dir=str(item.get("swing_dir", "in")),
            )
            for item in data.get("doors", [])
        ]
        return cls(
            map_id=data.get("map_id", "default_map"),
            name=data.get("name", "Building Floorplan"),
            width_m=bounds["width"],
            height_m=bounds["height"],
            resolution_m=data.get("resolution_m", 0.10),
            origin=(float(org["x"]), float(org["y"]), float(org.get("theta_deg", 0.0))),
            walls=walls,
            waypoints=waypoints,
            robot_radius_m=robot_radius_m,
            learned_path=learned_path,
            furniture=furniture,
            doors=doors,
        )

    def world_to_grid(self, x: float, y: float) -> Tuple[int, int]:
        """Convert world coordinates (meters) to (row, col) grid indices."""
        col = int(math.floor(x / self.resolution_m))
        row = int(math.floor(y / self.resolution_m))
        col = max(0, min(self.cols - 1, col))
        row = max(0, min(self.rows - 1, row))
        return row, col

    def grid_to_world(self, row: int, col: int) -> Tuple[float, float]:
        """Convert (row, col) cell indices to cell-center world coordinates (meters)."""
        return (col + 0.5) * self.resolution_m, (row + 0.5) * self.resolution_m

    def in_bounds(self, x: float, y: float) -> bool:
        return 0.0 <= x <= self.width_m and 0.0 <= y <= self.height_m

    def _rasterize_walls(self) -> None:
        self.static_raw.fill(False)
        step = self.resolution_m * 0.4
        for w in self.walls:
            length = math.hypot(w.x2 - w.x1, w.y2 - w.y1)
            steps = max(1, int(math.ceil(length / step)))
            for i in range(steps + 1):
                t = i / steps
                px = w.x1 + t * (w.x2 - w.x1)
                py = w.y1 + t * (w.y2 - w.y1)
                if self.in_bounds(px, py):
                    r, c = self.world_to_grid(px, py)
                    self.static_raw[r, c] = True

        self.static_inflated = self._inflate_mask(self.static_raw, self.robot_radius_m)

    def _inflate_mask(self, mask: np.ndarray, radius_m: float) -> np.ndarray:
        rad_cells = max(0, int(math.ceil(radius_m / self.resolution_m)))
        if rad_cells == 0:
            return mask.copy()
        inflated = mask.copy()
        ys, xs = np.nonzero(mask)
        r2 = rad_cells * rad_cells
        offsets = [
            (dy, dx)
            for dy in range(-rad_cells, rad_cells + 1)
            for dx in range(-rad_cells, rad_cells + 1)
            if (dy * dy + dx * dx) <= r2
        ]
        for cy, cx in zip(ys, xs):
            for dy, dx in offsets:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < self.rows and 0 <= nx < self.cols:
                    inflated[ny, nx] = True
        return inflated

    def is_near_static_wall(self, x: float, y: float, margin_m: float = 0.22) -> bool:
        """Return True if (x, y) lies within margin_m of any fixed wall segment."""
        for w in self.walls:
            if _point_segment_distance(x, y, w.x1, w.y1, w.x2, w.y2) <= margin_m:
                return True
        return False

    def is_inside_furniture(self, x: float, y: float, margin_m: float = 0.0) -> bool:
        """Return True if (x, y) falls within any furniture footprint expanded by margin_m."""
        for f in self.furniture:
            if (
                (f.x - margin_m) <= x <= (f.x + f.width + margin_m)
                and (f.y - margin_m) <= y <= (f.y + f.height + margin_m)
            ):
                return True
        return False

    def record_obstacle_observation(
        self,
        x: float,
        y: float,
        label: str = "obstacle",
        radius_m: float = 0.16,
        merge_dist_m: float = 0.28,
        now_ts: Optional[float] = None,
    ) -> bool:
        """
        Register an obstacle observation in world coordinates.
        Ignores detections that coincide with known static walls.
        Returns True if a new or confirmed obstacle cell changed the active map.
        """
        if not self.in_bounds(x, y) or self.is_near_static_wall(x, y, margin_m=0.22):
            return False

        ts = now_ts if now_ts is not None else time.time()
        for obs in self.learned_obstacles:
            if math.hypot(obs.x - x, obs.y - y) <= merge_dist_m:
                # Exponential moving average refines obstacle center across hits
                obs.x = 0.7 * obs.x + 0.3 * x
                obs.y = 0.7 * obs.y + 0.3 * y
                obs.hits = min(obs.hits + 1, 50)
                obs.last_seen_ts = ts
                if label != "obstacle":
                    obs.label = label
                self.save_learned_obstacles()
                return obs.hits == 2

        self.learned_obstacles.append(
            LearnedObstacle(x=x, y=y, radius_m=radius_m, hits=1, label=label, last_seen_ts=ts)
        )
        self.save_learned_obstacles()
        return False

    def decay_cleared_ray(self, x0: float, y0: float, x1: float, y1: float) -> bool:
        """
        Decrement hit counters for obstacles along a clear line-of-sight ToF ray.
        Prevents transient moving objects (like walking people) from staying permanently.
        """
        changed = False
        kept: List[LearnedObstacle] = []
        for obs in self.learned_obstacles:
            dist_to_ray = _point_segment_distance(obs.x, obs.y, x0, y0, x1, y1)
            # Only clear if ray passes directly through obstacle center and ends past it
            d_start = math.hypot(obs.x - x0, obs.y - y0)
            ray_len = math.hypot(x1 - x0, y1 - y0)
            if dist_to_ray < 0.10 and d_start + 0.12 < ray_len:
                obs.hits -= 1
                changed = True
                if obs.hits > 0:
                    kept.append(obs)
            else:
                kept.append(obs)
        if changed:
            self.learned_obstacles = kept
            self.save_learned_obstacles()
        return changed

    def clear_learned_obstacles(self) -> None:
        self.learned_obstacles.clear()
        self.save_learned_obstacles()

    def build_navigation_grid(self, min_hits: int = 2) -> np.ndarray:
        """Return combined boolean occupancy grid (True = blocked) with chassis inflation."""
        grid = self.static_inflated.copy()
        for obs in self.learned_obstacles:
            if obs.hits < min_hits:
                continue
            total_r = obs.radius_m + self.robot_radius_m
            rad_cells = int(math.ceil(total_r / self.resolution_m))
            cy, cx = self.world_to_grid(obs.x, obs.y)
            r2 = rad_cells * rad_cells
            for dy in range(-rad_cells, rad_cells + 1):
                for dx in range(-rad_cells, rad_cells + 1):
                    if dy * dy + dx * dx <= r2:
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < self.rows and 0 <= nx < self.cols:
                            grid[ny, nx] = True
        return grid

    def raycast_static_wall(
        self, x: float, y: float, angle_rad: float, max_range_m: float = 2.0
    ) -> Optional[float]:
        """Analytic ray-segment intersection against static walls."""
        dx = math.cos(angle_rad)
        dy = math.sin(angle_rad)
        best_t: Optional[float] = None
        for w in self.walls:
            sx = w.x2 - w.x1
            sy = w.y2 - w.y1
            denom = dx * sy - dy * sx
            if abs(denom) < 1e-8:
                continue
            qx = w.x1 - x
            qy = w.y1 - y
            t = (qx * sy - qy * sx) / denom
            u = (qx * dy - qy * dx) / denom
            if 0.0 <= t <= max_range_m and 0.0 <= u <= 1.0:
                if best_t is None or t < best_t:
                    best_t = t
        return best_t

    def raycast_furniture(
        self, x: float, y: float, angle_rad: float, max_range_m: float = 2.0
    ) -> Optional[float]:
        """Analytic ray-AABB intersection against reference furniture footprints."""
        dx = math.cos(angle_rad)
        dy = math.sin(angle_rad)
        best_t: Optional[float] = None
        for f in self.furniture:
            t_hit = _ray_aabb_distance(
                x, y, dx, dy, f.x, f.y, f.x + f.width, f.y + f.height, max_range_m
            )
            if t_hit is not None and (best_t is None or t_hit < best_t):
                best_t = t_hit
        return best_t

    def save_learned_obstacles(self) -> None:
        if not self.learned_path:
            return
        self.learned_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(obs) for obs in self.learned_obstacles]
        self.learned_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load_learned_obstacles(self, path: Path) -> None:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            self.learned_obstacles = [LearnedObstacle(**item) for item in raw]
        except Exception:
            self.learned_obstacles = []


def _point_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    vx = x2 - x1
    vy = y2 - y1
    len_sq = vx * vx + vy * vy
    if len_sq < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / len_sq))
    proj_x = x1 + t * vx
    proj_y = y1 + t * vy
    return math.hypot(px - proj_x, py - proj_y)


def _ray_aabb_distance(
    ox: float,
    oy: float,
    dx: float,
    dy: float,
    xmin: float,
    ymin: float,
    xmax: float,
    ymax: float,
    max_range_m: float,
) -> Optional[float]:
    """Return nearest non-negative ray hit distance against an axis-aligned box."""
    t_min = 0.0
    t_max = max_range_m
    for origin, direction, bmin, bmax in ((ox, dx, xmin, xmax), (oy, dy, ymin, ymax)):
        if abs(direction) < 1e-9:
            if origin < bmin or origin > bmax:
                return None
            continue
        inv_d = 1.0 / direction
        t1 = (bmin - origin) * inv_d
        t2 = (bmax - origin) * inv_d
        if t1 > t2:
            t1, t2 = t2, t1
        t_min = max(t_min, t1)
        t_max = min(t_max, t2)
        if t_min > t_max:
            return None
    return t_min if 0.0 <= t_min <= max_range_m else None
