"""Robot simulation, per-recipient queues and four budget-matched schedulers."""
import math
import time
from dataclasses import asdict, dataclass
from itertools import combinations
from .world import SIZE, Robot, astar, distance, make_world
from .protocol import LocalUDP, wire_size
from .model import UtilityModel, features

METHODS = {'fifo':'FIFO + fixed retry', 'single':'Single utility + adaptive retry',
           'pair_fixed':'Pair utility + fixed retry', 'puzzlelink':'PuzzleLink-R'}


@dataclass
class Config:
    seed: int = 1000
    layout: str = 'maze'
    method: str = 'puzzlelink'
    loss: float = .15
    delay: int = 2
    budget: int = 700
    max_ticks: int = 150
    tasks: str = 'corners'
    impairments: bool = True
    navigation: str = 'astar'

    @classmethod
    def parse(cls, data):
        if not isinstance(data,dict):
            raise ValueError('Configuration must be an object')
        allowed = set(cls.__dataclass_fields__)
        if set(data)-allowed:
            raise ValueError('Unknown configuration field')
        c = cls(**data)
        if not isinstance(c.method,str) or not isinstance(c.layout,str) or c.method not in METHODS or c.layout not in ('warehouse','maze','scattered'):
            raise ValueError('Invalid method or layout')
        if c.tasks not in ('corners','random') or type(c.impairments) is not bool:
            raise ValueError('Invalid task mode or impairment flag')
        if c.navigation not in ('astar', 'ppo'):
            raise ValueError('Invalid navigation method')
        for name,lo,hi in [('seed',0,1000000),('delay',0,12),('budget',200,10000),('max_ticks',40,1000)]:
            v = getattr(c,name)
            if type(v) is not int or not lo<=v<=hi:
                raise ValueError(f'{name}: integer {lo}..{hi} required')
        if type(c.loss) not in (int,float) or not math.isfinite(c.loss) or not 0<=c.loss<=.8:
            raise ValueError('loss: number 0..0.8 required')
        return c


