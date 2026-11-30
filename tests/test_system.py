import copy
import unittest
from puzzlelink.engine import Config, Simulation
from puzzlelink.model import FEATURES, UtilityModel, features
from puzzlelink.protocol import LocalUDP, wire_size
from puzzlelink.world import SIZE, astar, distance, make_world, rollout


class ProtocolTests(unittest.TestCase):
    def test_actual_udp_payload_delay_and_full_loss(self):
        net = LocalUDP(13)
        try:
            packet = {'type':'data','robot':0,'items':[]}
            self.assertTrue(net.send(packet,0,delay=3,loss=0,key='a'))
            self.assertEqual(net.due(2),[])
            self.assertEqual(net.due(4),[packet])
            self.assertFalse(net.send(packet,5,loss=1,key='b'))
            self.assertEqual(net.due(100),[])
            self.assertEqual(net.counts['bytes_total'],2*wire_size(packet))
            self.assertNotEqual(net.gateway.getsockname()[1],net.controller.getsockname()[1])
        finally:
            net.close()


class WorldTests(unittest.TestCase):
    def test_maps_reachable_and_astar_avoids_walls(self):
        for layout in ('warehouse','maze','scattered'):
            for seed in (1000,1001,1002):
                walls,tasks = make_world(seed,layout)
                for start,goal in tasks:
                    path = astar(start,goal,walls)
                    self.assertEqual(path[0],start)
                    self.assertEqual(path[-1],goal)
                    self.assertFalse(set(path)&walls)
                    self.assertTrue(all(distance(a,b)==1 for a,b in zip(path,path[1:])))

    def test_counterfactual_identity(self):
        walls,tasks = make_world(110,'maze')
        start,goal=tasks[0]
        self.assertEqual(rollout(walls,start,goal,{}),rollout(walls,start,goal,{},()))


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = UtilityModel()

    def sim(self, **kwargs):
        s = Simulation(Config(**kwargs),self.model)
        self.addCleanup(s.close)
        return s

    def test_no_collisions_and_shared_budget(self):
        for method in ('fifo','single','pair_fixed','puzzlelink'):
            s = self.sim(method=method,layout='maze',budget=400,loss=.35,delay=3)
            while not s.done:
                s.step()
                self.assertGreaterEqual(s.tokens,0)
                self.assertLessEqual(s.metrics['budget_spent'],(s.tick+1)*s.config.budget)
                self.assertTrue(all(r.pos not in s.walls for r in s.robots))
            self.assertGreater(s.net.counts['data_packets'],0)
            self.assertGreater(s.net.counts['ack_packets'],0)
            self.assertEqual(s.net.counts['bytes_total'],sum(s.net.counts[k] for k in ('data_bytes','ack_bytes','state_bytes')))
            self.assertLessEqual(s.net.counts['data_bytes']+s.net.counts['ack_bytes'],s.metrics['budget_spent'])

    def test_repeatability_except_latency(self):
        a=self.sim(method='puzzlelink',layout='scattered').run()
        b=self.sim(method='puzzlelink',layout='scattered').run()
        for key in a:
            if not key.startswith('decision_ms'):
                self.assertEqual(a[key],b[key],key)

    def test_duplicate_delivery_is_idempotent_but_acked(self):
        s=self.sim()
        packet={'type':'data','robot':0,'items':[{'id':999,'cell':[4,4],'created':0}],'key':'test'}
        s.net.send(packet,0,key='1')
        s.net.send(packet,0,key='2')
        s._receive()
        self.assertEqual(s.metrics['unique_deliveries'],1)
        self.assertEqual(s.metrics['duplicates'],1)
        self.assertEqual(s.net.counts['ack_packets'],2)
        self.assertEqual(s.robots[0].known[(4,4)],1)

    def test_ack_timeout_and_adaptive_obsolescence(self):
        s=self.sim(method='puzzlelink')
        m=next(iter(s.messages.values()))
        m.update(attempts=1,last_sent=0)
        s.tick=3
        self.assertNotIn(m,s.eligible())
        s.tick=10
        s.reports[m['recipient']]['known'][tuple(m['cell'])]=1
        self.assertNotIn(m,s.eligible())
        self.assertTrue(m['expired'])

    def test_validation_and_map_split(self):
        meta=self.model.metadata
        self.assertFalse(set(meta['train_seeds'])&set(meta['validation_seeds']))
        self.assertTrue(max(meta['validation_seeds'])<1000)
        with self.assertRaises(ValueError): Config.parse({'loss':float('nan')})
        with self.assertRaises(ValueError): Config.parse({'budget':-1})
        with self.assertRaises(ValueError): Config.parse({'method':'oracle'})
        with self.assertRaises(ValueError): Config.parse({'seed':True})

    def test_learned_utility_is_not_constant(self):
        import numpy as np
        from puzzlelink.model import MODEL
        data=np.load(MODEL.parent/'training_data.npz')
        pred=self.model.predict(data['Xt'])
        self.assertGreater(float(np.std(pred)),.01)
        self.assertEqual(len(FEATURES),data['Xt'].shape[1])

    def test_ack_feedback_updates_success_and_timeout(self):
        s=self.sim()
        before=s.feedback(0)['ack_rate']
        s.ack_pending['missing']=(0,0)
        s.tick=10
        s._age_feedback()
        self.assertLess(s.feedback(0)['ack_rate'],before)
        s.ack_pending['success']=(0,8)
        s.net.send({'type':'ack','robot':0,'ids':[],'key':'success'},10,direction='up',key='success')
        s._receive()
        self.assertEqual(s.ack_history[0][-1],(1,2))
        self.assertEqual(s.feedback(0)['rtt'],2)
        self.assertEqual(s.feedback(0)['since_ack'],0)

    def test_counterfactual_pair_witness(self):
        import json
        from pathlib import Path
        witness=json.loads((Path(__file__).resolve().parents[1]/'results/pair_audit.json').read_text())
        self.assertTrue(witness['found'])
        walls={tuple(p) for p in witness['walls']}
        known={(x,y):v for x,y,v in witness['known']}
        start,goal=witness['pos'],witness['goal']
        baseline=rollout(walls,start,goal,known)
        singles=[baseline-rollout(walls,start,goal,known,[p]) for p in witness['cells']]
        pair=baseline-rollout(walls,start,goal,known,witness['cells'])
        self.assertEqual(singles,witness['single_utilities'])
        self.assertGreater(pair,sum(singles))
        self.assertGreater(pair,0)


if __name__=='__main__':
    unittest.main()
