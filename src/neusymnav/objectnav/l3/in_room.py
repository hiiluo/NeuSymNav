"""L3b ``in_room`` predicate (docs/objectnav/L3b-inroom-design.md §3, option (d) chosen 30/11).

For a candidate c of the target category and a room scope T (room functions):
  room r   = the HOV-SG room (IncrementalRooms, owned by the policy) under c's centroid, else the most common room id
             within ROOM_SEARCH_M; none -> pending;
  evidence = every object seen on this floor (both owners, read through RoomSceneView; c itself included) whose
             centre is within radius_m of c AND whose room (same rule, OBJ_ROOM_M) is r;
  shape    = area and elongation of the whole room r;
  v3       = RoomTypeV3.score(evidence, shape); best decision over T: A -> accept, D -> pending, R -> reject.
Same interface as the relation predicates (skill/predicates.py): check(cand_id, cand_points_xy, scene) -> Verdict.
Built only from detections, depth and pose; semantic GT is never read.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Callable, Dict, Iterator, Optional, Tuple

import numpy as np

from ..skill import predicates
from ..skill.scene_objects import SceneView
from ..skill.spec import RoomScope
from .room_type_v3 import RoomTypeV3

ROOM_SEARCH_M = 1.0          # candidate off the room cells (e.g. against a wall): most common id within this radius
OBJ_ROOM_M = 0.5             # same rule for evidence objects (as the P2b evaluator)
LEVEL_M = 0.5                # context objects: floor height within this of the robot's floor
ORDER = 'RDA'


class RoomSceneView(SceneView):
    """SceneView plus the policy's room segmentation and floor height, and a read of every object of both owners
    as (oid, detector-style name, centre xy). Memory candidates are named by their goal categories through
    ``label_of`` (tv_monitor -> 'television'); context objects by their detector label."""

    def __init__(self, memory, context, goal_of=None, *, rooms=None, floor_z_m: float = 0.0,
                 label_of: Optional[Callable[[str], str]] = None, maj_label: bool = False):
        super().__init__(memory, context, goal_of)
        self.rooms, self.floor_z_m = rooms, float(floor_z_m)
        self.label_of = label_of or (lambda cat: cat)
        # L3 T0.2 MAJ (journal 01/12): a memory candidate is named only by its most viewed goal categories (ties kept)
        # instead of every category the detector ever gave it. False = every category (v1-v3).
        self.maj_label = bool(maj_label)

    def all_objects(self) -> Iterator[Tuple[str, str, Tuple[float, float]]]:
        if self.memory is not None:
            for c in self.memory.candidates.values():
                p = c.points
                if not len(p) or not (self.floor_z_m - LEVEL_M <= float(np.median(p[:, 2])) <= self.floor_z_m + 2.5):
                    continue
                cx, cy = c.centroid_xy
                nv = {k: len(v) for k, v in c.views.items() if v}          # views per goal category (frames)
                top = max(nv.values(), default=0)
                for cat in sorted(k for k, n in nv.items() if not self.maj_label or n == top):
                    yield 'g%d' % c.cid, self.label_of(cat), (cx, cy)
        for o in self.context.objects.values():
            if abs(o.floor_z_m - self.floor_z_m) <= LEVEL_M:
                b = o.box
                yield 'c%d' % o.oid, o.label, (float(b[0] + b[3]) / 2, float(b[1] + b[4]) / 2)


def room_of(rooms, xy, radius_m: float) -> int:
    """Room id under ``xy``, else the most common id within ``radius_m`` (0: none)."""
    if rooms is None or rooms.origin is None:
        return 0
    rid = rooms.room_at(xy)
    if rid or radius_m <= 0:
        return rid
    r, c = rooms.cell(xy)
    k = int(round(radius_m / rooms.cfg.resolution_m))
    win = rooms.labels[max(0, r - k):r + k + 1, max(0, c - k):c + k + 1]
    vals = win[win > 0]
    if not len(vals):
        return 0
    ids, cnt = np.unique(vals, return_counts=True)
    return int(ids[np.argmax(cnt)])


def room_shape(rooms, rid: int) -> Optional[dict]:
    """Area (m^2) and elongation (PCA length / width) of room ``rid``'s cells."""
    rr, cc = np.nonzero(rooms.labels == rid)
    if len(rr) < 4:
        return None
    res = rooms.cfg.resolution_m
    if len(rr) > 20000:                                   # PCA on a subsample; the area uses every cell
        step = len(rr) // 20000 + 1
        sr, sc = rr[::step], cc[::step]
    else:
        sr, sc = rr, cc
    q = np.stack([sc, sr], 1).astype(np.float64) * res
    q -= q.mean(0)
    _, evec = np.linalg.eigh(np.cov(q.T))
    pr = q @ evec
    rng = pr.max(0) - pr.min(0) + res
    return dict(area=float(len(rr) * res * res), elong=float(rng.max() / max(rng.min(), res)))


