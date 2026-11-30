"""Unit tests for floorplan mapping, obstacle learning, localization, A*, and runtime."""

from __future__ import annotations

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
from robot_runtime import RobotControllerCore
from vision_detector import VisionDetector

DEMO_MAP = CORE_DIR / "maps" / "edificio_demo.json"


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


if __name__ == "__main__":
    unittest.main()
