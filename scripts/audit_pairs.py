"""Find and save an actual counterfactual witness of non-additive task utility."""
import itertools
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from puzzlelink.world import Robot, distance, make_world, rollout


def find():
    for seed in range(200,206):
        walls,tasks=make_world(seed,'maze')
        for start,goal in tasks:
            r=Robot(0,start,goal)
            for tick in range(55):
                r.sense(walls)
                r.plan()
                if tick%4==0:
                    unknown=[p for p in sorted(walls) if p not in r.known and 0<p[0]<22 and 0<p[1]<22]
                    pool=sorted(unknown,key=lambda p:min((distance(p,q) for q in r.route),default=50))[:8]
                    baseline=rollout(walls,r.pos,r.goal,r.known)
                    singles={p:baseline-rollout(walls,r.pos,r.goal,r.known,[p]) for p in pool}
                    for a,b in itertools.combinations(pool,2):
                        benefit=baseline-rollout(walls,r.pos,r.goal,r.known,[a,b])
                        synergy=benefit-singles[a]-singles[b]
                        if benefit>0 and synergy>0:
                            return {'found':True,'seed':seed,'layout':'maze','tick':tick,
                                'pos':r.pos,'goal':r.goal,'cells':[a,b],'baseline_steps':baseline,
                                'single_utilities':[singles[a],singles[b]],'pair_utility':benefit,
                                'synergy':synergy,'known':[[*p,v] for p,v in r.known.items()],
                                'walls':sorted(walls),'interpretation':'Counterfactual navigation utility is non-additive. This does not prove the deployed model always detects synergy.'}
                r.move(tick,walls)
                if r.completed is not None: break
    return {'found':False,'interpretation':'No positive non-additive witness found in this bounded search.'}


if __name__=='__main__':
    result=find()
    target=Path(__file__).resolve().parents[1]/'results/pair_audit.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('walls','known')},indent=2))
