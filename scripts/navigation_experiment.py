"""Repeat the report's single-robot comparison and A* memory ablation."""
import argparse
import json
import sys
from pathlib import Path
from statistics import mean

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.compare_q_navigation import TabularQ, evaluate, train_dqn
from scripts.train_navigation import NavigationEnv, train_ppo


def astar_trials(seeds, local_memory):
    env = NavigationEnv()
    rows = []
    for seed in seeds:
        env.reset(options={'map_seed': seed})
        robot = env.robot
        history = []
        for tick in range(1, 151):
            if local_memory:
                x, y = robot.pos
                robot.known = {
                    cell: value for cell, value in robot.known.items()
                    if abs(cell[0] - x) <= 3 and abs(cell[1] - y) <= 3
                }
            robot.sense(env.walls)
            robot.move(tick, env.walls)
            history.append(robot.pos)
            if robot.completed is not None:
                break
        rows.append({'seed': seed, 'method': 'astar_local7' if local_memory else 'astar',
                     'success': robot.completed is not None, 'steps': tick,
                     'tail_unique_positions': len(set(history[-20:]))})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true', help='Short pipeline check with separate output')
    args = parser.parse_args()
    torch.set_num_threads(2)
    steps = 2048 if args.smoke else 150000
    training_seeds = [11] if args.smoke else [11, 29, 42]
    maps = range(16000, 16003 if args.smoke else 16120)
    summary = []
    rows = []

    def record(group, training_seed=None):
        failures = [r for r in group if not r['success']]
        metrics = {
            'method': group[0]['method'], 'train_seed': training_seed,
            'completed': len(group) - len(failures), 'tasks': len(group),
            'mean_capped_steps': mean(r['steps'] for r in group),
            'failures_with_at_most_two_tail_positions': sum(
                r['tail_unique_positions'] <= 2 for r in failures),
        }
        print(metrics, flush=True)
        summary.append(metrics)
        rows.extend(dict(row, train_seed=training_seed) for row in group)

    for local_memory in (False, True):
        record(astar_trials(maps, local_memory))
    for seed in training_seeds:
        q = TabularQ(seed)
        q.learn(steps, seed)
        record(evaluate('q_learning', q.predict, maps), seed)
        for name, train in [('ppo', train_ppo), ('dqn', train_dqn)]:
            model = train(steps, seed)
            record(evaluate(name, model.predict, maps), seed)

    filename = 'navigation_smoke.json' if args.smoke else 'navigation_results.json'
    output = ROOT / 'results' / filename
    output.parent.mkdir(exist_ok=True)
    results = {'training_steps_target': steps, 'train_seeds': training_seeds,
               'test_map_seeds': list(maps), 'summary': summary, 'rows': rows}
    output.write_text(json.dumps(results, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
