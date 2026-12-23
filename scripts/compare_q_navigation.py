"""Exploratory Q-learning and DQN navigation comparison on unseen maps."""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from stable_baselines3 import DQN, PPO
from scripts.train_navigation import NavigationEnv
from puzzlelink.navigation_rl import MODEL
from puzzlelink.world import Robot, make_world


def discrete_state(obs):
    # Immediate four cells, plus a coarse bearing to the goal.
    neighbours = (obs[25], obs[23], obs[31], obs[17])
    return tuple(int(x) for x in neighbours) + tuple(int(np.sign(x)) for x in obs[-2:])


class TabularQ:
    def __init__(self, seed):
        self.values = defaultdict(lambda: np.zeros(4))
        self.rng = np.random.default_rng(seed)

    def predict(self, obs, deterministic=True):
        values = self.values.get(discrete_state(obs), np.zeros(4))
        return int(np.argmax(values)), None

    def learn(self, steps, seed):
        env = NavigationEnv()
        obs, _ = env.reset(seed=seed)
        for step in range(steps):
            key = discrete_state(obs)
            epsilon = max(.05, 1 - .95*step/(steps*.8))
            action = int(self.rng.integers(4)) if self.rng.random() < epsilon else int(np.argmax(self.values[key]))
            new_obs, reward, done, truncated, _ = env.step(action)
            target = reward + (0 if done else .98 * np.max(self.values[discrete_state(new_obs)]))
            self.values[key][action] += .1*(target-self.values[key][action])
            obs = env.reset()[0] if done or truncated else new_obs


def evaluate(name, predict, seeds):
    env = NavigationEnv()
    rows = []
    for seed in seeds:
        obs, _ = env.reset(options={'map_seed': seed})
        blocked = 0
        history = [env.robot.pos]
        while True:
            action, _ = predict(obs, deterministic=True)
            obs, _, success, truncated, info = env.step(action)
            blocked += info['blocked']
            history.append(env.robot.pos)
            if success or truncated:
                break
        rows.append({'seed': seed, 'method': name, 'success': bool(success),
                     'steps': env.tick, 'blocked': blocked,
                     'tail_unique_positions': len(set(history[-20:]))})
    return rows


def train_dqn(steps, seed):
    model = DQN('MlpPolicy', NavigationEnv(), learning_rate=.0003, buffer_size=50000,
                learning_starts=1000, batch_size=64, gamma=.98, train_freq=4,
                target_update_interval=1000, exploration_fraction=.8, exploration_final_eps=.05,
                seed=seed, device='cpu', verbose=0)
    model.learn(total_timesteps=steps)
    return model


def main():
    torch.set_num_threads(2)
    ppo = PPO.load(str(MODEL), device='cpu')
    seeds = range(12100, 12160)
    steps = 300000
    q = TabularQ(42)
    print('Training tabular Q-learning', flush=True)
    q.learn(steps, 42)
    rows = evaluate('q_learning', q.predict, seeds)
    print('Training DQN', flush=True)
    model = train_dqn(steps, 42)
    model.save(str(ROOT/'models/navigation_dqn.zip'))
    rows += evaluate('dqn', model.predict, seeds)
    rows += evaluate('ppo', ppo.predict, seeds)
    for seed in seeds:
        walls, tasks = make_world(seed, ('warehouse','maze','scattered')[seed % 3], 'random')
        robot = Robot(0, *tasks[0])
        tick = 0
        while robot.completed is None and tick < 150:
            tick += 1
            robot.sense(walls)
            robot.move(tick, walls)
        rows.append({'seed':seed, 'method':'astar', 'success':robot.completed is not None,
                     'steps':tick, 'blocked':0})
    summary = {}
    for method in ('astar','ppo','q_learning','dqn'):
        group = [row for row in rows if row['method'] == method]
        successes = [row['steps'] for row in group if row['success']]
        summary[method] = {'completed':len(successes), 'tasks':len(group),
                           'success_rate':len(successes)/len(group),
                           'mean_penalized_steps':float(np.mean([row['steps'] for row in group])),
                           'mean_success_steps':float(np.mean(successes)) if successes else None,
                           'mean_blocked':float(np.mean([row['blocked'] for row in group]))}
    output = ROOT/'results/navigation_q_comparison.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({'training_steps':steps,'training_seed':42,
        'training_maps':'10000..10999','test_maps':'12100..12159',
        'design':'single robot, independent matched maps, 150-step cap; PPO previously trained for 300000 steps',
        'summary':summary,'rows':rows},indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__ == '__main__':
    main()
