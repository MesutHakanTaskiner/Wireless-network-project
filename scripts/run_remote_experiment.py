"""Measured end-to-end remote UDP experiment, with explicit network labeling."""
import argparse
import json
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from puzzlelink.engine import Config, METHODS
from puzzlelink.remote import RemoteSimulation


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--host',required=True)
    p.add_argument('--port',type=int,default=9900)
    p.add_argument('--key-file',type=Path,required=True)
    p.add_argument('--output',type=Path,default=Path('results/remote'))
    p.add_argument('--repeats',type=int,default=3)
    p.add_argument('--seed',type=int,default=1000)
    p.add_argument('--tick-seconds',type=float,default=.1)
    p.add_argument('--network-label',default='unspecified; medium not detected')
    p.add_argument('--emulate',action='store_true',help='Additionally inject configured virtual loss/delay')
    p.add_argument('--loss',type=float,default=.15)
    p.add_argument('--delay',type=int,default=2)
    p.add_argument('--budget',type=int,default=1000)
    args=p.parse_args()
    if not 1<=args.repeats<=20 or not 0<=args.tick_seconds<=5:p.error('Invalid repeats or tick-seconds')
    key=args.key_file.read_text().strip();args.output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for seed in range(args.seed,args.seed+args.repeats):
        for method in METHODS:
            config=Config.parse({'seed':seed,'layout':'maze','tasks':'random','method':method,
                'impairments':args.emulate,'loss':args.loss,'delay':args.delay,'budget':args.budget})
            sim=RemoteSimulation(config,args.host,args.port,key)
            start=time.perf_counter()
            try:
                while not sim.done:
                    tick_start=time.perf_counter();sim.step()
                    remaining=args.tick_seconds-(time.perf_counter()-tick_start)
                    if remaining>0:time.sleep(remaining)
                snapshot=sim.snapshot()
                snapshot['measurement']={'network_label':args.network_label,
                    'medium_automatically_verified':False,'wall_seconds':time.perf_counter()-start,
                    'tick_seconds_requested':args.tick_seconds,'virtual_impairments':args.emulate,
                    'rtt_definition':'DATA send to ACK receive, including application tick processing and any virtual delay'}
                filename=args.output/f'{seed}-{method}.json'
                filename.write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
                rows.append(snapshot['metrics'])
                print(f'{seed} {method}: completion={snapshot["metrics"]["completion_rate"]:.2f}, ticks={sim.tick}',flush=True)
            finally:sim.close()
    (args.output/'summary.json').write_text(json.dumps({'runs':rows,'network_label':args.network_label,
        'physical_wifi_verified':False},indent=2),encoding='utf-8')


if __name__=='__main__':main()
