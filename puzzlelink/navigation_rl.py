"""Experimental PPO navigation trained offline on locally observed maps."""
from pathlib import Path
import numpy as np
from .world import SIZE

MODEL = Path(__file__).resolve().parent.parent / 'models' / 'navigation_ppo.zip'
ACTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def observation(robot):
    """A robot-centred window plus relative goal, using only local knowledge."""
    x, y = robot.pos
    cells = []
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            p = (x + dx, y + dy)
            cells.append(1.0 if p in robot.known and robot.known[p] else
                         -1.0 if p in robot.known else 0.0)
    return np.asarray(cells + [(robot.goal[0]-x)/SIZE, (robot.goal[1]-y)/SIZE], dtype=np.float32)


class NavigationPolicy:
    def __init__(self, path=MODEL):
        if not path.exists():
            raise FileNotFoundError(f'Navigation model missing: {path}. Run python scripts/train_navigation.py')
        try:
            from stable_baselines3 import PPO
        except ImportError as exc:
            raise RuntimeError("Install PPO dependencies with python -m pip install -r requirements-rl.txt") from exc
        self.model = PPO.load(str(path), device='cpu')

    def move(self, robot, tick, walls):
        if robot.completed is not None:
            return
        robot.plan()
        action, _ = self.model.predict(observation(robot), deterministic=True)
        dx, dy = ACTIONS[int(action)]
        target = (robot.pos[0]+dx, robot.pos[1]+dy)
        if 0 <= target[0] < SIZE and 0 <= target[1] < SIZE and target not in walls:
            robot.pos = target
            robot.trail.append(target)
            robot.plan()
        if robot.pos == robot.goal:
            robot.completed = tick