class Simulation:
    def __init__(self, config=None, model=None, net=None):
        self.config = Config.parse(asdict(config or Config()))
        self.model = model or UtilityModel()
        self.walls,tasks = make_world(self.config.seed,self.config.layout,self.config.tasks)
        self.robots = [Robot(i,s,g,trail=[s]) for i,(s,g) in enumerate(tasks)]
        self.navigation_policy = None
        if self.config.navigation == 'ppo':
            from .navigation_rl import NavigationPolicy
            self.navigation_policy = NavigationPolicy()
        self.net = net or LocalUDP(self.config.seed)
        self.tick = 0
        self.done = False
        self.messages = {}
        self.reports = {}
        self.next_id = 0
        self.tokens = float(self.config.budget)
        self.ack_reserve = 0
        self.log = []
        self.history = []
        self.decisions = []
        self.ack_history = {i:[] for i in range(3)}
        self.ack_pending = {}
        self.last_ack = {i:0 for i in range(3)}
        self.metrics = {'retransmissions':0,'useful_deliveries':0,'unique_deliveries':0,
                        'timely_deliveries':0,'duplicates':0,'pair_actions':0,'expired':0,
                        'budget_spent':0,'deferred':0,'useful_timely_updates':0}
        self.last_action = 'Ready'
        self._report()
        self._receive()

    def close(self):
        self.net.close()

    def event(self, kind, text, **extra):
        self.log.append({'tick':self.tick,'kind':kind,'text':text,**extra})
        self.log = self.log[-160:]

    def packet_event(self, kind, packet, score=0):
        ids = [item['id'] for item in packet['items']] if packet['type'] == 'data' else packet['ids']
        updates = []
        for index, mid in enumerate(ids):
            message = self.by_id(mid)
            if message:
                message.setdefault('history', []).append({
                    'tick': self.tick, 'kind': kind, 'packet_kind': packet['type'],
                    'key': packet['key'], 'attempt': int(packet['key'].split('|')[index].split(':')[1]),
                })
                if kind == 'loss':
                    message['last_loss_tick'] = self.tick
                    message['last_loss_kind'] = packet['type']
                updates.append({'id': mid, 'source': message['source'], 'cell': message['cell']})
        self.event(kind, f'{packet["type"].upper()} R{packet["robot"]+1}',
                   robot=packet['robot'], packet_kind=packet['type'], updates=updates,
                   cells=[update['cell'] for update in updates], score=round(score,6))

    def _report(self):
        for r in self.robots:
            fresh = r.sense(self.walls)
            r.plan()
            # Robot reports are uplink control; reliable loopback channel in this local scope.
            packet = {'type':'state','robot':r.id,'pos':r.pos,'goal':r.goal,
                      'known':[[*p,v] for p,v in sorted(r.known.items())],
                      'route':r.route,'fresh':fresh,'tick':self.tick,'completed':r.completed}
            self.net.send(packet,self.tick,key=f'state:{r.id}:{self.tick}',direction='up')

    def channel(self, recipient):
        if not self.config.impairments:
            return 0,0
        # Simplified virtual robot-to-AP path; never presented as measured physical Wi-Fi.
        p = self.reports.get(recipient,{}).get('pos',self.robots[recipient].pos)
        ap = (SIZE//2,SIZE//2)
        path = [(round(ap[0]+(p[0]-ap[0])*i/20),round(ap[1]+(p[1]-ap[1])*i/20)) for i in range(21)]
        obstacles = len(set(path)&self.walls)
        loss = min(.95,self.config.loss+.10*distance(p,ap)/(2*SIZE)+.012*obstacles)
        return loss,self.config.delay

    def feedback(self, recipient):
        """Recent end-to-end ACK history, with a configured prior before samples arrive."""
        state=self.reports.get(recipient,{})
        pos=state.get('pos',(1,1))
        ap=(SIZE//2,SIZE//2)
        ray={(round(ap[0]+(pos[0]-ap[0])*i/20),round(ap[1]+(pos[1]-ap[1])*i/20)) for i in range(21)}
        known_walls={p for p,v in state.get('known',{}).items() if v}
        prior=min(.95,self.config.loss+.10*distance(pos,ap)/(2*SIZE)+.012*len(ray&known_walls)) if self.config.impairments else 0
        history=self.ack_history[recipient][-32:]
        rate=(sum(h[0] for h in history)+4*(1-prior)**2)/(len(history)+4)
        rtts=[h[1] for h in history if h[0]]
        rtt=sum(rtts)/len(rtts) if rtts else 2*self.config.delay+1
        return {'ack_rate':rate,'rtt':rtt,'since_ack':self.tick-self.last_ack[recipient],
                'loss':1-math.sqrt(rate),'delay':max(0,(rtt-1)/2)}

    def _age_feedback(self):
        for key,(rid,sent) in list(self.ack_pending.items()):
            if self.tick-sent>=2*self.config.delay+4:
                self.ack_history[rid].append((0,0))
                self.ack_history[rid]=self.ack_history[rid][-32:]
                del self.ack_pending[key]

    def _receive(self):
        # A zero-delay ACK may be added while processing a DATA event.
        for _ in range(5):
            packets = self.net.due(self.tick)
            if not packets:
                break
            for packet in packets:
                kind = packet['type']
                if kind == 'state':
                    rid = packet['robot']
                    self.reports[rid] = {'pos':tuple(packet['pos']),'goal':tuple(packet['goal']),
                        'known':{(x,y):v for x,y,v in packet['known']},
                        'route':[tuple(p) for p in packet['route']], 'completed':packet['completed']}
                    for cell in packet['fresh']:
                        # Observed obstacle is uploaded once, then placed in each peer's queue.
                        for target in self.robots:
                            if target.id==rid:
                                continue
                            key = (target.id,tuple(cell))
                            if key in self.messages:
                                continue
                            self.next_id += 1
                            self.messages[key] = {'id':self.next_id,'recipient':target.id,'source':rid,
                                'cell':list(cell),'created':self.tick,'attempts':0,'last_sent':-100,
                                'acked':False,'expired':False}
                elif kind == 'data':
                    r = self.robots[packet['robot']]
                    old_path = astar(r.pos,r.goal,{p for p,v in r.known.items() if v})
                    new_cells = []
                    for item in packet['items']:
                        if item['id'] in r.received:
                            self.metrics['duplicates'] += 1
                        else:
                            r.received.add(item['id'])
                            self.metrics['unique_deliveries'] += 1
                            cell = tuple(item['cell'])
                            if cell not in r.known:
                                new_cells.append(cell)
                                self.metrics['timely_deliveries'] += 1
                            r.known[cell] = 1
                    if new_cells and astar(r.pos,r.goal,{p for p,v in r.known.items() if v}) != old_path:
                        self.metrics['useful_deliveries'] += 1
                        if r.completed is None:
                            self.metrics['useful_timely_updates'] += sum(p in old_path for p in new_cells)
                    ack = self.ack_packet(packet)
                    loss,delay = self.channel(r.id)
                    self.packet_event('delivery', packet)
                    ack_sent = self.net.send(ack,self.tick,delay,loss,key=packet['key'],direction='up')
                    if not ack_sent:
                        self.packet_event('loss', ack)
                elif kind == 'ack':
                    pending=self.ack_pending.pop(packet['key'],None)
                    if pending is not None:
                        rid,sent=pending
                        self.ack_history[rid].append((1,self.tick-sent))
                        self.ack_history[rid]=self.ack_history[rid][-32:]
                        self.last_ack[rid]=self.tick
                    for mid in packet['ids']:
                        m = self.by_id(mid)
                        if m:
                            m['acked'] = True
                    self.packet_event('ack', packet)

    def by_id(self, mid):
        return next((m for m in self.messages.values() if m['id']==mid),None)

    @staticmethod
    def ack_packet(packet):
        return {'type':'ack','robot':packet['robot'],'ids':[m['id'] for m in packet['items']],
                'key':packet['key']}

    def packet(self, items):
        key = '|'.join(f'{m["id"]}:{m["attempts"]+1}' for m in items)
        return {'type':'data','robot':items[0]['recipient'],'key':key,
                'items':[{'id':m['id'],'cell':m['cell'],'created':m['created']} for m in items]}

    def packet_cost(self,packet):
        if hasattr(self.net,'cost'):
            return self.net.cost(packet,self.tick)
        return wire_size(packet)+wire_size(self.ack_packet(packet))

    def eligible(self):
        result = []
        for m in self.messages.values():
            if m['acked'] or m['expired']:
                continue
            m['decision_reason'] = 'waiting_state'
            state = self.reports.get(m['recipient'])
            if not state:
                continue
            if state['completed'] is not None or self.tick-m['created']>45 or m['attempts']>=4:
                m['decision_reason'] = ('completed' if state['completed'] is not None else 'expired' if self.tick-m['created']>45 else 'attempt_limit')
                m['expired'] = True
                self.metrics['expired'] += 1
                continue
            # State feedback can make an unacknowledged update obsolete.
            if tuple(m['cell']) in state['known'] and self.config.method in ('single','puzzlelink'):
                m['decision_reason'] = 'known'
                m['expired'] = True
                self.metrics['expired'] += 1
                continue
            link = self.feedback(m['recipient'])
            timeout = 4 if self.config.method in ('fifo','pair_fixed') else max(4,math.ceil(link['rtt'])+3)
            m['decision_reason'] = 'timeout'
            if m['attempts']==0 or self.tick-m['last_sent']>=timeout:
                m['decision_reason'] = 'eligible'
                result.append(m)
        return sorted(result,key=lambda m:(m['created'],m['id']))

    def schedule(self):
        start = time.perf_counter()
        eligible = self.eligible()
        if not eligible:
            self.last_action = 'Waiting for an eligible update'
            self.decisions.append((time.perf_counter()-start)*1000)
            return
        candidates = [(m,) for m in eligible]
        pair_enabled = self.config.method in ('pair_fixed','puzzlelink')
        if pair_enabled:
            for rid in range(3):
                local = [m for m in eligible if m['recipient']==rid]
                state = self.reports[rid]
                local.sort(key=lambda m:min((distance(tuple(m['cell']),q) for q in state['route']),default=100))
                candidates.extend(combinations(local[:8],2))
        if self.config.method=='fifo':
            ordered = [(0,c) for c in candidates]
        else:
            rows = []
            for c in candidates:
                state = self.reports[c[0]['recipient']]
                link = self.feedback(c[0]['recipient'])
                rows.append(features(state['pos'],state['goal'],state['known'],state['route'],c,self.tick,link['loss'],link['delay'],link))
            utilities = self.model.predict(rows)
            ordered = []
            for value,c in zip(utilities,candidates):
                packet = self.packet(c)
                cost = self.packet_cost(packet)
                link = self.feedback(c[0]['recipient'])
                loss,delay=link['loss'],link['delay']
                score = float(value)*(1-loss)*math.exp(-delay/25)/cost
                if self.config.method=='pair_fixed' and any(m['attempts'] for m in c):
                    score = max(score,.00001)  # Fixed retries remain eligible regardless of learned gain.
                if len(c) == 1:
                    c[0].update(single_utility=float(value), single_score=score, evaluated_tick=self.tick)
                ordered.append((score,c))
            ordered.sort(key=lambda v:v[0],reverse=True)
        used = set()
        sent = 0
        for score,items in ordered:
            if any(m['id'] in used for m in items):
                continue
            if self.config.method in ('single','puzzlelink') and score<.00001:
                for m in items:
                    if m['decision_reason'] == 'eligible':
                        m['decision_reason'] = 'low_utility'
                continue
            packet = self.packet(items)
            cost = self.packet_cost(packet)
            if cost>self.tokens:
                for m in items:
                    m['decision_reason'] = 'budget'
                continue
            self.tokens -= cost  # Reserve full ACK cost even when DATA/ACK is lost.
            self.metrics['budget_spent'] += cost
            rid = items[0]['recipient']
            loss,delay = self.channel(rid)
            delivered = self.net.send(packet,self.tick,delay,loss,key=packet['key'])
            self.ack_pending[packet['key']]=(rid,self.tick)
            for m in items:
                if m['attempts']:
                    self.metrics['retransmissions'] += 1
                m['attempts'] += 1
                m['last_sent'] = self.tick
                m['decision_reason'] = 'sent'
                used.add(m['id'])
            if len(items)==2:
                self.metrics['pair_actions'] += 1
            sent += 1
            update_type = 'paired' if len(items) == 2 else 'single'
            self.last_action = f'R{rid+1} · {update_type} update · score {score:.4f}'
            self.packet_event('send' if delivered else 'loss', packet, score)
        if not sent:
            self.metrics['deferred'] += 1
            self.last_action = 'Deferred · low utility or insufficient budget'
        self.decisions.append((time.perf_counter()-start)*1000)

    def step(self):
        if self.done:
            return self.snapshot()
        self.tick += 1
        self.tokens = min(self.tokens+self.config.budget,self.config.budget*2)
        self._receive()
        self._age_feedback()
        self._report()
        self._receive()
        self.schedule()
        self._receive()
        for r in self.robots:
            if self.navigation_policy:
                self.navigation_policy.move(r,self.tick,self.walls)
            else:
                r.move(self.tick,self.walls)
        self.done = all(r.completed is not None for r in self.robots) or self.tick>=self.config.max_ticks
        self.history.append({'tick':self.tick,'bytes':self.net.counts['bytes_total'],
                             'completed':sum(r.completed is not None for r in self.robots),
                             'queue':sum(not m['acked'] and not m['expired'] for m in self.messages.values())})
        return self.snapshot()

    def summary(self):
        completed = [r.completed for r in self.robots if r.completed is not None]
        return {**asdict(self.config),**self.metrics,**dict(self.net.counts),
                'ticks':self.tick,'completion_rate':len(completed)/3,
                'completion_time':sum(completed)/len(completed) if completed else None,
                'penalized_completion_time':sum(r.completed if r.completed is not None else self.config.max_ticks for r in self.robots)/3,
                'decision_ms_mean':sum(self.decisions)/len(self.decisions) if self.decisions else 0,
                'decision_ms_p95':sorted(self.decisions)[min(len(self.decisions)-1,int(.95*len(self.decisions)))] if self.decisions else 0,
                'timely_delivery_rate':self.metrics['timely_deliveries']/max(1,self.metrics['unique_deliveries']),
                'useful_timely_delivery_rate':self.metrics['useful_timely_updates']/max(1,self.metrics['unique_deliveries']),
                'transport':'real IPv4 UDP loopback; virtual channel impairment',
                'physical_wifi_measured':False}

    def snapshot(self):
        return {'config':asdict(self.config),'tick':self.tick,'done':self.done,'size':SIZE,
                'walls':sorted(self.walls),'robots':[{'id':r.id,'pos':r.pos,'goal':r.goal,
                    'route':r.route,'trail':r.trail,'known':[[*p,v] for p,v in r.known.items()],
                    'completed':r.completed,'replans':r.replans,'received':len(r.received),
                    'loss':round(self.channel(r.id)[0],3),'link_feedback':self.feedback(r.id)} for r in self.robots],
                'queue':[m for m in self.messages.values() if not m['acked'] and not m['expired']][-100:],
                'loss_updates':sorted([m for m in self.messages.values() if 'last_loss_tick' in m],key=lambda m:m['last_loss_tick']),
                'metrics':self.summary(),'events':self.log[-40:],'history':self.history[-150:],
                'action':self.last_action,'tokens':round(self.tokens),'udp_ports':[
                    self.net.controller.getsockname()[1],self.net.gateway.getsockname()[1]],
                'model':self.model.metadata}

    def run(self):
        while not self.done:
            self.step()
        return self.summary()
