"""Train a shared PPO navigation policy and evaluate against A* on held-out maps."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gymnasium as gym
import numpy as np
import torch
from gymnasium import spaces
from stable_baselines3 import PPO
from puzzlelink.navigation_rl import ACTIONS, MODEL, observation
from puzzlelink.world import Robot, SIZE, distance, make_world


class NavigationEnv(gym.Env):
    def __init__(self):
        self.action_space = spaces.Discrete(4)
        self.observation_space = spaces.Box(-1, 1, shape=(51,), dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        map_seed = int(self.np_random.integers(10000, 11000)) if options is None else options['map_seed']
        layout = ('warehouse', 'maze', 'scattered')[map_seed % 3]
        self.walls, tasks = make_world(map_seed, layout, 'random')
        self.robot = Robot(0, *tasks[0])
        self.robot.sense(self.walls)
        self.visits = {self.robot.pos: 1}
        self.tick = 0
        return observation(self.robot), {}

    def step(self, action):
        r = self.robot
        before = distance(r.pos, r.goal)
        dx, dy = ACTIONS[int(action)]
        target = (r.pos[0]+dx, r.pos[1]+dy)
        blocked = target in self.walls or not (0 <= target[0] < SIZE and 0 <= target[1] < SIZE)
        if not blocked:
            r.pos = target
        self.tick += 1
        r.sense(self.walls)
        self.visits[r.pos] = self.visits.get(r.pos, 0) + 1
        reached = r.pos == r.goal
        reward = .3*(before-distance(r.pos, r.goal)) - .03 - .02*min(self.visits[r.pos]-1, 5)
        reward += -0.5 if blocked else 0
        reward += 10 if reached else 0
        return observation(r), reward, reached, self.tick >= 150, {'blocked': blocked}


def evaluate(model, seeds):
    env = NavigationEnv()
    rows = []
    for seed in seeds:
        obs, _ = env.reset(options={'map_seed': seed})
        blocked = 0
        while True:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, reached, truncated, info = env.step(action)
            blocked += info['blocked']
            if reached or truncated:
                break
        walls, tasks = make_world(seed, ('warehouse','maze','scattered')[seed % 3], 'random')
        robot = Robot(0, *tasks[0])
        tick = 0
        while robot.completed is None and tick < 150:
            tick += 1
            robot.sense(walls)
            robot.move(tick, walls)
        rows.append({'seed': seed, 'ppo_success': bool(reached), 'ppo_steps': env.tick,
                     'blocked_attempts': blocked, 'astar_success': robot.completed is not None,
                     'astar_steps': tick})
    return rows


def train_ppo(steps, seed):
    model = PPO('MlpPolicy', NavigationEnv(), seed=seed, n_steps=1024, batch_size=128,
                learning_rate=0.0003, verbose=0, device='cpu')
    model.learn(total_timesteps=steps, progress_bar=False)
    return model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--steps', type=int, default=300000)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    torch.set_num_threads(2)
    if args.steps < 1:
        parser.error('--steps must be positive')
    model = train_ppo(args.steps, args.seed)
    MODEL.parent.mkdir(exist_ok=True)
    model.save(str(MODEL))
    rows = evaluate(model, range(12000, 12060))
    out = MODEL.parents[1] / 'results/navigation_ppo.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({'training_steps': args.steps, 'training_seed': args.seed,
        'training_map_seeds': '10000..10999', 'test_map_seeds': '12000..12059',
        'rows': rows}, indent=2), encoding='utf-8')
    print('PPO:', sum(r['ppo_success'] for r in rows), '/ 60; A*:',
          sum(r['astar_success'] for r in rows), '/ 60', flush=True)


if __name__ == '__main__':
    main()
