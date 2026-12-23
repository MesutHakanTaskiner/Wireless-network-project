"""Same pair/adaptive machinery with learned, heuristic, or zero task scores."""
import json
import statistics
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from puzzlelink.engine import Config, Simulation
from puzzlelink.model import UtilityModel

ROOT=Path(__file__).resolve().parents[1]


class ControlModel:
    def __init__(self,kind,metadata):self.kind=kind;self.metadata=metadata
    def predict(self,rows):
        a=np.asarray(rows)
        if self.kind=='zero':return np.zeros(len(rows))
        return np.maximum(0,a[:,1]*.5+np.maximum(0,a[:,11])*23)


def main():
    (ROOT / 'results').mkdir(exist_ok=True)
    learned=UtilityModel();rows=[]
    policies={'learned':learned,'heuristic':ControlModel('heuristic',learned.metadata),'zero':ControlModel('zero',learned.metadata)}
    for seed in range(1000,1010):
        for layout in ('warehouse','maze','scattered'):
            for tasks in ('corners','random'):
                for policy,model in policies.items():
                    s=Simulation(Config(seed=seed,layout=layout,tasks=tasks,budget=700,delay=2,loss=.15),model)
                    try:rows.append({**s.run(),'policy':policy})
                    finally:s.close()
        print(f'ablation map seed {seed}: {len(rows)}/180',flush=True)
    metrics=('penalized_completion_time','completion_rate','bytes_total','retransmissions','useful_timely_updates')
    summary={p:{metric:statistics.mean(r[metric] for r in rows if r['policy']==p) for metric in metrics} for p in policies}
    result={'runs':rows,'summary':summary,'design':'10 held-out seeds x 3 layouts x 2 task modes x 3 utility policies = 180; same pair/adaptive mechanism',
            'heuristic':'0.5*route_hits + max(0,predicted_detour)*23; no learned parameters or hidden map',
            'zero':'all task scores zero; scheduler defers every DATA transmission'}
    (ROOT/'results/ablation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
