"""B4 v4: the full light 3D scene graph — rooms, objects, room types from objects and views, room adjacency —
and its three uses: rank frontiers, look behind frontiers, and check a candidate's context before STOP.

Layers (episode-local, start empty; semantic GT never used):
* rooms: geometric rooms of ``rooms.IncrementalRooms`` (HOV-SG partition; IDs owned there, independent of type);
* objects: every detection of the 59-class detector with projected points (not only goal classes), associated by
  label and distance (``ObjectLayer``). These are context nodes; goal candidates keep their own canonical owner
  (``b0.memory.CandidateMemory``), so no second owner of goal object IDs is created;
* room type belief: log-linear fusion of the SigLIP view evidence (as v1-v3) and the objects inside the room
  (KB ``object_room``: log of P(object | type) relative to its mean over types);
* room-room edges: rooms whose cells touch after a small dilation (doorways, open passages); structural only.

Reasoning (each returns a trace for the episode record):
* frontier utility = max(own, behind) x (1 + context)
    own     = sum_type belief_R(type) L(target, type)                      (the frontier extends room R)
    behind  = sum_type' P(type' | R) L(target, type'), P(type' | R) = belief_R @ adjacency (row-normalised)
              (the frontier opens a new room next to R)
    context = max KB co-occurrence weight of the objects already seen in R (B1 context_prior table)
  a frontier in no room gets the KB prior mean_type L(target, type);
* candidate context (before STOP): the candidate's room type support L(target, type_R) and the strongest
  co-occurring object within ``context_radius_m``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import ndimage

from .rooms import IncrementalRooms

COARSE = 4                 # evidence grid = rooms grid / 4 (0.2 m at 0.05 m)
PSEUDO = 0.5
EPS_OBJ = 0.05


class KnowledgeBaseV2:
    def __init__(self, path):
        data = json.loads(Path(path).read_text())
        self.name = data['name']
        self.types: List[str] = list(data['room_prompts'])
        self.prompts = [data['room_prompts'][t] for t in self.types]
        self.likelihood = {k: np.array([float(v[t]) for t in self.types])
                           for k, v in data['likelihood'].items() if not k.startswith('_')}
        obj = {k: np.array([float(v[t]) for t in self.types]) for k, v in data['object_room'].items() if not k.startswith('_')}
        # per-object log-likelihood ratio against the mean over types (an object typical everywhere says nothing)
        self.object_llr = {k: np.log((v + EPS_OBJ) / (v.mean() + EPS_OBJ)) for k, v in obj.items()}
        adj = np.array([[float(data['adjacency'][a][b]) for b in self.types] for a in self.types])
        self.adjacency = adj / adj.sum(axis=1, keepdims=True)
        for k, v in self.likelihood.items():
            if len(v) != len(self.types):
                raise ValueError('KB likelihood for %s must cover all room types' % k)


class ObjectLayer:
    """Context object nodes: same label within ``merge_m`` of a node's centroid -> that node."""

    def __init__(self, merge_m: float = 0.6, min_score: float = 0.35):
        self.merge_m, self.min_score = merge_m, min_score
        self.nodes: List[dict] = []

    def add(self, label: str, score: float, xy, z: float) -> None:
        if score < self.min_score:
            return
        for n in self.nodes:
            if n['label'] == label and abs(n['z'] - z) < 0.5 and np.hypot(n['xy'][0] - xy[0], n['xy'][1] - xy[1]) <= self.merge_m:
                k = n['n']
                n['xy'] = ((n['xy'][0] * k + xy[0]) / (k + 1), (n['xy'][1] * k + xy[1]) / (k + 1))
                n['n'], n['score'] = k + 1, max(n['score'], score)
                return
        self.nodes.append(dict(id=len(self.nodes) + 1, label=label, xy=(float(xy[0]), float(xy[1])), z=float(z), n=1,
                               score=float(score)))


