"""Main Raspberry Pi Zero 2 W autonomous navigation, obstacle learning, and WebSocket runtime."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from floorplan_map import FloorplanMap
from localizer import IndoorLocalizer, _wrap_angle
from planner import AStarPlanner, WaypointFollower
from rl_navigator import RLNavigator
from vision_detector import CameraStream, Detection, VisionDetector

try:
    import serial
except ImportError:
    serial = None


DEFAULT_MAP_PATH = Path(__file__).resolve().parent / "maps" / "edificio_demo.json"
DEFAULT_LEARNED_PATH = Path(__file__).resolve().parent / "maps" / "learned_obstacles.json"
DEFAULT_NAV_POLICY_PATH = (
    Path(__file__).resolve().parents[1] / "ai_training" / "policies" / "nav_dqn_salon.json"
)


class SimulatedRobotLink:
    """Lightweight kinematic + ToF simulator for testing without ESP32 hardware."""

    def __init__(self, floorplan: FloorplanMap, use_furniture_obstacles: bool = True) -> None:
        self.floorplan = floorplan
        self.use_furniture_obstacles = use_furniture_obstacles
        ox, oy, odeg = floorplan.origin
        self.x = ox
        self.y = oy
        self.theta_rad = math.radians(odeg)
        self.left_pwm = 0
        self.right_pwm = 0
        self.vbat_volts = 7.95
        self.sim_obstacles: List[Tuple[float, float, float]] = []

    def send_command(self, line: str) -> None:
        line = line.strip()
        if line in ("CMD:STOP", "CMD:ESTOP"):
            self.left_pwm = 0
            self.right_pwm = 0
        elif line.startswith("CMD:") and "," in line:
            parts = line[4:].split(",")
            lin = int(float(parts[0]))
            steer = int(float(parts[1]))
            self.left_pwm = max(-255, min(255, lin - steer))
            self.right_pwm = max(-255, min(255, lin + steer))

    def step(self, dt_sec: float) -> Tuple[int, int, float, float, int, int]:
        avg_pwm = 0.5 * (self.left_pwm + self.right_pwm)
        diff_pwm = 0.5 * (self.right_pwm - self.left_pwm)
        v_lin = 0.0 if abs(avg_pwm) < 75 else (avg_pwm / 255.0) * 0.35
        omega = (diff_pwm / 135.0) * 2.2
        self.theta_rad = _wrap_angle(self.theta_rad + omega * dt_sec)
        nx = self.x + v_lin * math.cos(self.theta_rad) * dt_sec
        ny = self.y + v_lin * math.sin(self.theta_rad) * dt_sec
        blocked_by_wall = self.floorplan.is_near_static_wall(nx, ny, margin_m=0.10)
        blocked_by_furniture = (
            self.use_furniture_obstacles
            and self.floorplan.is_inside_furniture(nx, ny, margin_m=0.10)
        )
        if not blocked_by_wall and not blocked_by_furniture:
            self.x, self.y = nx, ny

        front_mm = self._sense_range_mm(self.theta_rad)
        rear_mm = self._sense_range_mm(_wrap_angle(self.theta_rad + math.pi))
        return front_mm, rear_mm, math.degrees(self.theta_rad), self.vbat_volts, self.left_pwm, self.right_pwm

    def _sense_range_mm(self, angle_rad: float) -> int:
        best_m = self.floorplan.raycast_static_wall(self.x, self.y, angle_rad, max_range_m=2.0)
        if self.use_furniture_obstacles:
            furn_m = self.floorplan.raycast_furniture(self.x, self.y, angle_rad, max_range_m=2.0)
            if furn_m is not None and (best_m is None or furn_m < best_m):
                best_m = furn_m
        dx = math.cos(angle_rad)
        dy = math.sin(angle_rad)
        for ox, oy, rad in self.sim_obstacles:
            # Ray-circle intersection
            fx = ox - self.x
            fy = oy - self.y
            proj = fx * dx + fy * dy
            if proj > 0:
                perp_sq = (fx * fx + fy * fy) - proj * proj
                if perp_sq <= rad * rad:
                    hit = proj - math.sqrt(max(0.0, rad * rad - perp_sq))
                    if hit >= 0 and (best_m is None or hit < best_m):
                        best_m = hit
        if best_m is None:
            return 2000
        return max(40, min(2000, int((best_m - 0.07) * 1000.0)))


class RobotControllerCore:
    """Coordinates localization, A* planning, obstacle learning, vision, and app commands."""

    def __init__(
        self,
        floorplan: FloorplanMap,
        detector: VisionDetector,
        sim_mode: bool = False,
        serial_port: str = "/dev/serial0",
        baudrate: int = 115200,
        nav_mode: str = "astar",
        rl_navigator: Optional[RLNavigator] = None,
        sim_use_furniture: bool = True,
    ) -> None:
        self.floorplan = floorplan
        self.detector = detector
        self.sim_mode = sim_mode
        self.localizer = IndoorLocalizer(floorplan)
        self.planner = AStarPlanner(floorplan)
        self.follower = WaypointFollower()
        self.rl_navigator = rl_navigator
        self.nav_mode = nav_mode if (rl_navigator is not None or nav_mode == "astar") else "astar"

        self.mode: str = "ESPERA"  # ESPERA | AUTONOMO | MANUAL | EVADIENDO | EMERGENCIA
        self.goal: Optional[Dict[str, Any]] = None
        self.active_path: List[Tuple[float, float]] = []
        self.manual_linear: float = 0.0
        self.manual_angular: float = 0.0
        self.last_manual_ts: float = 0.0

        self.front_mm: int = 2000
        self.rear_mm: int = 2000
        self.imu_deg: float = 0.0
        self.vbat_volts: float = 7.9
        self.last_left_pwm: int = 0
        self.last_right_pwm: int = 0
        self.prev_theta_rad: float = self.localizer.pose.theta_rad
        self.omega_rad_s: float = 0.0
        self.detections: List[Detection] = []
        self._last_replan_ts: float = 0.0

        self.sim_link = (
            SimulatedRobotLink(floorplan, use_furniture_obstacles=sim_use_furniture)
            if sim_mode
            else None
        )
        self.ser = None
        if not sim_mode and serial is not None:
            try:
                self.ser = serial.Serial(serial_port, baudrate, timeout=0.01)
            except Exception as exc:
                print(f"[WARN] Could not open UART {serial_port}: {exc}")

    def handle_app_command(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Process a JSON command received from the Android Kotlin app."""
        cmd = str(payload.get("cmd", "")).upper()
        if cmd == "E_STOP":
            self.mode = "EMERGENCIA"
            self.goal = None
            self.active_path = []
            self._send_uart("CMD:ESTOP")
            return {"ok": True, "state": self.mode}

        if cmd == "CANCEL_GOAL":
            self.goal = None
            self.active_path = []
            self.mode = "ESPERA"
            self._send_uart("CMD:STOP")
            return {"ok": True, "state": self.mode}

        if cmd == "SET_MODE":
            req_mode = str(payload.get("mode", "ESPERA")).upper()
            if req_mode in ("ESPERA", "MANUAL", "AUTONOMO"):
                self.mode = req_mode
                if req_mode == "ESPERA":
                    self.active_path = []
                    self._send_uart("CMD:STOP")
                elif req_mode in ("MANUAL", "AUTONOMO"):
                    self._send_uart("CMD:START")
            return {"ok": True, "state": self.mode}

        if cmd == "MANUAL_VEL":
            if self.mode == "MANUAL":
                self.manual_linear = max(-1.0, min(1.0, float(payload.get("linear", 0.0))))
                self.manual_angular = max(-1.0, min(1.0, float(payload.get("angular", 0.0))))
                self.last_manual_ts = time.time()
            return {"ok": True}

        if cmd == "SET_GOAL":
            gx = float(payload["x"])
            gy = float(payload["y"])
            label = str(payload.get("label", f"({gx:.2f}, {gy:.2f})"))
            self.goal = {"x": gx, "y": gy, "label": label}
            if self.nav_mode == "rl" and self.rl_navigator is not None:
                self.active_path = [(gx, gy)]
            else:
                self.active_path = self.planner.plan((self.localizer.pose.x, self.localizer.pose.y), (gx, gy))
            if self.active_path:
                self.mode = "AUTONOMO"
                self._send_uart("CMD:START")
                return {"ok": True, "path_points": len(self.active_path), "nav_mode": self.nav_mode}
            self.mode = "ESPERA"
            return {"ok": False, "error": "NO_PATH"}

        if cmd == "SET_EXPLORE":
            margin = min(0.60, max(0.35, min(self.floorplan.width_m, self.floorplan.height_m) * 0.15))
            w, h = self.floorplan.width_m, self.floorplan.height_m
            patrol = [
                (margin, margin),
                (w - margin, margin),
                (w - margin, h * 0.5),
                (margin, h * 0.5),
                (margin, h - margin),
                (w - margin, h - margin),
                (w * 0.5, h * 0.5),
            ]
            self.goal = {"x": patrol[-1][0], "y": patrol[-1][1], "label": "EXPLORE_SWEEP"}
            self.active_path = patrol
            self.mode = "AUTONOMO"
            self._send_uart("CMD:START")
            return {"ok": True, "path_points": len(self.active_path), "nav_mode": self.nav_mode}

        if cmd == "SET_POSE":
            px = float(payload.get("x", self.floorplan.origin[0]))
            py = float(payload.get("y", self.floorplan.origin[1]))
            pdeg = float(payload.get("theta_deg", self.floorplan.origin[2]))
            self.localizer.set_pose(px, py, pdeg, self.imu_deg)
            return {"ok": True}

        if cmd == "CLEAR_OBSTACLES":
            self.floorplan.clear_learned_obstacles()
            if self.goal is not None:
                self.active_path = self.planner.plan(
                    (self.localizer.pose.x, self.localizer.pose.y),
                    (self.goal["x"], self.goal["y"]),
                )
            return {"ok": True}

        return {"ok": False, "error": "UNKNOWN_CMD"}

    def step(self, dt_sec: float, frame: Any = None) -> Dict[str, Any]:
        """Run one sensing, localization, obstacle-learning, and control cycle."""
        self._poll_telemetry(dt_sec)
        pose = self.localizer.update(
            dt_sec=dt_sec,
            imu_heading_deg=self.imu_deg,
            left_pwm=self.last_left_pwm,
            right_pwm=self.last_right_pwm,
            vbat_volts=self.vbat_volts,
            front_mm=self.front_mm,
            rear_mm=self.rear_mm,
        )
        self.omega_rad_s = _wrap_angle(pose.theta_rad - self.prev_theta_rad) / max(dt_sec, 0.02)
        self.prev_theta_rad = pose.theta_rad

        self.detections = self.detector.detect(frame)
        map_changed = self._learn_obstacles_from_sensors(pose.x, pose.y, pose.theta_rad)

        if self.mode in ("AUTONOMO", "EVADIENDO") and self.goal is not None:
            if (
                self.nav_mode != "rl"
                and self.goal.get("label") != "EXPLORE_SWEEP"
                and map_changed
                and (time.time() - self._last_replan_ts > 0.4)
            ):
                self._last_replan_ts = time.time()
                self.active_path = self.planner.plan((pose.x, pose.y), (self.goal["x"], self.goal["y"]))

            visual_blocked = any(
                d.dist_est_m < 0.70 and abs(d.bearing_rad) < 0.35 for d in self.detections
            )
            if self.nav_mode in ("hybrid", "rl") and self.rl_navigator is not None:
                cmd, self.active_path = self.rl_navigator.step(
                    pose,
                    self.active_path,
                    self.front_mm,
                    self.rear_mm,
                    detections=self.detections,
                    visual_blocked=visual_blocked,
                    omega_rad_s=self.omega_rad_s,
                )
            else:
                cmd, self.active_path = self.follower.step(
                    pose, self.active_path, self.front_mm, self.rear_mm, visual_blocked=visual_blocked
                )
            self.mode = cmd.status
            if cmd.status == "ESPERA":
                self.goal = None
                self._send_uart("CMD:STOP")
            else:
                self._send_motion_pwm(cmd.linear_pwm, cmd.steer_pwm)
        elif self.mode == "MANUAL":
            if time.time() - self.last_manual_ts > 0.6:
                self.manual_linear = 0.0
                self.manual_angular = 0.0
            lin_pwm = int(self.manual_linear * 190)
            steer_pwm = int(self.manual_angular * 140)
            self._send_motion_pwm(lin_pwm, steer_pwm)

        return self.build_telemetry_payload()

    def _learn_obstacles_from_sensors(self, rx: float, ry: float, theta_rad: float) -> bool:
        changed = False
        # Clear obstacles along clean ToF line-of-sight
        clear_range_m = min(1.2, (self.front_mm + 70) / 1000.0)
        if clear_range_m > 0.25:
            cx = rx + (clear_range_m - 0.08) * math.cos(theta_rad)
            cy = ry + (clear_range_m - 0.08) * math.sin(theta_rad)
            changed |= self.floorplan.decay_cleared_ray(rx, ry, cx, cy)

        # Register close Front ToF obstruction
        if 60 <= self.front_mm <= 520:
            dist_m = (self.front_mm / 1000.0) + 0.07
            ox = rx + dist_m * math.cos(theta_rad)
            oy = ry + dist_m * math.sin(theta_rad)
            changed |= self.floorplan.record_obstacle_observation(ox, oy, label="tof_obstacle")

        # Register close camera detections projected onto the floorplan
        for det in self.detections:
            if det.conf >= 0.55 and 0.30 <= det.dist_est_m <= 1.60:
                ang = _wrap_angle(theta_rad + det.bearing_rad)
                ox = rx + det.dist_est_m * math.cos(ang)
                oy = ry + det.dist_est_m * math.sin(ang)
                changed |= self.floorplan.record_obstacle_observation(ox, oy, label=det.label)
        return changed

    def _poll_telemetry(self, dt_sec: float) -> None:
        if self.sim_link is not None:
            (
                self.front_mm,
                self.rear_mm,
                self.imu_deg,
                self.vbat_volts,
                self.last_left_pwm,
                self.last_right_pwm,
            ) = self.sim_link.step(dt_sec)
            return

        if self.ser is None or not self.ser.is_open or self.ser.in_waiting <= 0:
            return
        try:
            lines = self.ser.read(self.ser.in_waiting).decode("ascii", errors="ignore").splitlines()
            for ln in lines:
                if not ln.startswith("TEL:"):
                    continue
                parts = ln[4:].split(",")
                if len(parts) >= 4:
                    self.front_mm = int(float(parts[0]))
                    self.rear_mm = int(float(parts[1]))
                    self.imu_deg = float(parts[2])
                    self.vbat_volts = float(parts[3])
                if len(parts) >= 8:
                    self.last_left_pwm = int(float(parts[6]))
                    self.last_right_pwm = int(float(parts[7]))
        except Exception:
            pass

    def _send_motion_pwm(self, lin_pwm: int, steer_pwm: int) -> None:
        self.last_left_pwm = max(-255, min(255, lin_pwm - steer_pwm))
        self.last_right_pwm = max(-255, min(255, lin_pwm + steer_pwm))
        self._send_uart(f"CMD:{lin_pwm},{steer_pwm}")

    def _send_uart(self, line: str) -> None:
        msg = f"{line}\n"
        if self.sim_link is not None:
            self.sim_link.send_command(line)
        elif self.ser is not None and self.ser.is_open:
            try:
                self.ser.write(msg.encode("ascii"))
            except Exception:
                pass

    def build_telemetry_payload(self) -> Dict[str, Any]:
        pct = int(max(0, min(100, ((self.vbat_volts - 6.40) / (8.40 - 6.40)) * 100.0)))
        return {
            "type": "TELEMETRY",
            "ts_ms": int(time.time() * 1000),
            "state": self.mode,
            "pose": self.localizer.pose.to_public_dict(),
            "trail": self.localizer.get_trail_list(),
            "goal": self.goal,
            "path": [[round(px, 3), round(py, 3)] for px, py in self.active_path],
            "tof": {"front_mm": self.front_mm, "rear_mm": self.rear_mm},
            "battery": {"volts": round(self.vbat_volts, 2), "pct": pct},
            "detections": [d.to_public_dict() for d in self.detections],
            "learned_obstacles": [o.to_public_dict() for o in self.floorplan.learned_obstacles if o.hits >= 2],
        }


