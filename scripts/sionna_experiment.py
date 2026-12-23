"""Calibrate the loopback DATA/ACK emulator with Sionna PHY and compare A* with PPO."""
import json
import sys
from pathlib import Path
from statistics import mean

import torch
from sionna.phy import config
from sionna.phy.channel import AWGN

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from puzzlelink.engine import Config, Simulation
from puzzlelink.navigation_rl import MODEL


class CalibratedSimulation(Simulation):
    def channel(self, recipient):
        # Use the measured block loss directly, without map-dependent attenuation.
        return self.config.loss, self.config.delay


def measure_channel():
    config.seed = 2027
    torch.manual_seed(2027)
    awgn = AWGN(device='cpu')
    points = []
    for db in (6, 8):
        bits = torch.randint(0, 2, (20000, 256))
        symbols = (2 * bits - 1).to(torch.complex64)
        received = awgn(symbols, 10 ** (-db / 10))
        errors = (received.real > 0) != bits.bool()
        points.append({'db': db, 'bit_errors': int(errors.sum()),
                       'block_errors': int(errors.any(dim=1).sum()),
                       'bits': bits.numel(), 'blocks': len(bits)})
    return points


def main():
    if not MODEL.is_file():
        raise SystemExit('Train the PPO policy first: python scripts/train_navigation.py')
    torch.set_num_threads(2)
    points = measure_channel()
    rows = []
    for point in points:
        loss = point['block_errors'] / point['blocks']
        print(f"Eb/N0 = {point['db']} dB, block error rate = {loss:.5f}", flush=True)
        for seed in range(18000, 18006):
            layout = ('warehouse', 'maze', 'scattered')[seed % 3]
            for policy in ('astar', 'ppo'):
                settings = Config(seed=seed, layout=layout, tasks='random', navigation=policy,
                                  method='puzzlelink', loss=loss, budget=700, delay=2)
                sim = CalibratedSimulation(settings)
                try:
                    rows.append({'db': point['db'], **sim.run()})
                finally:
                    sim.close()
        for policy in ('astar', 'ppo'):
            group = [r for r in rows if r['db'] == point['db'] and r['navigation'] == policy]
            completed = sum(round(3 * r['completion_rate']) for r in group)
            ticks = mean(r['penalized_completion_time'] for r in group)
            print(f'{policy}: {completed}/18 tasks, {ticks:.2f} capped ticks', flush=True)

    output = ROOT / 'results' / 'sionna_navigation.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({'channel': points, 'runs': rows}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
