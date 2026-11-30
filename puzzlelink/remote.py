"""Two-process/two-host mode: simulator gateway and independent UDP scheduler.

Reliable, bounded, compressed UDP RPC carries control/state. DATA and ACK are
separate, unrecovered datagrams; only the task scheduler retries DATA. Every frame
is authenticated with a shared session key. Control overhead is measured separately.
"""
import argparse
import copy
import base64
import hashlib
import hmac
import json
import secrets
import socket
import time
import uuid
import zlib
from collections import Counter, OrderedDict
from dataclasses import asdict
from types import SimpleNamespace
from pathlib import Path
from .engine import Config, Simulation
from .model import UtilityModel
from .protocol import LocalUDP, encode, wire_size

MAX_FRAME=1200
MAX_PARTS=256
MAX_MESSAGE=256*1024


def seal(frame,key):
    raw=encode(frame)
    signed={**frame,'mac':hmac.new(key.encode(),raw,hashlib.sha256).hexdigest()}
    data=encode(signed)
    if len(data)>MAX_FRAME:
        raise ValueError('Frame exceeds 1200-byte datagram limit')
    return data


def unseal(data,key):
    if len(data)>MAX_FRAME:
        raise ValueError('Oversized datagram')
    frame=json.loads(data)
    if not isinstance(frame,dict):raise ValueError('Frame must be an object')
    signature=frame.pop('mac','')
    expected=hmac.new(key.encode(),encode(frame),hashlib.sha256).hexdigest()
    if not isinstance(signature,str) or not hmac.compare_digest(signature,expected):
        raise ValueError('Authentication failed')
    if frame.get('v')!=1 or frame.get('kind') not in ('rpc','reply','data','ack'):
        raise ValueError('Unknown protocol version or frame kind')
    return frame


def fragments(payload,session,request,kind):
    raw=zlib.compress(encode(payload))
    if len(raw)>MAX_PARTS*600:
        raise ValueError('Control message too large')
    chunks=[raw[i:i+600] for i in range(0,len(raw),600)]
    return [{'v':1,'session':session,'kind':kind,'request':request,'index':i,
             'total':len(chunks),'body':base64.b64encode(chunk).decode('ascii')}
            for i,chunk in enumerate(chunks)]


class Reassembler:
    def __init__(self):self.pending={}

    def add(self,frame):
        now=time.monotonic()
        self.pending={k:v for k,v in self.pending.items() if now-v['created']<10}
        index,total=frame.get('index'),frame.get('total')
        if type(total) is not int or type(index) is not int or not 1<=total<=MAX_PARTS or not 0<=index<total:
            raise ValueError('Invalid fragment bounds')
        identity=(frame.get('session'),frame.get('kind'),frame.get('request'))
        if any(not isinstance(v,str) or len(v)>80 for v in identity):raise ValueError('Invalid message identity')
        if identity not in self.pending:
            if len(self.pending)>=32:raise ValueError('Too many incomplete messages')
            self.pending[identity]={'created':now,'total':total,'parts':{}}
        item=self.pending[identity]
        if item['total']!=total:raise ValueError('Fragment count changed')
        chunk=base64.b64decode(frame['body'],validate=True)
        if len(chunk)>600:raise ValueError('Oversized fragment')
        if index in item['parts'] and item['parts'][index]!=chunk:raise ValueError('Conflicting duplicate fragment')
        item['parts'][index]=chunk
        if len(item['parts'])<total:return None
        compressed=b''.join(item['parts'][i] for i in range(total))
        del self.pending[identity]
        decoder=zlib.decompressobj()
        data=decoder.decompress(compressed,MAX_MESSAGE+1)
        if len(data)>MAX_MESSAGE or decoder.unconsumed_tail or decoder.unused_data or not decoder.eof:
            raise ValueError('Control message exceeds decompression limit')
        result=json.loads(data)
        if not isinstance(result,dict):raise ValueError('Control payload must be an object')
        return result


