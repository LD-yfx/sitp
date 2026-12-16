"""Extract loop-free, topologically distinct corridors on a footprint-safe grid."""
from collections import deque
from dataclasses import dataclass
import heapq
import math

import cv2
import numpy as np

from .planning import astar

CARDINAL = ((1, 0), (0, 1), (-1, 0), (0, -1))


@dataclass
class Network:
    routes: list
    forks: list
    truncated: bool = False

    def world(self, spec):
        return [[spec.cell_center(*p) for p in line] for line in self.routes]


def _connect(start, mask, skeleton):
    """First reachable skeleton pixel, even when a closer one is behind a wall."""
    todo, parent = deque([start]), {start: None}
    while todo:
        x, y = p = todo.popleft()
        if skeleton[y, x]:
            while p is not None:
                skeleton[p[1], p[0]] = True
                p = parent[p]
            return
        for dx, dy in CARDINAL:
            a, b = x+dx, y+dy
            if (0 <= b < mask.shape[0] and 0 <= a < mask.shape[1]
                    and mask[b, a] and (a, b) not in parent):
                parent[a, b] = x, y
                todo.append((a, b))


def _edges(mask, start, goal):
    # A black border is necessary for thinning at map boundaries.
    pixels = np.pad(mask.astype(np.uint8)*255, 1)
    skel = cv2.ximgproc.thinning(pixels)[1:-1, 1:-1] != 0
    _connect(start, mask, skel)
    _connect(goal, mask, skel)
    points = set(zip(*np.where(skel)[::-1]))
    adj = {}
    for x, y in points:
        adj[x, y] = [(x+dx, y+dy) for dx, dy in CARDINAL if (x+dx, y+dy) in points]
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            if ((x+dx, y+dy) in points and mask[y, x+dx] and mask[y+dy, x]
                    and not skel[y, x+dx] and not skel[y+dy, x]):
                adj[x, y].append((x+dx, y+dy))
    vertices = {p for p in points if len(adj[p]) != 2} | {start, goal}
    graph = {}
    for p in vertices:
        graph[p] = []
        for n in adj.get(p, ()):
            chain = [p, n]
            while chain[-1] not in vertices:
                u, v = adj[chain[-1]]
                chain.append(v if u == chain[-2] else u)
            if chain[-1] != p:
                graph[p].append((sum(map(math.dist, chain, chain[1:])), chain[1:]))
    return graph


def extract(safe, start, goal, k=4, budget=4096):
    """Return up to K simple routes ordered by skeleton length, with bounded search."""
    safe = np.asarray(safe, bool)
    start, goal = tuple(start), tuple(goal)
    if safe.ndim != 2 or k < 1 or budget < 1:
        raise ValueError('invalid mask or search limits')
    for x, y in (start, goal):
        if not (0 <= y < safe.shape[0] and 0 <= x < safe.shape[1] and safe[y, x]):
            return Network([], [])
    graph = _edges(safe, start, goal)
    # Winding relative to one point per obstacle discards pixel-scale false loops.
    _, labels = cv2.connectedComponents((~safe).astype(np.uint8), connectivity=8)
    ids, indices = np.unique(labels, return_index=True)
    oy, ox = np.unravel_index(indices[ids != 0], safe.shape)
    queue = [(0., [start], {start})]
    routes, signatures = [], set()
    while queue and len(routes) < k and budget:
        budget -= 1
        length, path, visited = heapq.heappop(queue)
        if path[-1] == goal:
            x, y = np.array(path).T
            # Signed crossings of horizontal half-lines anchored inside obstacles.
            sign = []
            for a, b in zip(ox, oy):
                above = (y > b).astype(int)
                sign.append(int(np.diff(above) @ (x[:-1] > a)))
            if tuple(sign) not in signatures:
                routes.append(path)
                signatures.add(tuple(sign))
            continue
        for distance, chain in graph[path[-1]]:
            if chain[-1] not in visited:
                heapq.heappush(queue, (length+distance, path+chain, visited | {chain[-1]}))
    if not routes:
        single = astar(~safe, np.zeros(safe.shape), start, goal)
        routes = [single.path] if single.success else []
    successors = {}
    for path in routes:
        for p, q in zip(path, path[1:]):
            successors.setdefault(p, set()).add(q)
    return Network(routes, sorted(p for p, options in successors.items() if len(options) > 1),
                   bool(queue and not budget))
