"""Real UDP integration and adversarial/boundary tests for the remote scheduler."""
import base64
import json
import socket
import threading
import unittest
import uuid
import zlib
from puzzlelink.engine import Config
from puzzlelink.model import UtilityModel
from puzzlelink.remote import (MAX_FRAME, MAX_MESSAGE, Endpoint, GatewayWire,
    Reassembler, RemoteSimulation, SchedulerServer, fragments, seal, unseal, validate_states)

KEY='test-only-shared-key-0123456789'


class FramingTests(unittest.TestCase):
    def test_authentication_roundtrip(self):
        frame={'v':1,'kind':'data','session':'demo','packet':{'type':'data'}}
        self.assertEqual(unseal(seal(frame,KEY),KEY),frame)
    def test_wrong_key(self):
        frame={'v':1,'kind':'ack','session':'demo'}
        with self.assertRaises(ValueError):unseal(seal(frame,KEY),'wrong-shared-key')
    def test_tamper_rejected(self):
        data=json.loads(seal({'v':1,'kind':'data','session':'a'},KEY));data['session']='b'
        with self.assertRaises(ValueError):unseal(json.dumps(data).encode(),KEY)
    def test_oversize_rejected(self):
        with self.assertRaises(ValueError):seal({'v':1,'kind':'data','x':'a'*MAX_FRAME},KEY)
        with self.assertRaises(ValueError):unseal(b'x'*(MAX_FRAME+1),KEY)
    def test_fragment_reordering_and_duplicate(self):
        payload={'data':[uuid.uuid4().hex for _ in range(400)]}
        parts=fragments(payload,'session','request','rpc');self.assertGreater(len(parts),1)
        assembler=Reassembler();result=None
        self.assertIsNone(assembler.add(parts[-1]))
        for part in reversed(parts):
            self.assertLessEqual(len(seal(part,KEY)),MAX_FRAME)
            new=assembler.add(part)
            if new is not None:result=new
        self.assertEqual(result,payload)
    def test_invalid_fragment_bounds(self):
        for index,total in ((-1,1),(1,1),(0,0),(0,257),(True,2)):
            with self.assertRaises(ValueError):Reassembler().add({'session':'s','kind':'rpc','request':'r','index':index,'total':total,'body':''})
    def test_incomplete_messages_bounded(self):
        a=Reassembler()
        for i in range(32):a.add({'session':'s','kind':'rpc','request':str(i),'index':0,'total':2,'body':'YQ=='})
        with self.assertRaises(ValueError):a.add({'session':'s','kind':'rpc','request':'overflow','index':0,'total':2,'body':'YQ=='})
    def test_decompression_bomb_is_bounded(self):
        raw=zlib.compress(b'a'*(MAX_MESSAGE+10))
        frame={'session':'s','kind':'rpc','request':'r','index':0,'total':1,'body':base64.b64encode(raw).decode()}
        with self.assertRaises(ValueError):Reassembler().add(frame)
    def test_invalid_state_rejected(self):
        for value in (None,[],[{}, {}, {}]):
            with self.assertRaises(ValueError):validate_states(value)


class RemoteIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.model=UtilityModel()
    def setUp(self):
        self.server=SchedulerServer('127.0.0.1',0,KEY,self.model)
        self.thread=threading.Thread(target=self.server.serve,daemon=True);self.thread.start()
        self.addCleanup(self.shutdown)
    def shutdown(self):self.server.close();self.thread.join(2)
    def sim(self,**settings):
        host,port=self.server.address
        sim=RemoteSimulation(Config(**settings),host,port,KEY,self.model)
        self.addCleanup(sim.close);return sim
    def test_two_endpoint_run_data_ack_and_no_controller_world(self):
        sim=self.sim(method='fifo',tasks='random',impairments=False)
        for _ in range(16):sim.step()
        core=self.server.sessions[sim.net.session]['controller']
        self.assertFalse(hasattr(core,'walls'))
        self.assertGreater(sim.net.counts['data_packets'],0)
        self.assertGreater(sim.net.counts['ack_packets'],0)
        self.assertGreater(self.server.endpoint.counts['rx_ack_bytes'],0)
        self.assertGreater(sim.net.endpoint.counts['rx_data_bytes'],0)
        self.assertTrue(core.net.rtt_ms)
        self.assertEqual(core.tick,sim.tick)
        self.assertEqual(core.metrics['budget_spent'],sim.metrics['budget_spent'])
    def test_puzzlelink_remote_decisions(self):
        sim=self.sim(method='puzzlelink',layout='maze')
        for _ in range(12):sim.step()
        self.assertGreater(sim.net.counts['data_packets'],0)
        self.assertEqual(len(sim.decisions),12)
        self.assertIn('remote',sim.snapshot())

    def test_remote_with_ppo_navigation(self):
        from pathlib import Path
        if not Path('models/navigation_ppo.zip').exists():
            self.skipTest('Optional PPO model is not installed')
        sim=self.sim(method='puzzlelink', navigation='ppo', impairments=False)
        for _ in range(4):
            sim.step()
        self.assertEqual(sim.tick,4)
        self.assertEqual(sim.snapshot()['config']['navigation'],'ppo')
        self.assertGreater(sim.net.counts['data_packets'],0)

    def test_remote_loss_history_survives_controller_updates(self):
        sim = self.sim(method='fifo', loss=.65, budget=1000)
        for _ in range(16):
            sim.step()
        snapshot = sim.snapshot()
        self.assertTrue(snapshot['loss_updates'])
        self.assertTrue(any(event['kind'] == 'send' and event['updates']
                            for event in snapshot['events']))
        for message in snapshot['loss_updates']:
            history = message['history']
            self.assertTrue(any(event['kind'] == 'loss' for event in history))
            attempts = [event['attempt'] for event in history if event['kind'] == 'send']
            self.assertEqual(attempts, list(range(1, message['attempts'] + 1)))

    def test_trace_explains_inputs_model_outputs_and_delivery(self):
        events=[]
        self.server.trace=lambda session,event,detail:events.append((session,event,detail))
        sim=self.sim(method='puzzlelink',layout='maze',impairments=False)
        for _ in range(12):sim.step()
        kinds={event for _,event,_ in events}
        self.assertTrue({'CONNECT','MODEL','RECEIVE','SEND','ACK','RESULT'}<=kinds)
        self.assertTrue(any('predicted task gain' in detail for _,_,detail in events))
        self.assertTrue(any('TO R' in detail and 'discovered obstacle at' in detail and 'priority score=' in detail
                            for _,event,detail in events if event=='SEND'))
        self.assertTrue(any('position=' in detail and 'fresh cells=' in detail
                            for _,event,detail in events if event=='RECEIVE'))
        self.assertFalse(any(KEY in detail for _,_,detail in events))

    def test_fifo_trace_does_not_claim_model_inference(self):
        events=[]
        self.server.trace=lambda session,event,detail:events.append((event,detail))
        sim=self.sim(method='fifo',impairments=False)
        for _ in range(4):sim.step()
        self.assertFalse(any('predicted task gain' in detail for _,detail in events))
        self.assertTrue(any(event=='RESULT' and 'method=fifo' in detail for event,detail in events))
        self.assertNotIn(KEY,json.dumps(sim.snapshot()))
    def test_rpc_retry_never_reexecutes_decision(self):
        sim=self.sim(method='fifo',impairments=False)
        original=self.server.endpoint.send;drop={'done':False}
        def send(frame,address):
            if frame['kind']=='reply' and not drop['done']:
                drop['done']=True;return
            original(frame,address)
        self.server.endpoint.send=send
        sim.step()
        core=self.server.sessions[sim.net.session]['controller']
        self.assertEqual(core.tick,1);self.assertEqual(len(core.decisions),1)
        self.assertEqual(core.net.counts['data_packets'],sim.net.counts['data_packets'])
        self.assertGreaterEqual(sim.net.endpoint.counts['control_retries'],1)
    def test_timeout_has_actionable_error(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        wire=GatewayWire(Config(),'127.0.0.1',port,KEY,timeout=.01,retries=2)
        try:
            with self.assertRaisesRegex((TimeoutError,ConnectionResetError),'scheduler|forcibly|existing'):wire.rpc({'op':'init'})
        finally:wire.close()
    def test_controller_rejects_out_of_order_tick(self):
        sim=self.sim(method='fifo')
        core=self.server.sessions[sim.net.session]['controller']
        with self.assertRaises(ValueError):core.advance(10,[])
        self.assertEqual(core.tick,0)
    def test_failed_remote_step_requires_explicit_reset(self):
        sim=self.sim(method='fifo')
        def fail(_):raise TimeoutError('test disconnect')
        sim.net.rpc=fail
        with self.assertRaisesRegex(RuntimeError,'reset'):sim.step()
        tick=sim.tick
        with self.assertRaisesRegex(RuntimeError,'reset'):sim.step()
        self.assertEqual(sim.tick,tick)
    def test_reset_closes_session(self):
        sim=self.sim(method='fifo');session=sim.net.session;sim.close()
        import time
        deadline=time.monotonic()+1
        while session in self.server.sessions and time.monotonic()<deadline:time.sleep(.01)
        self.assertNotIn(session,self.server.sessions)
        # Prevent cleanup from closing a socket twice through the wire protocol.
        sim.net.close=lambda:None


if __name__=='__main__':unittest.main()
