"""Objects of the episode, each with exactly one owner.

* Goal-category objects (chair, bed, sofa, toilet, tv_monitor, plant) are owned by B0's
  ``CandidateMemory``: voxel association, merging and confirmation stay exactly as in B3 v5.
* Every other detector label (table, window, sink, ...) is owned by ``ContextObjects`` below.

The split is by label, so no detection reaches both owners and no object has two ids. ``SceneView``
reads both under one id space: ``g<cid>`` for memory candidates, ``c<n>`` for context objects. Built only
from the robot's detections and pose; semantic GT is never read. Starts empty every episode.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Union

import numpy as np


@dataclass
class ContextObject:
    oid: int
    label: str
    box: np.ndarray                       # x0, y0, z0, x1, y1, z1 (world, union of its detections)
    floor_z_m: float
    best_score: float
    views: int
    first_frame: int
    last_frame: int


class ContextObjects:
    """Objects of non-goal labels: a detection joins an object of the same label on the same floor whose
    box, grown by ``merge_m``, holds the detection's median point; otherwise it starts a new object."""

    def __init__(self, merge_m: float = 0.6, min_score: float = 0.35, level_m: float = 0.5, min_points: int = 10):
        self.merge_m, self.min_score, self.level_m, self.min_points = float(merge_m), float(min_score), float(level_m), int(min_points)
        self.objects: Dict[int, ContextObject] = {}
        self._next = 1

    def add(self, frame_index: int, label: str, score: float, points_world, floor_z_m: float) -> Optional[int]:
        if score < self.min_score or points_world is None or len(points_world) < self.min_points:
            return None
        pts = np.asarray(points_world, dtype=np.float64).reshape(-1, 3)
        box = np.concatenate([pts.min(axis=0), pts.max(axis=0)])
        mx, my = np.median(pts[:, 0]), np.median(pts[:, 1])
        g = self.merge_m
        for obj in self.objects.values():
            if (obj.label == label and abs(obj.floor_z_m - floor_z_m) <= self.level_m
                    and obj.box[0] - g <= mx <= obj.box[3] + g and obj.box[1] - g <= my <= obj.box[4] + g):
                obj.box = np.concatenate([np.minimum(obj.box[:3], box[:3]), np.maximum(obj.box[3:], box[3:])])
                obj.best_score = max(obj.best_score, float(score))
                obj.views += 1
                obj.last_frame = max(obj.last_frame, frame_index)
                return obj.oid
        obj = ContextObject(self._next, label, box, float(floor_z_m), float(score), 1, frame_index, frame_index)
        self.objects[obj.oid] = obj
        self._next += 1
        return obj.oid

    def summary(self) -> List[dict]:
        return [dict(id='c%d' % o.oid, label=o.label, box=[round(float(v), 3) for v in o.box], views=o.views,
                     best=round(o.best_score, 3), first_frame=o.first_frame, last_frame=o.last_frame)
                for o in sorted(self.objects.values(), key=lambda o: o.oid)]


@dataclass(frozen=True)
class SceneObject:
    """A read-only view of one object of either owner, with its floor-plan box."""
    oid: str
    labels: tuple                     # goal categories with views (memory) or the single detector label
    box_xy: tuple                     # x0, y0, x1, y1

    def distance_m(self, points_xy) -> float:
        """Smallest floor-plan distance from any of ``points_xy`` to this object's box (0 inside it)."""
        p = np.asarray(points_xy, dtype=np.float64).reshape(-1, 2)
        if not len(p):
            return float('inf')
        x0, y0, x1, y1 = self.box_xy
        dx = np.maximum(0.0, np.maximum(x0 - p[:, 0], p[:, 0] - x1))
        dy = np.maximum(0.0, np.maximum(y0 - p[:, 1], p[:, 1] - y1))
        return float(np.min(np.hypot(dx, dy)))


class SceneView:
    """Both owners through one read-only interface. Memory candidates carry goal categories
    ('tv_monitor'), context objects detector labels ('television'); ``goal_of`` maps a detector label to
    its goal category so a relation names objects by detector label only."""

    def __init__(self, memory, context: ContextObjects, goal_of: Optional[Callable[[str], Optional[str]]] = None):
        self.memory, self.context, self.goal_of = memory, context, goal_of

    def objects(self, labels: Union[str, Iterable[str]], exclude: Optional[str] = None) -> Iterator[SceneObject]:
        """Objects that carry one of ``labels``: a memory candidate seen as the matching goal category, or a
        context object with that detector label."""
        labels = {labels} if isinstance(labels, str) else set(labels)
        cats = {(self.goal_of(l) if self.goal_of else None) or l for l in labels}
        if self.memory is not None:
            for c in self.memory.candidates.values():
                oid = 'g%d' % c.cid
                if oid != exclude and any(c.views.get(k) for k in cats):
                    yield SceneObject(oid, tuple(sorted(c.views)), tuple(float(v) for v in c.box_xy))
        for o in self.context.objects.values():
            if o.label in labels:
                b = o.box
                yield SceneObject('c%d' % o.oid, (o.label,), (float(b[0]), float(b[1]), float(b[3]), float(b[4])))
