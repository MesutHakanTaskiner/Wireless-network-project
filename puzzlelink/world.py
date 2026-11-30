"""Deterministic grid worlds and optimistic A* with independent robot knowledge."""
import heapq
import random
from dataclasses import dataclass, field
from collections import deque
from functools import lru_cache

SIZE = 23


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def neighbors(p, size=SIZE):
    x, y = p
    return [(a, b) for a, b in ((x+1,y),(x,y+1),(x-1,y),(x,y-1))
            if 0 <= a < size and 0 <= b < size]


def astar(start, goal, blocked, size=SIZE):
    start, goal = tuple(start), tuple(goal)
    if any(len(p)!=2 or any(type(v) is not int or not 0<=v<size for v in p) for p in (start,goal)):
        raise ValueError('Grid coordinates must be in bounds')
    if start in blocked or goal in blocked:
        return []
    return list(_astar_cached(start,goal,frozenset(blocked),size))


@lru_cache(maxsize=8192)
def _astar_cached(start,goal,blocked,size):
    queue = [(distance(start, goal), 0, start)]
    costs, parent = {start: 0}, {}
    while queue:
        _, cost, p = heapq.heappop(queue)
        if cost != costs[p]:
            continue
        if p == goal:
            path = [p]
            while p in parent:
                p = parent[p]
                path.append(p)
            return tuple(path[::-1])
        for q in neighbors(p, size):
            if q in blocked:
                continue
            nc = cost + 1
            if nc < costs.get(q, 10**9):
                costs[q], parent[q] = nc, p
                heapq.heappush(queue, (nc + distance(q, goal), nc, q))
    return ()


def make_world(seed, layout='warehouse', tasks_mode='corners'):
    if layout not in ('warehouse','maze','scattered') or tasks_mode not in ('corners','random'):
        raise ValueError('Invalid world layout or task mode')
    rng = random.Random(seed)
    walls = {(x,y) for x in range(SIZE) for y in range(SIZE)
             if x in (0,SIZE-1) or y in (0,SIZE-1)}
    if layout == 'maze':
        for x in range(4, SIZE-2, 4):
            gaps = set(rng.sample(range(2,SIZE-2), 3))
            walls.update((x,y) for y in range(1,SIZE-1) if y not in gaps)
    elif layout == 'warehouse':
        for x in range(4,SIZE-3,4):
            for y in range(3,SIZE-3,5):
                if rng.random() < .9:
                    walls.update((a,b) for a in (x,x+1) for b in range(y,y+3))
    else:
        walls.update((x,y) for x in range(2,SIZE-2) for y in range(2,SIZE-2)
                     if rng.random() < .18)
    tasks = [((1,1),(SIZE-2,SIZE-2)), ((SIZE-2,1),(1,SIZE-2)),
             ((1,SIZE-2),(SIZE-2,1))]
    if tasks_mode=='random':
        free=sorted((x,y) for x in range(1,SIZE-1) for y in range(1,SIZE-1) if (x,y) not in walls)
        tasks=[]
        for _ in range(3):
            start=rng.choice(free)
            reachable={start};queue=deque([start])
            while queue:
                for q in neighbors(queue.popleft()):
                    if q not in walls and q not in reachable:
                        reachable.add(q);queue.append(q)
            goals=[q for q in free if distance(start,q)>=SIZE//2 and q in reachable]
            tasks.append((start,rng.choice(goals)))
    # Keep all tasks feasible without replacing the sampled map with an open arena.
    for start, goal in tasks:
        if not astar(start, goal, walls):
            p = start
            while p != goal:
                walls.discard(p)
                p = (p[0]+(1 if goal[0]>p[0] else -1),p[1]) if p[0]!=goal[0] else (p[0],p[1]+(1 if goal[1]>p[1] else -1))
            walls.discard(goal)
    return walls, tasks


@dataclass
class Robot:
    id: int
    pos: tuple
    goal: tuple
    known: dict = field(default_factory=dict)
    route: list = field(default_factory=list)
    trail: list = field(default_factory=list)
    completed: int | None = None
    replans: int = 0
    received: set = field(default_factory=set)

    def sense(self, walls, radius=2):
        fresh = []
        for x in range(max(0,self.pos[0]-radius),min(SIZE,self.pos[0]+radius+1)):
            for y in range(max(0,self.pos[1]-radius),min(SIZE,self.pos[1]+radius+1)):
                p = (x,y)
                if distance(p,self.pos) <= radius and p not in self.known:
                    self.known[p] = int(p in walls)
                    if p in walls:
                        fresh.append(p)
        return fresh

    def plan(self):
        new = astar(self.pos, self.goal, {p for p,v in self.known.items() if v})
        if self.route and new != self.route:
            self.replans += 1
        self.route = new

    def move(self, tick, walls):
        if self.completed is not None:
            return
        self.plan()
        if len(self.route)>1:
            p = self.route[1]
            if p in walls:
                raise AssertionError('Local sensing must prevent obstacle collision')
            self.pos = p
            self.trail.append(p)
            self.route = self.route[1:]
        if self.pos == self.goal:
            self.completed = tick


def rollout(walls, pos, goal, known, additions=(), horizon=100):
    """Matched deterministic counterfactual: same task/sensors, only delivery differs."""
    r = Robot(0,tuple(pos),tuple(goal),dict(known))
    r.known.update({tuple(p):1 for p in additions})
    for tick in range(horizon):
        if r.pos == r.goal:
            return tick
        r.sense(walls)
        r.move(tick,walls)
    return horizon + distance(r.pos,r.goal)