class ViewRooms:
    """L3 NS (journal 01/12): recent semantic views as (camera xy, yaw, room-type probabilities). ``query`` returns the
    mean probabilities of the latest ``k`` views whose optical axis points at ``xy`` within ``half_fov`` and ``max_m``."""

    def __init__(self, k: int = 10, half_fov_deg: float = 40.0, max_m: float = 4.0, keep: int = 400):
        self.k, self.half_fov, self.max_m, self.keep = int(k), math.radians(float(half_fov_deg)), float(max_m), int(keep)
        self.views = []          # (index, x, y, yaw, probs dict)
        self.count = 0

    def add(self, xy, yaw: float, probs: dict) -> None:
        self.views.append((self.count, float(xy[0]), float(xy[1]), float(yaw), dict(probs)))
        self.count += 1
        if len(self.views) > self.keep:
            self.views.pop(0)

    def query(self, xy):
        got = []
        for i, x, y, yaw, p in reversed(self.views):
            dx, dy = xy[0] - x, xy[1] - y
            off = (math.atan2(dy, dx) - yaw + math.pi) % (2 * math.pi) - math.pi
            if abs(off) <= self.half_fov and math.hypot(dx, dy) <= self.max_m:
                got.append((i, p))
                if len(got) >= self.k:
                    break
        if not got:
            return None, ()
        keys = got[0][1].keys()
        return {t: sum(p[t] for _, p in got) / len(got) for t in keys}, tuple(i for i, _ in got)


def current_room_decision(rooms, scene, clf, views, scope_types, xy, beta: float = 0.5, k: int = 10,
                          skip=('hallway',)):
    """L3 Stay (journal 02/12): NS decision ('A' / 'D' / 'R', best over the scope types) of the HOV-SG room under ``xy``:
    v3 on every object of that room (its shape) + beta * log(n q), q = mean room probabilities of the latest ``k`` views
    taken inside that room. -> (decision or None, room id)."""
    if rooms is None or rooms.origin is None:
        return None, 0
    rid = room_of(rooms, xy, OBJ_ROOM_M)
    if not rid:
        return None, 0
    objs = [dict(name=n, center=c) for _o, n, c in scene.all_objects() if room_of(rooms, c, OBJ_ROOM_M) == rid]
    out = clf.score(objs, room_shape(rooms, rid))
    q = None
    if views is not None:
        inside = [p for _i, x, y, _yaw, p in views.views if room_of(rooms, (x, y), OBJ_ROOM_M) == rid][-k:]
        if inside:
            q = {t: sum(p[t] for p in inside) / len(inside) for t in inside[0]}
    best = 'R'
    for t in scope_types:
        P = out['P'][t]
        if q is not None and t not in skip and t in q:
            x = math.log(P / (1 - P)) + beta * math.log(max(q[t], 1e-6) * len(q))
            P = 1 / (1 + math.exp(-x))
        d = 'A' if P >= 0.5 else ('D' if P >= 0.1 else 'R')
        best = max(best, d, key=ORDER.index)
    return best, rid


CLOSED_TYPES = ('bedroom', 'bathroom', 'kitchen', 'office')
HALL_MIN_P = 0.25


def hall_accept(out: dict) -> bool:
    """L3 HX (journal 01/12): a hallway is accepted when a geometric G rule raised P(hallway) to >= 0.25 and every
    closed room type is ruled out ('R') on the same evidence. v3 alone never accepts a hallway (P <= 0.28)."""
    return (out['P'].get('hallway', 0.0) >= HALL_MIN_P
            and all(out['decision'].get(t) == 'R' for t in CLOSED_TYPES if t in out['decision']))


