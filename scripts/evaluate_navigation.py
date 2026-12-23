"""Compare navigation policies through the actual communication simulation."""
import json
import statistics
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from puzzlelink.engine import Config, Simulation


def main():
    rows = []
    for seed in range(12000, 12006):
        for navigation in ('astar', 'ppo'):
            sim = Simulation(Config(seed=seed, layout=('warehouse','maze','scattered')[seed%3],
                                    tasks='random', navigation=navigation, method='puzzlelink'))
            try:
                rows.append({**sim.run(), 'navigation': navigation})
            finally:
                sim.close()
            print(seed, navigation, flush=True)
    summary = {}
    for navigation in ('astar', 'ppo'):
        group = [r for r in rows if r['navigation'] == navigation]
        summary[navigation] = {k: statistics.mean(r[k] for r in group) for k in
                               ('completion_rate', 'penalized_completion_time', 'bytes_total', 'decision_ms_mean')}
    path = Path(__file__).resolve().parents[1] / 'results/navigation_communication.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'rows': rows, 'summary': summary,
        'design': '6 held-out map seeds, 3 robots, paired navigation methods, local UDP and emulated channel'}, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
