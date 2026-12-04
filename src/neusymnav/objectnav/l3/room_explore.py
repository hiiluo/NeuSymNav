"""L3 H3: room-directed exploration (journal L3-sequential 01/12, pre-registered).

Frontier bonus for a room scope T (room functions), subtracted from the B3 frontier score (lowest score is chosen):

    bonus(f) = weight_m * U(f) * S_unk(f)

* r(f): the HOV-SG room (policy-owned IncrementalRooms) under the frontier, else the most common id within 1.0 m;
* belief b_r(t) = P_v3(t | every object of room r on this floor, shape of r), normalised over the classifier types;
  r unknown or without any KB-labelled object -> uniform belief;
* own(r) = sum_{t in T} b_r(t); behind(r) = sum_t b_r(t) * Adj[t][T] (KB v2 adjacency, row-normalised: the frontier
  may open the next room); u(f) = max(own, behind);
* U(f) = min-max of u over the current frontiers, 0 when the spread is below MIN_SPREAD;
* S_unk(f) = 1 - exp(-k * ratio(f)), ratio = unknown (not explored) share of the map cells within radius of f
  (VL-Nav, arXiv 2502.00931 v5, Eqs. 6-7; there a BFS, here a disc). As in VL-Nav, curiosity multiplies the semantic
  term: a frontier towards the right room is worth more while there is still unseen space behind it.

Built from detections, depth and pose only; semantic GT is never read.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import numpy as np

from .in_room import OBJ_ROOM_M, room_of, room_shape
from .room_type_v3 import RoomTypeV3

FRONTIER_ROOM_M = 1.0
MIN_SPREAD = 0.05
EXPLORE_KEYS = {'weight_m', 'unknown_k', 'unknown_radius_m', 'prompt_mix'}


def check_explore_cfg(ex) -> None:
    if not isinstance(ex, dict) or set(ex) != EXPLORE_KEYS:
        raise ValueError('find.scope.explore needs exactly %s' % sorted(EXPLORE_KEYS))
    if not (0 <= float(ex['weight_m']) <= 20 and 0 < float(ex['unknown_k']) <= 20
            and 0 < float(ex['unknown_radius_m']) <= 5 and 0 <= float(ex['prompt_mix']) <= 1):
        raise ValueError('find.scope.explore: weight_m in [0, 20], unknown_k in (0, 20], unknown_radius_m in (0, 5], '
                         'prompt_mix in [0, 1]')


class RoomExplore:
    def __init__(self, scope_types: Sequence[str], classifier: RoomTypeV3, adjacency: Dict[str, Dict[str, float]], *,
                 weight_m: float, unknown_k: float, unknown_radius_m: float):
        self.clf, self.types = classifier, list(classifier.types)
        unknown = set(scope_types) - set(self.types)
        if unknown:
            raise ValueError('scope types %s are not classifier types' % sorted(unknown))
        self.idx = [self.types.index(t) for t in scope_types]
        A = np.array([[float(adjacency[a][b]) for b in self.types] for a in self.types])
        self.adj_T = (A / A.sum(axis=1, keepdims=True))[:, self.idx].sum(axis=1)     # P(next room in T | room type)
        self.weight_m, self.k, self.radius_m = float(weight_m), float(unknown_k), float(unknown_radius_m)
        self.stats = dict(choices=0, flat=0, changed=0, rooms_scored=0)
        self._cache: Dict[tuple, np.ndarray] = {}

    # ---------------------------------------------------------------- room belief
    def belief(self, rooms, rid: int, objs: List[dict]) -> Optional[np.ndarray]:
        if not rid or not any(self.clf.label(o['name']) for o in objs):
            return None
        key = (rid, rooms.revision, tuple(sorted((o['name'], o['center']) for o in objs)))
        if key not in self._cache:
            out = self.clf.score(objs, room_shape(rooms, rid))
            p = np.array([out['P'][t] for t in self.types])
            self._cache[key] = p / p.sum()
            self.stats['rooms_scored'] += 1
        return self._cache[key]

    def utility(self, b: Optional[np.ndarray]) -> float:
        if b is None:
            b = np.full(len(self.types), 1.0 / len(self.types))
        return float(max(b[self.idx].sum(), b @ self.adj_T))

    # ---------------------------------------------------------------- curiosity (VL-Nav S_unknown)
    def unknown_score(self, explored: np.ndarray, cell, res_m: float) -> float:
        k = max(1, int(round(self.radius_m / res_m)))
        r, c = int(cell[0]), int(cell[1])
        r0, r1, c0, c1 = max(0, r - k), min(explored.shape[0], r + k + 1), max(0, c - k), min(explored.shape[1], c + k + 1)
        win = explored[r0:r1, c0:c1]
        yy, xx = np.ogrid[r0 - r:r1 - r, c0 - c:c1 - c]
        disc = yy * yy + xx * xx <= k * k
        ratio = float((~win[disc]).mean()) if disc.any() else 0.0
        return 1.0 - math.exp(-self.k * ratio)

    # ---------------------------------------------------------------- frontier bonus
    def bonus(self, frontiers, rooms, scene, explored: np.ndarray, res_m: float):
        """-> (bonus per frontier, trace dict)."""
        n = len(frontiers)
        if n == 0 or rooms is None or rooms.origin is None or self.weight_m <= 0:
            return np.zeros(n), dict(flat=True)
        by_room: Dict[int, List[dict]] = {}
        for _oid, name, xy in scene.all_objects():
            rid = room_of(rooms, xy, OBJ_ROOM_M)
            if rid:
                by_room.setdefault(rid, []).append(dict(name=name, center=(round(xy[0], 2), round(xy[1], 2))))
        rids = [room_of(rooms, f.xy, FRONTIER_ROOM_M) for f in frontiers]
        u = np.array([self.utility(self.belief(rooms, r, by_room.get(r, []))) for r in rids])
        self.stats['choices'] += 1
        if u.max() - u.min() < MIN_SPREAD:
            self.stats['flat'] += 1
            return np.zeros(n), dict(flat=True)
        U = (u - u.min()) / (u.max() - u.min())
        s = np.array([self.unknown_score(explored, f.cell, res_m) for f in frontiers])
        return self.weight_m * U * s, dict(flat=False, rooms=rids, u=u.round(3).tolist())
