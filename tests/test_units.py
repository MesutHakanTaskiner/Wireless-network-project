"""Algorithm and boundary tests independent of end-to-end demonstrations."""
import json
import math
import tempfile
import unittest
from collections import deque
from pathlib import Path
import numpy as np
from puzzlelink.engine import Config, Simulation
from puzzlelink.experiments import aggregate, run_sweep
from puzzlelink.model import FEATURES, UtilityModel, features
from puzzlelink.protocol import encode, wire_size
from puzzlelink.world import Robot, astar, distance, make_world, neighbors, rollout


class AStarTests(unittest.TestCase):
    def test_shortest_path_matches_independent_bfs(self):
        for seed in range(10):
            walls,tasks=make_world(seed,'scattered','random')
            for start,goal in tasks:
                queue=deque([(start,0)]);seen={start};expected=None
                while queue:
                    p,d=queue.popleft()
                    if p==goal:expected=d;break
                    for q in neighbors(p):
                        if q not in seen and q not in walls:seen.add(q);queue.append((q,d+1))
                self.assertEqual(len(astar(start,goal,walls))-1,expected)

    def test_unreachable_goal(self):self.assertEqual(astar((1,1),(3,3),{(2,y) for y in range(5)},5),[])
    def test_blocked_start_and_goal(self):
        self.assertEqual(astar((1,1),(1,1),{(1,1)},5),[])
        self.assertEqual(astar((1,1),(3,3),{(3,3)},5),[])
    def test_same_start_goal(self):self.assertEqual(astar((1,1),(1,1),set(),5),[(1,1)])
    def test_invalid_coordinates(self):
        for p in ((-1,1),(5,1),(1.5,2),(True,2),(1,)):
            with self.subTest(p=p),self.assertRaises(ValueError):astar(p,(2,2),set(),5)
    def test_cached_routes_cannot_be_mutated(self):
        first=astar((1,1),(4,4),set(),6);first.clear()
        self.assertGreater(len(astar((1,1),(4,4),set(),6)),0)
    def test_wall_change_invalidates_path(self):
        path=astar((1,1),(4,1),set(),6)
        changed=astar((1,1),(4,1),{(2,1)},6)
        self.assertNotEqual(path,changed);self.assertNotIn((2,1),changed)


class WorldAndRobotTests(unittest.TestCase):
    def test_generation_deterministic(self):
        for layout in ('warehouse','maze','scattered'):
            self.assertEqual(make_world(1200,layout,'random'),make_world(1200,layout,'random'))
    def test_task_distribution_varies(self):
        self.assertNotEqual(make_world(1200,'maze','corners')[1],make_world(1200,'maze','random')[1])
    def test_invalid_world_mode(self):
        with self.assertRaises(ValueError):make_world(0,'invalid')
        with self.assertRaises(ValueError):make_world(0,'maze','invalid')
    def test_sensor_radius_and_freshness(self):
        r=Robot(0,(5,5),(10,10));walls={(6,5),(8,5)}
        self.assertEqual(r.sense(walls),[(6,5)])
        self.assertNotIn((8,5),r.known);self.assertEqual(r.sense(walls),[])
    def test_robot_maps_are_independent(self):
        a=Robot(0,(1,1),(3,3));b=Robot(1,(2,2),(4,4));a.known[(2,1)]=1
        self.assertNotIn((2,1),b.known)
    def test_completed_robot_does_not_move(self):
        r=Robot(0,(2,2),(2,2));r.move(1,set());r.move(2,set())
        self.assertEqual(r.completed,1);self.assertEqual(r.pos,(2,2))
    def test_rollout_preserves_input_map(self):
        known={(1,1):0};snapshot=dict(known)
        rollout(set(),(1,1),(5,5),known,[(3,3)])
        self.assertEqual(known,snapshot)