class Endpoint:
    def __init__(self,sock,key):
        if len(key)<16:raise ValueError('Shared key must contain at least 16 characters')
        self.socket=sock;self.key=key;self.counts=Counter();self.assembly=Reassembler()

    def send(self,frame,address):
        data=seal(frame,self.key)
        self.socket.sendto(data,address)
        size=len(data)+28
        self.counts['tx_bytes']+=size
        self.counts['tx_'+frame['kind']+'_bytes']+=size
        self.counts['tx_datagrams']+=1

    def receive(self):
        data,address=self.socket.recvfrom(MAX_FRAME+1)
        self.counts['rx_bytes']+=len(data)+28
        self.counts['rx_datagrams']+=1
        frame=unseal(data,self.key)
        self.counts['rx_'+frame['kind']+'_bytes']+=len(data)+28
        return frame,address


class ServerWire:
    def __init__(self,endpoint,address,session):
        self.endpoint=endpoint;self.address=address;self.session=session
        self.events=[];self.counts=Counter()
        self.sent_at={};self.rtt_ms=[]

    def send(self,packet,tick,delay=0,loss=0,key='',direction='down'):
        if packet['type']!='data':raise ValueError('Controller may only emit DATA')
        self.endpoint.send({'v':1,'kind':'data','session':self.session,'tick':tick,'packet':packet},self.address)
        self.sent_at[packet['key']]=time.perf_counter()
        self.counts['data_bytes']+=wire_size(packet)
        self.counts['data_packets']+=1
        return True

    def cost(self,packet,tick):
        data={'v':1,'kind':'data','session':self.session,'tick':tick,'packet':packet}
        ack={'v':1,'kind':'ack','session':self.session,'packet':Simulation.ack_packet(packet)}
        return len(seal(data,self.endpoint.key))+len(seal(ack,self.endpoint.key))+56

    def due(self,tick):
        result,self.events=self.events,[]
        return result


class RemoteController(Simulation):
    """Reuse the tested scheduling policy without creating a world or robot maps."""
    def __init__(self,config,model,wire):
        self.config=config;self.model=model;self.net=wire;self.tick=0
        self.robots=[SimpleNamespace(id=i) for i in range(3)]
        self.messages={};self.reports={};self.next_id=0;self.tokens=float(config.budget)
        self.log=[];self.decisions=[];self.last_action='Hazır'
        self.ack_history={i:[] for i in range(3)};self.ack_pending={};self.last_ack={i:0 for i in range(3)}
        self.metrics={name:0 for name in ('retransmissions','pair_actions','expired','budget_spent','deferred')}

    def channel(self,recipient):
        # Virtual impairments are applied only by the robot gateway.
        return 0,0

    def advance(self,tick,states):
        if type(tick) is not int or tick!=self.tick+1:raise ValueError('Out-of-order simulation tick')
        validate_states(states)
        self.tick=tick
        self.tokens=min(self.tokens+self.config.budget,self.config.budget*2)
        self.net.events.extend(states)
        self._receive();self._age_feedback();self.schedule()
        return self.status()

    def status(self):
        return {'messages':list(self.messages.values()),'metrics':self.metrics,'tokens':self.tokens,
                'action':self.last_action,'decision_ms':self.decisions[-1] if self.decisions else None,
                'ack_history':self.ack_history,'last_ack':self.last_ack,'model':self.model.metadata,
                'measured_data_ack_rtt_ms':self.net.rtt_ms[-128:],
                'data_counts':dict(self.net.counts),'transport_counts':dict(self.net.endpoint.counts)}