class FullSceneGraph:
    def __init__(self, rooms: IncrementalRooms, kb: KnowledgeBaseV2, target: str, context_weights: Dict[str, float], *,
                 frontier_room_m: float = 1.5, context_radius_m: float = 2.5, adjacency_dilate: int = 2):
        self.rooms, self.kb, self.target = rooms, kb, target
        self.ctx_w = {k: float(v) for k, v in context_weights.items() if k != target}
        self.L = kb.likelihood[target]
        self.prior = float(self.L.mean())
        self.frontier_room_m, self.context_radius_m, self.dilate = frontier_room_m, context_radius_m, adjacency_dilate
        n = rooms.shape[0] // COARSE
        self.evidence = np.zeros((n, n, len(kb.types)), np.float32)
        self.objects = ObjectLayer()
        self._cache: Optional[Tuple[Tuple[int, int, int], dict]] = None
        self.views = 0

    # ------------------------------------------------------------------ input
    def add_view(self, world: np.ndarray, type_probs: np.ndarray) -> None:
        if self.rooms.origin is None or not len(world):
            return
        res = self.rooms.cfg.resolution_m * COARSE
        r = np.floor((world[:, 1] - self.rooms.origin[1]) / res).astype(np.int64)
        c = np.floor((world[:, 0] - self.rooms.origin[0]) / res).astype(np.int64)
        n = self.evidence.shape[0]
        ok = (r >= 0) & (r < n) & (c >= 0) & (c < n)
        cells = np.unique(r[ok] * n + c[ok])
        self.evidence[cells // n, cells % n] += type_probs.astype(np.float32)
        self.views += 1
        self._cache = None

    def add_object(self, label: str, score: float, points_world: Optional[np.ndarray], z: float) -> None:
        if points_world is None or len(points_world) == 0:
            return
        xy = np.median(np.asarray(points_world)[:, :2], axis=0)
        before = len(self.objects.nodes)
        self.objects.add(label, float(score), xy, z)
        if len(self.objects.nodes) != before:
            self._cache = None

    # ------------------------------------------------------------------ structure
    def _room_of(self, xy, radius_m: float) -> int:
        rid = self.rooms.room_at(xy)
        if rid or self.rooms.origin is None:
            return rid
        r, c = self.rooms.cell(xy)
        k = int(round(radius_m / self.rooms.cfg.resolution_m))
        win = self.rooms.labels[max(0, r - k):r + k + 1, max(0, c - k):c + k + 1]
        vals = win[win > 0]
        if not len(vals):
            return 0
        ids, cnt = np.unique(vals, return_counts=True)
        return int(ids[np.argmax(cnt)])

    def graph(self) -> dict:
        """rooms {id: belief, objects, context, edges} for the current segmentation and objects (cached)."""
        key = (self.rooms.revision, len(self.objects.nodes), self.views)
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]
        lab = self.rooms.labels[::COARSE, ::COARSE]
        ids = [int(i) for i in np.unique(lab) if i > 0]
        objs_in: Dict[int, List[dict]] = {i: [] for i in ids}
        for o in self.objects.nodes:
            rid = self._room_of(o['xy'], 0.5)
            if rid in objs_in:
                objs_in[rid].append(o)
        rooms = {}
        for rid in ids:
            m = lab == rid
            ev = self.evidence[m].sum(axis=0) + PSEUDO
            logb = np.log(ev / ev.sum())
            for o in objs_in[rid]:
                llr = self.kb.object_llr.get(o['label'])
                if llr is not None:
                    logb = logb + llr
            b = np.exp(logb - logb.max())
            b /= b.sum()
            ctx = max([self.ctx_w.get(o['label'], 0.0) for o in objs_in[rid]] or [0.0])
            rooms[rid] = dict(belief=b, objects=[o['label'] for o in objs_in[rid]], context=ctx, mask=m, edges=[])
        if len(ids) > 1:
            st = np.ones((3, 3), bool)
            grown = {rid: ndimage.binary_dilation(rooms[rid]['mask'], st, iterations=self.dilate) for rid in ids}
            for i, a in enumerate(ids):
                for b2 in ids[i + 1:]:
                    if (grown[a] & rooms[b2]['mask']).any():
                        rooms[a]['edges'].append(b2)
                        rooms[b2]['edges'].append(a)
        g = dict(rooms=rooms)
        self._cache = (key, g)
        return g

    # ------------------------------------------------------------------ reasoning
    def frontier_utility(self, xy) -> Tuple[float, dict]:
        rid = self._room_of(xy, self.frontier_room_m)
        rooms = self.graph()['rooms']
        if not rid or rid not in rooms:
            return self.prior, dict(room=0, u=round(self.prior, 4), rule='prior')
        r = rooms[rid]
        own = float(r['belief'] @ self.L)
        behind = float((r['belief'] @ self.kb.adjacency) @ self.L)
        u = max(own, behind) * (1.0 + r['context'])
        top = int(np.argmax(r['belief']))
        return u, dict(room=rid, type=self.kb.types[top], p_type=round(float(r['belief'][top]), 3),
                       own=round(own, 4), behind=round(behind, 4), context=round(r['context'], 3), u=round(u, 4),
                       rule='own' if own >= behind else 'behind')

    def candidate_context(self, xy) -> dict:
        rid = self._room_of(xy, 1.0)
        rooms = self.graph()['rooms']
        near = [o for o in self.objects.nodes
                if o['label'] != self.target and np.hypot(o['xy'][0] - xy[0], o['xy'][1] - xy[1]) <= self.context_radius_m]
        best = max(near, key=lambda o: self.ctx_w.get(o['label'], 0.0), default=None)
        out = dict(room=rid, near_objects=sorted({o['label'] for o in near}),
                   near_context=round(self.ctx_w.get(best['label'], 0.0), 3) if best else 0.0,
                   near_context_label=best['label'] if best and self.ctx_w.get(best['label'], 0.0) > 0 else None)
        if rid and rid in rooms:
            b = rooms[rid]['belief']
            top = int(np.argmax(b))
            out.update(room_type=self.kb.types[top], p_type=round(float(b[top]), 3),
                       room_support=round(float(b @ self.L), 4), room_objects=rooms[rid]['objects'][:20])
        return out

    def summary(self) -> dict:
        rooms = self.graph()['rooms']
        return dict(views=self.views, objects=len(self.objects.nodes),
                    rooms={str(k): dict(type=self.kb.types[int(np.argmax(v['belief']))],
                                        p_type=round(float(np.max(v['belief'])), 3), objects=v['objects'][:20],
                                        context=round(v['context'], 3), edges=v['edges'], cells=int(v['mask'].sum()))
                           for k, v in sorted(rooms.items())})