class ConfigurationTests(unittest.TestCase):
    def test_all_numeric_boundaries(self):
        for name,bad in [('seed',-1),('seed',1000001),('delay',13),('budget',199),('max_ticks',39),('loss',float('inf')),('loss',True),('seed',True),('delay',2.0)]:
            with self.subTest(name=name,bad=bad),self.assertRaises(ValueError):Config.parse({name:bad})
    def test_schema_and_types(self):
        for value in ([],None,'bad'):
            with self.assertRaises(ValueError):Config.parse(value)
        for value in ({'method':[]},{'layout':{}},{'tasks':'bad'},{'impairments':1},{'unknown':1}):
            with self.subTest(value=value),self.assertRaises(ValueError):Config.parse(value)
    def test_direct_construction_is_validated(self):
        with self.assertRaises(ValueError):Simulation(Config(budget=-100))
    def test_valid_extremes(self):
        self.assertEqual(Config.parse({'loss':.8,'delay':12,'budget':10000,'max_ticks':1000}).delay,12)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.model=UtilityModel()
    def test_train_calibration_test_splits(self):
        meta=self.model.metadata
        splits=[set(meta[k]) for k in ('train_seeds','calibration_seeds','test_seeds')]
        self.assertTrue(all(not a&b for i,a in enumerate(splits) for b in splits[i+1:]))
    def test_saved_metrics_recompute(self):
        from sklearn.metrics import mean_absolute_error
        with np.load(Path('models/holdout_v2.npz')) as data:
            pred=self.model.predict(data['T'])
            self.assertAlmostEqual(mean_absolute_error(data['ty'],pred),self.model.metadata['validation_mae_steps'])
            self.assertTrue(np.isfinite(pred).all());self.assertTrue((pred>=0).all())
    def test_empty_prediction_batch(self):self.assertEqual(self.model.predict([]),[])
    def test_missing_model_has_recovery_message(self):
        with self.assertRaisesRegex(FileNotFoundError,'train'):UtilityModel('missing-model.pkl')
    def test_features_do_not_mutate_recipient_information(self):
        known={(1,1):0};route=[(1,1),(2,1),(3,1)]
        messages=[{'cell':[2,1],'created':0,'attempts':0}]
        row=features((1,1),(3,1),known,route,messages,2,.1,1)
        self.assertEqual(len(row),len(FEATURES));self.assertTrue(np.isfinite(row).all())
        self.assertEqual(known,{(1,1):0});self.assertEqual(route,[(1,1),(2,1),(3,1)])
    def test_direct_pair_has_interaction_features(self):
        known={(1,1):0};route=[(1,1),(2,1),(3,1)]
        pair=[{'cell':[2,1],'created':0},{'cell':[2,2],'created':0}]
        row=features((1,1),(3,1),known,route,pair,1,.1,1)
        self.assertEqual(row[0],2);self.assertEqual(row[12],1)


class SerializationAndExperimentTests(unittest.TestCase):
    def test_matching_keeps_task_modes_separate(self):
        from puzzlelink.engine import METHODS
        rows=[]
        for tasks,base,delta in [('corners',10,2),('random',30,4)]:
            for method in METHODS:
                rows.append({'method':method,'seed':1000,'layout':'maze','loss':.1,'delay':2,'budget':700,'tasks':tasks,
                    'penalized_completion_time':base+(0 if method=='fifo' else delta),'bytes_total':100})
        summary=aggregate(rows)
        self.assertEqual(summary['puzzlelink']['penalized_completion_time_delta_fifo'],3)
    def test_utf8_wire_size_and_canonical_order(self):
        p={'type':'state','label':'R1 → R2'}
        self.assertEqual(wire_size(p),len(encode(p))+28)
        self.assertEqual(encode({'a':1,'b':2}),encode({'b':2,'a':1}))
    def test_nonfinite_json_is_rejected(self):
        with self.assertRaises(ValueError):encode({'x':math.nan})
    def test_invalid_repeat_count(self):
        for n in (0,-1,21,True):
            with self.assertRaises(ValueError):run_sweep(n)
    def test_completed_simulation_is_idempotent(self):
        s=Simulation(Config(method='fifo',max_ticks=40))
        try:
            s.run();before=(s.tick,dict(s.net.counts));s.step()
            self.assertEqual(before,(s.tick,dict(s.net.counts)))
        finally:s.close()
    def test_disabled_impairments_are_really_zero(self):
        s=Simulation(Config(loss=.8,delay=12,impairments=False))
        try:self.assertEqual(s.channel(0),(0,0))
        finally:s.close()
    def test_retry_limit_and_ttl_expire_once(self):
        s=Simulation(Config(method='fifo'))
        try:
            m=next(iter(s.messages.values()));m['attempts']=4
            s.eligible();count=s.metrics['expired'];s.eligible()
            self.assertTrue(m['expired']);self.assertEqual(s.metrics['expired'],count)
        finally:s.close()


if __name__=='__main__':unittest.main()