class SchedulerServer:
    def __init__(self,host,port,key,model=None):
        self.socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.socket.bind((host,port));self.socket.settimeout(.1)
        self.endpoint=Endpoint(self.socket,key)
        self.model=model or UtilityModel();self.sessions={};self.running=True

    @property
    def address(self):return self.socket.getsockname()

    def handle(self,frame,address):
        session=frame.get('session')
        if not isinstance(session,str) or len(session)>80:raise ValueError('Invalid session')
        if frame['kind']=='ack':
            item=self.sessions.get(session)
            if item and item['address']==address:
                packet=frame.get('packet',{})
                if packet.get('type')=='ack':
                    if packet.get('robot') not in (0,1,2) or not isinstance(packet.get('ids'),list) or len(packet['ids'])>2 or any(type(v) is not int for v in packet['ids']):
                        raise ValueError('Malformed ACK')
                    wire=item['controller'].net
                    sent=wire.sent_at.pop(packet.get('key'),None)
                    if sent is not None:wire.rtt_ms.append((time.perf_counter()-sent)*1000)
                    wire.events.append(packet)
            return
        if frame['kind']!='rpc':return
        payload=self.endpoint.assembly.add(frame)
        if payload is None:return
        request=frame['request']
        item=self.sessions.get(session)
        if item and item['address']!=address:raise ValueError('Session peer mismatch')
        if item and request in item['cache']:
            reply=item['cache'][request]
        else:
            try:
                if payload.get('op')=='init':
                    if session not in self.sessions and len(self.sessions)>=8:
                        raise ValueError('Server session limit reached; restart unused server sessions')
                    config=Config.parse(payload['config'])
                    validate_states(payload['states'])
                    core=RemoteController(config,self.model,ServerWire(self.endpoint,address,session))
                    core.net.events.extend(payload['states']);core._receive()
                    item={'controller':core,'address':address,'cache':OrderedDict()}
                    self.sessions[session]=item
                    reply=core.status()
                elif payload.get('op')=='step' and item:
                    reply=item['controller'].advance(payload['tick'],payload['states'])
                elif payload.get('op')=='close' and item:
                    del self.sessions[session]
                    return
                elif payload.get('op')=='ping':
                    reply={'pong':True}
                else:raise ValueError('Unknown session or operation')
            except (ValueError,KeyError,TypeError) as exc:
                reply={'error':str(exc)}
            if item:
                reply=copy.deepcopy(reply)
                item['cache'][request]=reply
                while len(item['cache'])>8:item['cache'].popitem(last=False)
        for part in fragments(reply,session,request,'reply'):self.endpoint.send(part,address)

    def serve(self):
        while self.running:
            try:
                frame,address=self.endpoint.receive();self.handle(frame,address)
            except socket.timeout:continue
            except (ValueError,KeyError,TypeError,zlib.error,UnicodeError):
                self.endpoint.counts['rejected']+=1
            except OSError:
                # Windows may report ICMP port-unreachable after a client exits.
                if self.running:continue

    def close(self):
        self.running=False;self.socket.close()


def validate_states(states):
    if not isinstance(states,list) or len(states)!=3:raise ValueError('Three robot states required')
    seen=set()
    def cell(p):return isinstance(p,(list,tuple)) and len(p)==2 and all(type(v) is int and 0<=v<23 for v in p)
    for state in states:
        if not isinstance(state,dict) or state.get('type')!='state' or type(state.get('robot')) is not int or state['robot'] not in (0,1,2) or state['robot'] in seen:
            raise ValueError('Invalid robot state identity')
        seen.add(state['robot'])
        if not cell(state.get('pos')) or not cell(state.get('goal')):raise ValueError('Invalid robot position or goal')
        for name in ('known','route','fresh'):
            if not isinstance(state.get(name),list) or len(state[name])>529:raise ValueError('State list exceeds grid size')
        if any(not isinstance(p,list) or len(p)!=3 or not cell(p[:2]) or p[2] not in (0,1) for p in state['known']):raise ValueError('Invalid occupancy observation')
        if any(not cell(p) for p in state['route']+state['fresh']):raise ValueError('Invalid route or fresh observation')


