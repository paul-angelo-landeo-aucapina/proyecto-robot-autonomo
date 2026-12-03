"""Unit tests for floorplan mapping, obstacle learning, localization, A*, and runtime."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parents[1]
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from floorplan_map import FloorplanMap
from localizer import IndoorLocalizer
from planner import AStarPlanner, WaypointFollower
from rl_navigator import RLNavigator
from robot_runtime import RobotControllerCore
from vision_detector import Detection, VisionDetector

DEMO_MAP = CORE_DIR / "maps" / "edificio_demo.json"
SALON_MAP = CORE_DIR / "maps" / "salon_4x4.json"
ESTACIONES_3X4_MAP = CORE_DIR / "maps" / "salon_estaciones_3x4.json"
PUPITRES_3X4_MAP = CORE_DIR / "maps" / "salon_pupitres_3x4.json"


class CoreControlTests(unittest.TestCase):
    def test_floorplan_learns_and_persists_obstacle_ignoring_walls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            learned_file = Path(tmp) / "learned.json"
            fp = FloorplanMap.from_json(DEMO_MAP, learned_path=learned_file)

            # Near wall (4.5, 2.0) must be ignored as static wall
            self.assertFalse(fp.record_obstacle_observation(4.52, 2.0))
            self.assertEqual(len(fp.learned_obstacles), 0)

            # Open-space obstacle needs >= 2 hits to become active in navigation grid
            self.assertFalse(fp.record_obstacle_observation(2.50, 3.00))
            self.assertTrue(fp.record_obstacle_observation(2.54, 3.02))
            self.assertTrue(learned_file.exists())

            # Reload from disk and verify persistence
            fp2 = FloorplanMap.from_json(DEMO_MAP, learned_path=learned_file)
            self.assertEqual(len(fp2.learned_obstacles), 1)
            self.assertEqual(fp2.learned_obstacles[0].hits, 2)

            # Clear ray passing straight through obstacle decays hits back down
            self.assertTrue(fp2.decay_cleared_ray(1.5, 3.0, 3.5, 3.0))
            self.assertTrue(fp2.decay_cleared_ray(1.5, 3.0, 3.5, 3.0))
            self.assertEqual(len(fp2.learned_obstacles), 0)

    def test_astar_replans_around_learned_obstacle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = FloorplanMap.from_json(DEMO_MAP, learned_path=Path(tmp) / "learned.json")
            planner = AStarPlanner(fp)

            path_clear = planner.plan((1.0, 1.0), (6.2, 4.0))
            self.assertGreaterEqual(len(path_clear), 2)
            clear_max_y = max(pt[1] for pt in path_clear)
            self.assertLess(clear_max_y, 6.0)

            # Block the lower doorway gap [5.4..6.8] forcing A* to detour above y=6.9
            for oy in (5.65, 6.15, 6.65):
                fp.record_obstacle_observation(4.5, oy)
                fp.record_obstacle_observation(4.5, oy)

            path_blocked = planner.plan((1.0, 1.0), (6.2, 4.0))
            self.assertGreaterEqual(len(path_blocked), 2)
            max_y = max(pt[1] for pt in path_blocked)
            self.assertGreater(max_y, 6.9)

    def test_localizer_dead_reckoning_and_tof_wall_snap(self) -> None:
        fp = FloorplanMap.from_json(DEMO_MAP)
        loc = IndoorLocalizer(fp)
        loc.set_pose(1.0, 1.0, 0.0, current_imu_deg=0.0)

        # Move forward for 1.0s at 180 PWM facing +X
        for _ in range(10):
            pose = loc.update(
                dt_sec=0.1,
                imu_heading_deg=0.0,
                left_pwm=180,
                right_pwm=180,
                vbat_volts=7.4,
                front_mm=2000,
                rear_mm=2000,
            )
        self.assertGreater(pose.x, 1.15)
        self.assertAlmostEqual(pose.y, 1.0, delta=0.05)

        # Wall at x=4.5 is 0.50m ahead if robot is at x=4.0 -> ToF reads 430mm (0.43m + 0.07m offset)
        loc.set_pose(3.90, 1.0, 0.0, current_imu_deg=0.0)
        snapped = loc.update(
            dt_sec=0.05,
            imu_heading_deg=0.0,
            left_pwm=0,
            right_pwm=0,
            vbat_volts=7.4,
            front_mm=430,
            rear_mm=2000,
        )
        self.assertGreater(snapped.x, 3.90)

    def test_runtime_sim_goal_and_estop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = FloorplanMap.from_json(DEMO_MAP, learned_path=Path(tmp) / "learned.json")
            core = RobotControllerCore(
                floorplan=fp,
                detector=VisionDetector(mock=True),
                sim_mode=True,
            )
            ack = core.handle_app_command({"cmd": "SET_GOAL", "x": 3.5, "y": 6.5, "label": "PASILLO"})
            self.assertTrue(ack["ok"])
            self.assertEqual(core.mode, "AUTONOMO")

            telem = core.step(0.1)
            self.assertEqual(telem["type"], "TELEMETRY")
            self.assertEqual(telem["goal"]["label"], "PASILLO")

            # Emergency stop immediately halts
            core.handle_app_command({"cmd": "E_STOP"})
            self.assertEqual(core.mode, "EMERGENCIA")
            self.assertEqual(core.sim_link.left_pwm, 0)
            self.assertEqual(core.sim_link.right_pwm, 0)

    def test_waypoint_follower_stops_on_tof_obstacle(self) -> None:
        fp = FloorplanMap.from_json(DEMO_MAP)
        loc = IndoorLocalizer(fp)
        follower = WaypointFollower()
        cmd, _ = follower.step(loc.pose, [(3.0, 1.0)], front_mm=120, rear_mm=500)
        self.assertEqual(cmd.status, "EVADIENDO")
        self.assertLessEqual(cmd.linear_pwm, 0)

    def test_salon_4x4_learns_furniture_ignoring_perimeter_walls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = FloorplanMap.from_json(SALON_MAP, learned_path=Path(tmp) / "learned.json")
            self.assertEqual(fp.width_m, 4.0)
            self.assertEqual(fp.height_m, 4.0)
            # Outer wall at y=0.0 must not be stored as a dynamic obstacle
            self.assertFalse(fp.record_obstacle_observation(2.0, 0.05, label="tof_obstacle"))
            self.assertEqual(len(fp.learned_obstacles), 0)
            # Chair in middle of room is learned after 2 hits
            self.assertFalse(fp.record_obstacle_observation(1.8, 1.8, label="chair"))
            self.assertTrue(fp.record_obstacle_observation(1.82, 1.81, label="chair"))
            self.assertEqual(fp.learned_obstacles[0].label, "chair")

    def test_rl_navigator_observation_and_safety_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            policy_file = Path(tmp) / "policy.json"
            policy_payload = {
                "format": "mlp_dqn_v1",
                "state_dim": 8,
                "action_dim": 2,
                "hfov_deg": 62.2,
                "max_tof_mm": 2000,
                "max_cam_m": 2.5,
                "goal_scale_m": 4.0,
                "omega_scale_rad_s": 3.0,
                "actions": [[155, 0], [-125, 0]],
                "layers": [
                    {
                        "weight": [[0.0] * 8 for _ in range(2)],
                        "bias": [1.0, 0.0],
                        "activation": "linear",
                    }
                ],
            }
            policy_file.write_text(json.dumps(policy_payload), encoding="utf-8")
            nav = RLNavigator(policy_file)

            fp = FloorplanMap.from_json(SALON_MAP)
            loc = IndoorLocalizer(fp)
            dets = [
                Detection(label="chair", conf=0.9, bbox=(10, 10, 50, 50), dist_est_m=0.8, bearing_rad=math.radians(20.0)),
                Detection(label="dining_table", conf=0.85, bbox=(200, 10, 260, 80), dist_est_m=1.2, bearing_rad=math.radians(-20.0)),
            ]
            obs = nav.build_observation(loc.pose, (3.0, 0.5), front_mm=1000, rear_mm=1500, detections=dets)
            self.assertEqual(obs.shape, (8,))
            self.assertAlmostEqual(float(obs[4]), 0.8 / 2.5, places=3)  # Left sector (+20 deg)
            self.assertAlmostEqual(float(obs[5]), 1.0, places=3)        # Center sector clear
            self.assertAlmostEqual(float(obs[6]), 1.2 / 2.5, places=3)  # Right sector (-20 deg)

            cmd, _ = nav.step(loc.pose, [(3.0, 0.5)], front_mm=1000, rear_mm=1500, detections=dets)
            self.assertEqual((cmd.linear_pwm, cmd.steer_pwm), (155, 0))

            # Front ToF below stop threshold overrides RL policy
            cmd_stop, _ = nav.step(loc.pose, [(3.0, 0.5)], front_mm=110, rear_mm=500, detections=dets)
            self.assertEqual(cmd_stop.status, "EVADIENDO")
            self.assertLessEqual(cmd_stop.linear_pwm, 0)

    def test_runtime_rl_and_explore_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            policy_file = Path(tmp) / "policy.json"
            policy_file.write_text(
                json.dumps(
                    {
                        "format": "mlp_dqn_v1",
                        "state_dim": 8,
                        "action_dim": 1,
                        "actions": [[155, 0]],
                        "layers": [{"weight": [[0.0] * 8], "bias": [1.0], "activation": "linear"}],
                    }
                ),
                encoding="utf-8",
            )
            fp = FloorplanMap.from_json(SALON_MAP, learned_path=Path(tmp) / "learned.json")
            nav = RLNavigator(policy_file)
            core = RobotControllerCore(
                floorplan=fp,
                detector=VisionDetector(mock=True),
                sim_mode=True,
                nav_mode="rl",
                rl_navigator=nav,
            )
            ack = core.handle_app_command({"cmd": "SET_EXPLORE"})
            self.assertTrue(ack["ok"])
            self.assertGreaterEqual(ack["path_points"], 4)
            telem = core.step(0.1)
            self.assertEqual(telem["goal"]["label"], "EXPLORE_SWEEP")

    def test_vision_detector_resolves_custom_class_ids(self) -> None:
        det = VisionDetector(mock=True)
        resolved = det._resolve_model_classes(
            {0: "person", 1: "chair", 2: "dining table", 3: "potted plant", 4: "unrelated"}
        )
        self.assertEqual(
            resolved,
            {0: "person", 1: "chair", 2: "dining_table", 3: "potted_plant"},
        )

    def test_3x4_salons_keep_interior_free_and_isolate_tof_wall_raycast(self) -> None:
        for map_path, expected_furn_min, probe_pt in (
            (ESTACIONES_3X4_MAP, 8, (1.30, 2.15)),
            (PUPITRES_3X4_MAP, 18, (0.92, 2.89)),
        ):
            fp = FloorplanMap.from_json(map_path)
            self.assertEqual(fp.width_m, 3.0)
            self.assertEqual(fp.height_m, 4.0)
            self.assertEqual(fp.resolution_m, 0.05)
            self.assertGreaterEqual(len(fp.furniture), expected_furn_min)
            self.assertEqual(len(fp.doors), 1)

            # Interior desks remain unblocked in static_raw so they are discovered dynamically
            r, c = fp.world_to_grid(*probe_pt)
            self.assertFalse(bool(fp.static_raw[r, c]))

            # Every waypoint is in navigable free space outside furniture footprints
            for wp in fp.waypoints:
                self.assertFalse(
                    fp.is_inside_furniture(wp.x, wp.y, margin_m=0.05),
                    f"Waypoint {wp.id} overlaps furniture in {map_path.name}",
                )

        fp_est = FloorplanMap.from_json(ESTACIONES_3X4_MAP)
        wall_dist = fp_est.raycast_static_wall(1.88, 2.15, math.pi, max_range_m=3.0)
        furn_dist = fp_est.raycast_furniture(1.88, 2.15, math.pi, max_range_m=3.0)
        self.assertIsNotNone(wall_dist)
        self.assertIsNotNone(furn_dist)
        self.assertAlmostEqual(wall_dist, 1.88, places=2)
        self.assertAlmostEqual(furn_dist, 0.28, places=2)

    def test_sim_discovers_and_avoids_desks_on_3x4_salons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = FloorplanMap.from_json(ESTACIONES_3X4_MAP, learned_path=Path(tmp) / "est.json")
            core = RobotControllerCore(
                floorplan=fp,
                detector=VisionDetector(mock=True),
                sim_mode=True,
                sim_use_furniture=True,
            )
            # Start facing -X directly across MESA_CENTRAL toward P3
            core.localizer.set_pose(2.05, 2.15, 180.0, current_imu_deg=0.0)
            core.sim_link.x, core.sim_link.y, core.sim_link.theta_rad = 2.05, 2.15, math.pi

            ack = core.handle_app_command({"cmd": "SET_GOAL", "x": 0.72, "y": 1.92, "label": "P3"})
            self.assertTrue(ack["ok"])

            for _ in range(50):
                core.step(0.1)
                self.assertFalse(
                    fp.is_inside_furniture(core.sim_link.x, core.sim_link.y, margin_m=0.02)
                )

            self.assertGreaterEqual(len(fp.learned_obstacles), 1)
            self.assertTrue(any(obs.hits >= 2 for obs in fp.learned_obstacles))

            # Verify A* still connects origin to every waypoint after learning obstacle(s)
            planner = AStarPlanner(fp)
            ox, oy, _ = fp.origin
            for wp in fp.waypoints:
                path = planner.plan((ox, oy), (wp.x, wp.y))
                self.assertGreaterEqual(len(path), 1, f"No path to {wp.label}")

        with tempfile.TemporaryDirectory() as tmp:
            fp_pup = FloorplanMap.from_json(PUPITRES_3X4_MAP, learned_path=Path(tmp) / "pup.json")
            core_pup = RobotControllerCore(
                floorplan=fp_pup,
                detector=VisionDetector(mock=True),
                sim_mode=True,
                sim_use_furniture=True,
            )
            ack = core_pup.handle_app_command({"cmd": "SET_GOAL", "x": 1.28, "y": 3.55, "label": "FONDO PASILLO 2"})
            self.assertTrue(ack["ok"])
            for _ in range(30):
                core_pup.step(0.1)
                self.assertFalse(
                    fp_pup.is_inside_furniture(core_pup.sim_link.x, core_pup.sim_link.y, margin_m=0.02)
                )


if __name__ == "__main__":
    unittest.main()
