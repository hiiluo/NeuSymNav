"""L3 P2b recorder: the Find v2g skill, unchanged, plus a PASSIVE room/object recorder (docs/objectnav/L3-plan.md §10.8).

Runtime side only (no semantic GT): every new view feeds
* ``IncrementalRooms`` (B4 HOV-SG partition, copied from the main checkout ``paper/b4/rooms.py``) with the depth
  image (stride ``DEPTH_STRIDE``), re-segmented every ``SEGMENT_EVERY`` views;
* ``FullSceneGraph`` of B4 v4 (copied verbatim from the main checkout ``paper/b4/scene_graph.py``): its
  ``ObjectLayer`` gets every detection of the detector vocabulary (any class), and its SigLIP view evidence gives
  the B4 room-type belief per room (the P2b baseline). Same inputs and settings as B4 v4 (``paper-b4-v4.json``:
  depth stride 4, segment every 5 views, temperature 0.01, KB v2); only the graph is built, never used to decide.
Snapshots (rooms label grid + objects) are taken every ``SNAPSHOT_EVERY`` views and at the end, and written to
``<evidence_dir>/<episode_tag>.p2b.json.gz``. The room classifier runs OFFLINE on these snapshots
(tools/objectnav/l3/p2b_eval.py); nothing recorded here feeds back into the policy's decisions.
"""
from __future__ import annotations

import gzip
import json
import time

import numpy as np

from ..paper.b4.rooms import IncrementalRooms
from ..paper.b4.scene_graph import FullSceneGraph, KnowledgeBaseV2
from ..paper.b0 import REPO
from ..skill.find import FindConfig, FindPolicy

DEPTH_STRIDE = 4          # as B4 nssearch depth_stride
SEGMENT_EVERY = 5         # views between HOV-SG runs (B4 dev runs used 5-10)
SNAPSHOT_EVERY = 25       # views between snapshots
SNAP_DOWNSAMPLE = 2       # labels are constant on 2 x 2 blocks (IncrementalRooms downsample 2): store at 0.10 m
TEMPERATURE = 0.01        # B4 v4 SigLIP room-type softmax temperature
KB_PATH = 'configs/objectnav/kb/nssearch-kb-v2.json'


def rle(a: np.ndarray) -> list:
    """Flat run-length code [value, count, value, count, ...] of an int array (row-major)."""
    f = a.ravel()
    if not len(f):
        return []
    cut = np.flatnonzero(np.diff(f)) + 1
    starts = np.r_[0, cut]
    lens = np.diff(np.r_[starts, len(f)])
    return np.stack([f[starts], lens], 1).astype(int).ravel().tolist()


def unrle(code: list, shape) -> np.ndarray:
    v = np.asarray(code, np.int64).reshape(-1, 2)
    return np.repeat(v[:, 0], v[:, 1]).reshape(shape)


def snapshot(rooms: IncrementalRooms, objects, *, step: int, views: int, robot_z: float, graph=None) -> dict:
    """Rooms label grid cropped to its non-zero box (at SNAP_DOWNSAMPLE x resolution) + object nodes (+ B4 belief)."""
    snap = dict(step=int(step), views=int(views), robot_z=round(float(robot_z), 3), revision=rooms.revision,
                objects=[[o['label'], round(o['xy'][0], 3), round(o['xy'][1], 3), round(o['z'], 3), o['n'],
                          round(o['score'], 3)] for o in objects.nodes])
    if graph is not None:
        snap['b4'] = {str(k): [round(float(x), 4) for x in v['belief']] for k, v in graph.graph()['rooms'].items()}
    if rooms.origin is None or not (rooms.labels > 0).any():
        snap.update(grid=None)
        return snap
    k = SNAP_DOWNSAMPLE
    lab = rooms.labels[::k, ::k]
    rr, cc = np.nonzero(lab)
    r0, r1, c0, c1 = int(rr.min()), int(rr.max()) + 1, int(cc.min()), int(cc.max()) + 1
    crop = lab[r0:r1, c0:c1]
    res = rooms.cfg.resolution_m * k
    snap.update(grid=dict(res=res, origin=[round(float(rooms.origin[0]) + c0 * res, 4), round(float(rooms.origin[1]) + r0 * res, 4)],
                          shape=list(crop.shape), rle=rle(crop)))
    return snap