class GatewayWire(LocalUDP):
    def __init__(self,config,host,port,key,timeout=.5,retries=5):
        super().__init__(config.seed)
        self.socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.socket.bind(('0.0.0.0',0));self.socket.settimeout(timeout)
        self.peer=(socket.gethostbyname(host),port)
        self.endpoint=Endpoint(self.socket,key);self.session=uuid.uuid4().hex
        self.timeout=timeout;self.retries=retries;self.states=[];self.outgoing=[]
        self.channel=lambda rid:(0,0);self.on_loss=lambda packet:None
        self.current_tick=0;self.last_rpc_ms=0;self.seen_frames=set()

    def send(self,packet,tick,delay=0,loss=0,key='',direction='down'):
        if packet['type']=='state':
            self.states.append(packet)
            return super().send(packet,tick,delay,loss,key,direction)
        if packet['type']!='ack':raise ValueError('Gateway may only emit STATE or ACK')
        self.counts['bytes_total']+=wire_size(packet);self.counts['ack_bytes']+=wire_size(packet)
        self.counts['ack_packets']+=1
        h=hashlib.sha256(f'{self.seed}:up:{key}'.encode()).digest()
        if int.from_bytes(h[:8],'big')/2**64<loss:
            self.counts['ack_lost']+=1;return False
        self.outgoing.append((tick+delay+(h[8]%2 if delay else 0),packet))
        return True

    def due(self,tick):
        self.current_tick=tick
        self.socket.setblocking(False)
        try:
            while True:
                try:
                    frame,address=self.endpoint.receive()
                    if address==self.peer and frame.get('kind')=='data':self.ingest(frame)
                except (BlockingIOError,socket.timeout,ConnectionResetError):break
                except (ValueError,UnicodeError):continue
        finally:self.socket.settimeout(self.timeout)
        waiting=[]
        for due,packet in self.outgoing:
            if due<=tick:self.endpoint.send({'v':1,'kind':'ack','session':self.session,'packet':packet},self.peer)
            else:waiting.append((due,packet))
        self.outgoing=waiting
        return super().due(tick)

    def ingest(self,frame):
        if frame.get('session')!=self.session:return
        packet=frame.get('packet',{})
        if packet.get('type')!='data':return
        identity=packet.get('key')
        if identity in self.seen_frames:return
        self.seen_frames.add(identity)
        tick=frame['tick'];loss,delay=self.channel(packet['robot'])
        h=hashlib.sha256(f'{self.seed}:down:{identity}'.encode()).digest()
        if int.from_bytes(h[:8],'big')/2**64<loss:
            self.counts['data_lost']+=1;self.on_loss(packet);return
        import heapq
        self.serial+=1
        heapq.heappush(self.events,(tick+delay+(h[8]%2 if delay else 0),self.serial,packet))

    def rpc(self,payload):
        request=uuid.uuid4().hex;start=time.perf_counter()
        parts=fragments(payload,self.session,request,'rpc')
        for attempt in range(self.retries):
            if attempt:self.endpoint.counts['control_retries']+=1
            for part in parts:self.endpoint.send(part,self.peer)
            deadline=time.monotonic()+min(self.timeout*(2**attempt),4)
            while time.monotonic()<deadline:
                self.socket.settimeout(max(.001,deadline-time.monotonic()))
                try:frame,address=self.endpoint.receive()
                except (socket.timeout,ConnectionResetError):break
                except (ValueError,UnicodeError):continue
                if address!=self.peer or frame.get('session')!=self.session:continue
                if frame['kind']=='data':self.ingest(frame)
                elif frame['kind']=='reply' and frame.get('request')==request:
                    reply=self.endpoint.assembly.add(frame)
                    if reply is not None:
                        self.last_rpc_ms=(time.perf_counter()-start)*1000
                        if 'error' in reply:raise RuntimeError(reply['error'])
                        return reply
        raise TimeoutError('Remote scheduler did not respond. Check IP, UDP port, shared key and hotspot client isolation.')

    def close(self):
        try:
            for part in fragments({'op':'close'},self.session,uuid.uuid4().hex,'rpc'):
                self.endpoint.send(part,self.peer)
        except OSError:pass
        self.socket.close();super().close()


