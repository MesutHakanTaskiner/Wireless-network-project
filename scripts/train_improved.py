"""Calibrate sparse task utility, then evaluate once on untouched map/task seeds."""
import hashlib
import json
import pickle
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from puzzlelink.model import FEATURES, MODEL, dataset


def scores(y,p):
    return {'mae':float(mean_absolute_error(y,p)),
            'rmse':float(np.sqrt(mean_squared_error(y,p))),
            'r2':float(r2_score(y,p)),'positive_predictions':int(np.sum(p>0))}


def main():
    cache=MODEL.parent/'training_v2.npz'
    if cache.exists():
        with np.load(cache) as data:
            X,y,C,cy,T,ty=(data[k] for k in ('X','y','C','cy','T','ty'))
    else:
        baseline=MODEL.parent/'training_data.npz'
        if baseline.exists():
            with np.load(baseline) as data:X,y,C,cy=(data[k] for k in ('X','y','Xt','yt'))
        else:
            MODEL.parent.mkdir(exist_ok=True)
            X,y,_=dataset(range(100,118))
            C,cy,_=dataset(range(200,206))
            np.savez_compressed(baseline,X=X,y=y,Xt=C,yt=cy)
        for label,seeds in [('train',range(118,126)),('calibration',range(206,210)),('test',range(300,308))]:
            print('Generating',label,'maps',flush=True)
            a,b,_=dataset(seeds,'random')
            if label=='train':X,y=np.vstack((X,a)),np.concatenate((y,b))
            elif label=='calibration':C,cy=np.vstack((C,a)),np.concatenate((cy,b))
            else:T,ty=a,b
        np.savez_compressed(cache,X=X,y=y,C=C,cy=cy,T=T,ty=ty)
    candidates=[]
    fitted={}
    for name,model in [
        ('boosting',GradientBoostingRegressor(n_estimators=180,max_depth=3,min_samples_leaf=10,random_state=42)),
        ('forest',RandomForestRegressor(n_estimators=120,max_depth=14,min_samples_leaf=4,n_jobs=2,random_state=42))]:
        model.fit(X,y);fitted[name]=model
        raw=np.maximum(0,model.predict(C))
        for cutoff in (0,.25,.5,1,1.5,2,3,4,6):
            for scale in (.25,.5,.75,1):
                p=np.where(raw>=cutoff,raw*scale,0)
                result=scores(cy,p)
                candidates.append({'name':name,'cutoff':cutoff,'scale':scale,**result})
    zero=scores(cy,np.zeros(len(cy)))
    nonconstant=[c for c in candidates if c['positive_predictions']>=len(cy)*.05]
    feasible=[c for c in nonconstant if c['mae']<=zero['mae']*1.5]
    choice=min(feasible,key=lambda c:c['rmse']) if feasible else min(nonconstant,key=lambda c:c['mae'])
    model=fitted[choice['name']]
    # 300..307 were development diagnostics. The final benchmark is now locked
    # to a fresh, untouched 400..411 map/task split and never used for selection.
    holdout=MODEL.parent/'holdout_v2.npz'
    if holdout.exists():
        with np.load(holdout) as data:T,ty=data['T'],data['ty']
    else:
        A,a,_=dataset(range(400,406),'corners')
        B,b,_=dataset(range(406,412),'random')
        T,ty=np.vstack((A,B)),np.concatenate((a,b))
        np.savez_compressed(holdout,T=T,ty=ty)
    raw=np.maximum(0,model.predict(T))
    final=np.where(raw>=choice['cutoff'],raw*choice['scale'],0)
    test=scores(ty,final);test_zero=scores(ty,np.zeros(len(ty)))
    meta={'train_seeds':list(range(100,126)),'calibration_seeds':list(range(200,210)),
        'validation_seeds':list(range(400,412)),'test_seeds':list(range(400,412)),
        'development_seeds':list(range(300,308)),
        'train_samples':len(y),'calibration_samples':len(cy),'validation_samples':len(ty),
        'positive_labels':int(np.sum(y>0)),'negative_labels':int(np.sum(y<0)),
        'validation_mae_steps':test['mae'],'validation_r2':test['r2'],
        'validation_rmse_steps':test['rmse'],'zero_predictor_mae':test_zero['mae'],
        'zero_predictor_rmse':test_zero['rmse'],'test':test,'test_zero':test_zero,
        'selected':choice,'calibration_zero':zero,'candidates':candidates,
        'features':FEATURES,'model_kind':choice['name'],'sklearn':sklearn.__version__,
        'tasks':'corners + random in training/calibration and held-out test',
        'seed_split':'whole maps: training 100..125, calibration 200..209, development 300..307, final test 400..411',
        'selection':'min calibration RMSE subject to MAE <= 1.5*zero baseline and >=5% nonzero outputs; otherwise best nonconstant MAE',
        'label':'matched navigation rollout steps(no delivery) - steps(delivery)',
        'data_sha256':hashlib.sha256(cache.read_bytes()).hexdigest()}
    with MODEL.open('wb') as f:pickle.dump({'model':model,'features':FEATURES,'metadata':meta,'cutoff':choice['cutoff'],'scale':choice['scale']},f)
    (MODEL.parent/'metadata.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in meta.items() if k not in ('candidates','features')},indent=2))


if __name__=='__main__':main()
