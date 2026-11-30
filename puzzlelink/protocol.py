"""Real loopback UDP datagrams; deterministic impairment sits after socket receipt.

All offered datagrams cross an OS UDP socket, including emulated lost packets.
Byte counts include serialized application payload + IPv4(20) + UDP(8), not L2.
"""
import hashlib
import heapq
import json
import socket
from collections import Counter


def encode(packet):
    return json.dumps(packet, separators=(',',':'),sort_keys=True,allow_nan=False).encode('utf-8')


def wire_size(packet):
    return len(encode(packet))+28


class LocalUDP:
    def __init__(self, seed):
        self.seed = seed
        self.controller = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.gateway = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        for sock in (self.controller,self.gateway):
            sock.bind(('127.0.0.1',0))
            sock.settimeout(1)
        self.events = []
        self.serial = 0
        self.counts = Counter()
        self.last_rtt_ms = 0

    def send(self, packet, tick, delay=0, loss=0, key='', direction='down'):
        sender, receiver = (self.controller,self.gateway) if direction=='down' else (self.gateway,self.controller)
        data = encode(packet)
        sender.sendto(data, receiver.getsockname())
        got, _ = receiver.recvfrom(65535)
        if got != data:
            raise RuntimeError('UDP payload integrity mismatch')
        size = len(data)+28
        kind = packet['type']
        self.counts['bytes_total'] += size
        self.counts[kind+'_bytes'] += size
        self.counts[kind+'_packets'] += 1
        h = hashlib.sha256(f'{self.seed}:{direction}:{key}'.encode()).digest()
        u = int.from_bytes(h[:8],'big')/2**64
        if u < loss:
            self.counts[kind+'_lost'] += 1
            return False
        jitter = h[8] % 2 if delay else 0
        self.serial += 1
        heapq.heappush(self.events,(tick+delay+jitter,self.serial,packet))
        return True

    def due(self, tick):
        ready = []
        while self.events and self.events[0][0] <= tick:
            ready.append(heapq.heappop(self.events)[2])
        return ready

    def close(self):
        self.controller.close()
        self.gateway.close()