class InRoomPredicate:
    def __init__(self, scope: RoomScope, classifier: RoomTypeV3, radius_m: float = 2.5,
                 dw: Optional[Tuple[float, float]] = None, self_label: Optional[str] = None,
                 hall_rule: bool = False, views: Optional[ViewRooms] = None, ns_beta: float = 0.0,
                 ns_skip: Tuple[str, ...] = ('hallway',)):
        if not 0 < radius_m <= 10:
            raise ValueError('in_room radius_m must be in (0, 10] m')
        if dw is not None and not 0 <= dw[0] < dw[1] <= radius_m:
            raise ValueError('in_room dw must be (d_full, d_zero) with 0 <= d_full < d_zero <= radius_m')
        # L3 DW (journal 01/12): evidence weight w = 1 within d_full of the candidate, linear to 0 at d_zero;
        # the candidate itself keeps w = 1. None = flat evidence (v1 / v2).
        self.dw = None if dw is None else (float(dw[0]), float(dw[1]))
        # L3 SL: the candidate contributes only its goal label (None = every label the detector gave it, v1-v3);
        # L3 HX: hall_accept above (False = v1-v3).
        self.self_label, self.hall_rule = self_label, bool(hall_rule)
        # L3 NS: logit P(t) += ns_beta * log(n_types * q(t)), q = view room probabilities at the candidate (ViewRooms);
        # types in ns_skip keep the object-only P (hallway: views of open hall spaces look like the next room).
        self.views, self.ns_beta, self.ns_skip = views, float(ns_beta), tuple(ns_skip)
        unknown = set(scope.types) - set(classifier.types)
        if unknown:
            raise ValueError('room scope types %s are not classifier types %s' % (sorted(unknown), classifier.types))
        self.scope, self.clf, self.radius_m = scope, classifier, float(radius_m)
        self.name = 'in_room:%s' % '|'.join(sorted(scope.types))
        self._cache: Dict[tuple, predicates.Verdict] = {}
        self._shapes: Dict[tuple, Optional[dict]] = {}

    def check(self, cand_id: str, cand_points_xy, scene: RoomSceneView) -> predicates.Verdict:
        rooms = getattr(scene, 'rooms', None)
        p = np.asarray(cand_points_xy, dtype=np.float64).reshape(-1, 2)
        if rooms is None or rooms.origin is None or not len(p):
            return predicates.Verdict(predicates.PENDING, dict(reason='no_rooms'))
        cxy = (float(p[:, 0].mean()), float(p[:, 1].mean()))
        rid = room_of(rooms, cxy, ROOM_SEARCH_M)
        if not rid:
            return predicates.Verdict(predicates.PENDING, dict(reason='no_room', revision=rooms.revision))
        ev = []
        for oid, name, xy in scene.all_objects():
            if math.dist(xy, cxy) <= self.radius_m and (oid == cand_id or room_of(rooms, xy, OBJ_ROOM_M) == rid):
                if oid == cand_id and self.self_label is not None and name != self.self_label:
                    continue
                ev.append((oid, name, xy))
        q, vids = (None, ())
        if self.views is not None and self.ns_beta > 0:
            q, vids = self.views.query(cxy)
        key = (cand_id, rid, rooms.revision, tuple(sorted((o, n) for o, n, _ in ev)), vids)
        if key in self._cache:
            return self._cache[key]
        skey = (rid, rooms.revision)
        if skey not in self._shapes:
            self._shapes[skey] = room_shape(rooms, rid)
        objs = []
        for oid, n, xy in ev:
            o = dict(name=n, center=xy)
            if self.dw is not None and oid != cand_id:
                d0, d1 = self.dw
                o['w'] = max(0.0, min(1.0, (d1 - math.dist(xy, cxy)) / (d1 - d0)))
            objs.append(o)
        out = self.clf.score(objs, self._shapes[skey])
        dec = dict(out['decision'])
        P = dict(out['P'])
        if q is not None:
            n = len(q)
            for t in P:
                if t in self.ns_skip or t not in q:
                    continue
                x = math.log(P[t] / (1 - P[t])) + self.ns_beta * math.log(max(q[t], 1e-6) * n)
                P[t] = 1 / (1 + math.exp(-x))
                dec[t] = 'A' if P[t] >= 0.5 else ('D' if P[t] >= 0.1 else 'R')
        if self.hall_rule and 'hallway' in self.scope.types and hall_accept(out):
            dec['hallway'] = 'A'
        best = max((dec[t] for t in self.scope.types), key=ORDER.index)
        answer = {'A': predicates.ACCEPT, 'D': predicates.PENDING, 'R': predicates.REJECT}[best]
        detail = dict(room=rid, revision=rooms.revision, evidence=len(ev), decision=best,
                      P={t: round(P[t], 3) for t in self.scope.types}, kb=out['kb'], fired=out['fired'],
                      ns_q=None if q is None else {t: round(q[t], 3) for t in self.scope.types if t in q}, ns_views=len(vids),
                      names=dict(Counter(n for _, n, _ in ev)))
        v = predicates.Verdict(answer, detail)
        self._cache[key] = v
        return v

    def p_scope(self, verdict: predicates.Verdict) -> float:
        """max P over the scope types of a verdict (0 when the room is unknown): the settle rank inside a class."""
        return max((verdict.detail.get('P') or {}).values(), default=0.0)