class RemoteSimulation(Simulation):
    def __init__(self,config,host,port,key,model=None):
        wire=GatewayWire(config,host,port,key)
        try:
            super().__init__(config,model,wire)
            wire.channel=self.channel
            wire.on_loss=lambda packet:self.event('loss',f'R{packet["robot"]+1}: benzetilen DATA kaybı')
            self.remote_info={'host':host,'port':port}
            reply=wire.rpc({'op':'init','config':asdict(config),'states':wire.states})
            wire.states=[];self.sync(reply)
        except Exception:
            wire.close();raise

    def sync(self,reply):
        self.messages={(m['recipient'],tuple(m['cell'])):m for m in reply['messages']}
        self.next_id=max((m['id'] for m in self.messages.values()),default=0)
        self.metrics.update(reply['metrics']);self.tokens=reply['tokens'];self.last_action=reply['action']
        self.ack_history={int(k):v for k,v in reply['ack_history'].items()}
        self.last_ack={int(k):v for k,v in reply['last_ack'].items()}
        self.remote_model=reply['model'];self.remote_counts=reply['transport_counts']
        self.measured_rtt=reply['measured_data_ack_rtt_ms']
        for k,v in reply['data_counts'].items():self.net.counts[k]=v
        self.net.counts['bytes_total']=sum(self.net.counts[k] for k in ('data_bytes','ack_bytes','state_bytes'))
        if reply['decision_ms'] is not None:self.decisions.append(reply['decision_ms'])

    def schedule(self):
        try:
            reply=self.net.rpc({'op':'step','tick':self.tick,'states':self.net.states})
        except (TimeoutError,RuntimeError,OSError) as exc:
            self.remote_desynced=True
            raise RuntimeError('Remote decision outcome is unknown. Check the connection, then reset the simulation.') from exc
        self.net.states=[];self.sync(reply)
        self.event('send',self.last_action)

    def step(self):
        if getattr(self,'remote_desynced',False):
            raise RuntimeError('Remote session needs a reset before another step.')
        return super().step()

    def snapshot(self):
        result=super().snapshot()
        if hasattr(self,'remote_info'):
            result['remote']={**self.remote_info,'gateway_wire':dict(self.net.endpoint.counts),
                'controller_wire':getattr(self,'remote_counts',{}),'rpc_ms':self.net.last_rpc_ms}
            result['remote']['data_ack_rtt_ms']=getattr(self,'measured_rtt',[])
            result['model']=getattr(self,'remote_model',self.model.metadata)
        return result

    def summary(self):
        result=super().summary()
        result['transport']='remote UDP controller' if hasattr(self,'remote_info') else 'initializing remote UDP'
        result['physical_wifi_measured']=False
        if hasattr(self,'remote_info'):
            result['lan_gateway_tx_bytes']=self.net.endpoint.counts['tx_bytes']
            result['lan_gateway_rx_bytes']=self.net.endpoint.counts['rx_bytes']
            result['control_rpc_ms']=self.net.last_rpc_ms
        return result


def main():
    parser=argparse.ArgumentParser(description='PuzzleLink-R independent UDP scheduler')
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=9900)
    parser.add_argument('--key-file',type=Path,required=True)
    args=parser.parse_args();key=args.key_file.read_text().strip()
    server=SchedulerServer(args.host,args.port,key)
    print(f'UDP scheduler ready: {server.address[0]}:{server.address[1]}',flush=True)
    try:server.serve()
    except KeyboardInterrupt:pass
    finally:server.close()


if __name__=='__main__':main()