def snapshot_rooms(snap: dict):
    """-> (labels (rows=y, cols=x), origin_xy, res) or None. Cell (r, c) covers x in origin+c*res, y in origin+r*res."""
    g = snap.get('grid')
    if not g:
        return None
    return unrle(g['rle'], g['shape']), np.asarray(g['origin'], float), float(g['res'])


class FindP2bPolicy(FindPolicy):
    name = 'paper_find_p2b'
    _kb = None

    def reset(self, episode) -> None:
        super().reset(episode)
        if self.cfg.semantic is None:
            raise ValueError('find-p2b needs the semantic (SigLIP) block of the find config (B4 view evidence)')
        if FindP2bPolicy._kb is None:
            FindP2bPolicy._kb = KnowledgeBaseV2(REPO / KB_PATH)
        self.p2b_graph = FullSceneGraph(IncrementalRooms(), FindP2bPolicy._kb, self.target, {})
        self.p2b_views, self.p2b_snaps, self.p2b_s = 0, [], dict(add=0.0, segment=0.0)
        self._p2b_z = 0.0

    def _perceive(self, obs) -> None:
        before = self._sem_view
        super()._perceive(obs)
        if self._sem_view == before:                   # no new semantic view (B4: same rule)
            return
        g, o, k = self.p2b_graph, obs.observation, DEPTH_STRIDE
        t0 = time.perf_counter()
        self._p2b_z = float(obs.z_m)
        world = g.rooms.add_depth(np.asarray(o.depth_m)[::k, ::k], np.asarray(o.valid_depth)[::k, ::k], o.K,
                                  o.T_world_camera, self._p2b_z, k, 0, 0)
        s = self.clip.scores(self._last_feat, g.kb.prompts)[0] / TEMPERATURE
        probs = np.exp(s - s.max())
        g.add_view(world[::4], probs / probs.sum())
        self.p2b_views += 1
        t1 = time.perf_counter()
        self.p2b_s['add'] += t1 - t0
        if self.p2b_views % SEGMENT_EVERY == 0:
            g.rooms.segment()
            self.p2b_s['segment'] += time.perf_counter() - t1
        if self.p2b_views % SNAPSHOT_EVERY == 0:
            self.p2b_snaps.append(snapshot(g.rooms, g.objects, step=obs.step, views=self.p2b_views,
                                           robot_z=self._p2b_z, graph=g))

    def _on_detection(self, label, score, points_world, floor_z_m) -> None:
        self.p2b_graph.add_object(label, float(score), points_world, float(floor_z_m))

    def end_episode(self) -> dict:
        g = self.p2b_graph
        if self.p2b_views:
            g.rooms.segment()
            self.p2b_snaps.append(snapshot(g.rooms, g.objects, step=self.step, views=self.p2b_views,
                                           robot_z=self._p2b_z, graph=g))
        rec = super().end_episode()
        rec['p2b'] = dict(views=self.p2b_views, snapshots=len(self.p2b_snaps), objects=len(g.objects.nodes),
                          rooms=g.rooms.summary(), add_s=round(self.p2b_s['add'], 3),
                          segment_s=round(self.p2b_s['segment'], 3), depth_stride=DEPTH_STRIDE,
                          segment_every=SEGMENT_EVERY, snapshot_every=SNAPSHOT_EVERY, temperature=TEMPERATURE,
                          kb=g.kb.name, types=g.kb.types)
        if self.evidence_dir is not None:
            self.evidence_dir.mkdir(parents=True, exist_ok=True)
            path = self.evidence_dir / (self.episode_tag + '.p2b.json.gz')
            with gzip.open(path, 'wt', encoding='utf-8') as fo:
                json.dump(dict(schema_version=1, frame='canonical_z_up_v1', types=g.kb.types, snapshots=self.p2b_snaps), fo)
            rec['p2b']['file'] = path.name
        return rec


def make_policy_factory(config_path, *, evidence_dir=None, clip_factory=None):
    from ..paper.b3.policy import make_policy_factory as _b3_factory
    return _b3_factory(config_path, evidence_dir=evidence_dir, clip_factory=clip_factory,
                       config_cls=FindConfig, policy_cls=FindP2bPolicy, name='paper_find_p2b')