async def run_server(core: RobotControllerCore, cam: Optional[CameraStream], host: str, port: int) -> None:
    """Run the 10 Hz control loop alongside the WebSocket server."""
    import websockets

    clients: Set[Any] = set()

    async def ws_handler(websocket: Any) -> None:
        clients.add(websocket)
        try:
            async for raw in websocket:
                try:
                    data = json.loads(raw)
                    ack = core.handle_app_command(data)
                    await websocket.send(json.dumps({"type": "ACK", **ack}))
                except Exception as exc:
                    await websocket.send(json.dumps({"type": "ACK", "ok": False, "error": str(exc)}))
        finally:
            clients.discard(websocket)

    async with websockets.serve(ws_handler, host, port):
        print(f"[OK] WebSocket server listening on ws://{host}:{port}")
        last_t = time.time()
        while True:
            now = time.time()
            dt = max(0.02, now - last_t)
            last_t = now
            frame = cam.read() if cam is not None else None
            payload = core.step(dt, frame=frame)
            if clients:
                msg = json.dumps(payload)
                await asyncio.gather(*(c.send(msg) for c in list(clients)), return_exceptions=True)
            await asyncio.sleep(0.10)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RPi Zero 2 W Robot Core Control & WebSocket Server")
    parser.add_argument("--map", type=Path, default=DEFAULT_MAP_PATH, help="Path to floorplan JSON")
    parser.add_argument("--learned", type=Path, default=DEFAULT_LEARNED_PATH, help="Path to learned obstacles JSON")
    parser.add_argument("--model", type=str, default=None, help="Path to NCNN / ONNX / PT YOLO model")
    parser.add_argument("--imgsz", type=int, default=256, help="Inference image size (256 recommended)")
    parser.add_argument(
        "--nav-mode",
        type=str,
        default="astar",
        choices=["astar", "hybrid", "rl"],
        help="Navigation controller: astar (classical), hybrid (A* + RL), or rl (map-free RL)",
    )
    parser.add_argument(
        "--nav-policy",
        type=Path,
        default=None,
        help="Path to pure-NumPy RL policy JSON (nav_dqn_salon.json)",
    )
    parser.add_argument("--port-uart", type=str, default="/dev/serial0", help="UART port to DOIT ESP32")
    parser.add_argument("--ws-host", type=str, default="0.0.0.0", help="WebSocket bind host")
    parser.add_argument("--ws-port", type=int, default=8765, help="WebSocket port for Kotlin app")
    parser.add_argument("--sim", action="store_true", help="Run with built-in kinematic/ToF simulation")
    parser.add_argument(
        "--sim-empty",
        action="store_true",
        help="Ignore map furniture in --sim mode to test an empty perimeter",
    )
    parser.add_argument("--dry-run", action="store_true", help="Run one offline verification step and exit")
    return parser.parse_args()


