"""Matched factor sweep. Results are measured, never populated with demo numbers."""
import argparse
import csv
import itertools
import json
import platform
import statistics
import sys
import time
from pathlib import Path
import numpy as np
import sklearn
from .engine import Config, METHODS, Simulation
from .model import UtilityModel

ROOT = Path(__file__).resolve().parent.parent


def aggregate(rows):
    groups = {}
    metrics = ['completion_rate','penalized_completion_time','completion_time',
               'bytes_total','data_bytes','ack_bytes','state_bytes','retransmissions',
               'decision_ms_mean','decision_ms_p95','timely_delivery_rate','pair_actions',
               'useful_timely_updates','useful_timely_delivery_rate','useful_deliveries']
    for method in METHODS:
        subset = [r for r in rows if r['method']==method]
        groups[method] = {'label':METHODS[method],'n':len(subset)}
        for metric in metrics:
            vals = [r.get(metric,0) for r in subset if r.get(metric,0) is not None]
            groups[method][metric] = statistics.mean(vals) if vals else None
    # Compare every method on the identical map, impairment and budget.
    key = lambda r:(r['seed'],r['layout'],r['loss'],r['delay'],r['budget'],r.get('tasks','corners'),r.get('impairments',True))
    baseline = {key(r):r for r in rows if r['method']=='fifo'}
    rng = np.random.default_rng(42)
    for method in METHODS:
        matched = [r for r in rows if r['method']==method and key(r) in baseline]
        for metric in ('penalized_completion_time','bytes_total'):
            delta = np.array([r[metric]-baseline[key(r)][metric] for r in matched],dtype=float)
            if len(delta):
                # Cluster bootstrap by map seed; repeated conditions from a map are correlated.
                seeds = sorted(set(r['seed'] for r in matched))
                clusters = [np.array([d for d,r in zip(delta,matched) if r['seed']==s]) for s in seeds]
                boots = [np.concatenate([clusters[i] for i in rng.integers(0,len(clusters),len(clusters))]).mean() for _ in range(1500)]
                groups[method][metric+'_delta_fifo'] = float(delta.mean())
                groups[method][metric+'_delta_ci95'] = np.quantile(boots,[.025,.975]).tolist()
        groups[method]['faster_than_fifo_cases'] = sum(r['penalized_completion_time']<baseline[key(r)]['penalized_completion_time'] for r in matched)
        groups[method]['slower_than_fifo_cases'] = sum(r['penalized_completion_time']>baseline[key(r)]['penalized_completion_time'] for r in matched)
    return groups


def run_sweep(repeats=10, output=ROOT/'results', progress=None):
    if type(repeats) is not int or not 1<=repeats<=20:
        raise ValueError('repeats must be an integer 1..20')
    model = UtilityModel()
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    settings = list(itertools.product(range(1000,1000+repeats),
                    ['warehouse','maze','scattered'],[.05,.35],[0,3],[400,1000],['corners','random'],METHODS))
    rows = []
    started = time.time()
    for i,(seed,layout,loss,delay,budget,tasks,method) in enumerate(settings):
        sim = Simulation(Config(seed=seed,layout=layout,loss=loss,delay=delay,budget=budget,tasks=tasks,method=method),model)
        try:
            rows.append(sim.run())
        finally:
            sim.close()
        if progress:
            progress(i+1,len(settings))
        elif (i+1)%16==0:
            print(f'{i+1}/{len(settings)} runs',flush=True)
    columns = sorted(set().union(*(r.keys() for r in rows)))
    with (output/'runs.csv.tmp').open('w',newline='',encoding='utf-8') as f:
        writer = csv.DictWriter(f,fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    (output/'runs.csv.tmp').replace(output/'runs.csv')
    result = {'runs':rows,'summary':aggregate(rows),'metadata':{
        'n_runs':len(rows),'independent_map_seeds':repeats,'elapsed_seconds':time.time()-started,
        'python':sys.version.split()[0],'platform':platform.platform(),'sklearn':sklearn.__version__,
        'numpy':np.__version__,'model':model.metadata,'scope':'single-computer UDP loopback',
        'physical_wifi_measured':False,'ci':'95% percentile bootstrap clustered by map seed, 1500 resamples',
        'conditions':'3 layouts x 2 losses x 2 delays x 2 budgets x 2 task modes x seeds x 4 methods',
        'byte_definition':'JSON UTF-8 bytes + IPv4 20 + UDP 8 per datagram. No Ethernet/Wi-Fi headers.',
        'budget_definition':'Downlink DATA plus reserved ACK bytes per attempt; uplink state bytes measured separately.',
        'timely_definition':'Unique update received before that cell was already in recipient map.',
        'time_unit':'one robot move per simulation tick; unrelated to wall-clock UI playback speed'}}
    (output/'experiments.json.tmp').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (output/'experiments.json.tmp').replace(output/'experiments.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats',type=int,default=10)
    parser.add_argument('--output',type=Path,default=ROOT/'results')
    args = parser.parse_args()
    if not 1<=args.repeats<=20:
        parser.error('--repeats must be 1..20')
    result = run_sweep(args.repeats,args.output)
    print(json.dumps(result['summary'],indent=2))
