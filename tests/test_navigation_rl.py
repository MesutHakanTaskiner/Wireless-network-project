import unittest
from importlib.util import find_spec
from unittest.mock import patch
import numpy as np
from puzzlelink.engine import Config, Simulation
from puzzlelink.navigation_rl import NavigationPolicy, observation
from puzzlelink.world import Robot


class NavigationTests(unittest.TestCase):
    def test_invalid_navigation_rejected(self):
        with self.assertRaisesRegex(ValueError, 'navigation'):
            Config.parse({'navigation': 'unknown'})

    @unittest.skipUnless(find_spec('sionna'), 'Optional Sionna dependency')
    def test_calibrated_loss_does_not_accumulate_map_effects(self):
        from scripts.sionna_experiment import CalibratedSimulation
        sim = CalibratedSimulation(Config(loss=.46055, delay=2))
        self.addCleanup(sim.close)
        for _ in range(3):
            sim.step()
            for robot in sim.robots:
                self.assertEqual(sim.channel(robot.id), (.46055, 2))

    @unittest.skipUnless(find_spec('stable_baselines3'), 'Optional RL dependency')
    def test_navigation_benchmark_reproduces_memory_ablation(self):
        from scripts.navigation_experiment import astar_trials
        for local, completed, average in [(False, 120, 21.78), (True, 110, 30.61)]:
            rows = astar_trials(range(16000, 16120), local)
            self.assertEqual(sum(row['success'] for row in rows), completed)
            self.assertAlmostEqual(sum(row['steps'] for row in rows) / len(rows), average, places=2)

    def test_observation_uses_only_reported_knowledge(self):
        robot = Robot(0, (4, 4), (10, 10))
        robot.known[(4, 4)] = 0
        robot.known[(5, 4)] = 1
        result = observation(robot)
        self.assertEqual(result.shape, (51,))
        self.assertEqual(result[24], -1)
        self.assertEqual(result[25], 1)

    def test_policy_cannot_move_into_wall(self):
        class Model:
            def predict(self, obs, deterministic):
                return np.array(0), None
        policy = NavigationPolicy.__new__(NavigationPolicy)
        policy.model = Model()
        robot = Robot(0, (4, 4), (10, 10))
        policy.move(robot, 1, {(5, 4)})
        self.assertEqual(robot.pos, (4, 4))

    def test_legacy_config_defaults_to_astar_and_ppo_is_selectable(self):
        self.assertEqual(Config.parse({}).navigation, 'astar')
        with patch('puzzlelink.navigation_rl.NavigationPolicy') as policy:
            sim = Simulation(Config(navigation='ppo'))
            try:
                sim.step()
                self.assertEqual(policy.return_value.move.call_count, 3)
            finally:
                sim.close()


if __name__ == '__main__':
    unittest.main()