def _load_rl_navigator(nav_mode: str, nav_policy: Optional[Path]) -> Optional[RLNavigator]:
    if nav_mode == "astar" and nav_policy is None:
        return None
    candidate = nav_policy if nav_policy is not None else DEFAULT_NAV_POLICY_PATH
    if not candidate.exists():
        if nav_mode != "astar":
            print(f"[WARN] RL policy not found at {candidate}; falling back to astar.")
        return None
    return RLNavigator(candidate)


def main() -> None:
    args = parse_args()
    floorplan = FloorplanMap.from_json(args.map, learned_path=args.learned)
    detector = VisionDetector(model_path=args.model, imgsz=args.imgsz, mock=(args.sim or args.dry_run or not args.model))
    rl_nav = _load_rl_navigator(args.nav_mode, args.nav_policy)
    core = RobotControllerCore(
        floorplan=floorplan,
        detector=detector,
        sim_mode=(args.sim or args.dry_run),
        serial_port=args.port_uart,
        nav_mode=args.nav_mode,
        rl_navigator=rl_nav,
        sim_use_furniture=not args.sim_empty,
    )

    if args.dry_run:
        wp = floorplan.waypoints[-1]
        res = core.handle_app_command({"cmd": "SET_GOAL", "x": wp.x, "y": wp.y, "label": wp.label})
        telem = core.step(0.1)
        print(f"[DRY-RUN OK] Goal ack={res} | pose={telem['pose']} | path_len={len(telem['path'])}")
        return

    cam = None if args.sim else CameraStream(width=320, height=240).start()
    try:
        asyncio.run(run_server(core, cam, args.ws_host, args.ws_port))
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down robot runtime...")
    finally:
        core._send_uart("CMD:STOP")
        if cam is not None:
            cam.stop()


if __name__ == "__main__":
    main()
