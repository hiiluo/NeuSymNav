"""Instance predicates checked before the skill STOPs at a candidate.

A predicate answers ``accept``, ``reject`` or ``pending`` (cannot be decided yet, e.g. no anchor seen)
and leaves a trace row. A vetoed candidate keeps its ``predicate_*`` reason; ``FindPolicy`` re-checks it
while exploring and returns it to the pool once the predicate accepts (anchors seen later).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .scene_objects import SceneView
from .spec import Relation
from .text_parse import anchor_labels

ACCEPT, REJECT, PENDING = 'accept', 'reject', 'pending'


@dataclass(frozen=True)
class Verdict:
    answer: str
    detail: dict


class NearPredicate:
    """The candidate's footprint lies within ``max_m`` of an object labelled ``anchor`` (floor plan)."""

    def __init__(self, relation: Relation):
        if relation.rel != 'near':
            raise ValueError('NearPredicate checks near, not %r' % relation.rel)
        self.anchor, self.max_m = relation.anchor, float(relation.max_m)
        self.labels = anchor_labels(self.anchor)          # label family ('table' also counts a desk)
        self.name = 'near:%s' % self.anchor

    def check(self, cand_id: str, cand_points_xy, scene: SceneView) -> Verdict:
        best: Optional[tuple] = None
        for obj in scene.objects(self.labels, exclude=cand_id):
            d = obj.distance_m(cand_points_xy)
            if best is None or d < best[0]:
                best = (d, obj.oid)
        if best is None:
            return Verdict(PENDING, dict(anchor=self.anchor, seen=0))
        detail = dict(anchor=self.anchor, nearest=best[1], distance_m=round(best[0], 3), max_m=self.max_m)
        return Verdict(ACCEPT if best[0] <= self.max_m else REJECT, detail)


def build(relation: Relation):
    if relation.rel == 'near':
        return NearPredicate(relation)
    raise ValueError('no predicate for relation %r' % relation.rel)
