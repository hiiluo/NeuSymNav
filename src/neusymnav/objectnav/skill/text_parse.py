"""Rule-based parser: instruction text -> ``TargetSpec`` (taxonomy-v1 vocabulary, no model).

Anchors are the taxonomy labels (names and aliases, plural allowed) named in the text, minus the target
category's own detector labels. ``near`` uses label families, because the text, the detector and the
HM3D annotators name the same object differently (text 'carpet', detector 'rug'; 'table' for a coffee
table): a generic member matches every member, a specific one matches itself and its generic member.

Left/right/behind in the InstanceNav text refer to the goal image frame, not to a 3-D relation, so the
parser turns every anchor into ``near`` (journal L2, 26/11: the oracle study). Attributes keep the
instance description as free text for an attribute scorer.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import FrozenSet, Iterable, List, Tuple

from .spec import Relation, TargetSpec

REPO = Path(__file__).resolve().parents[4]
TAXONOMY = REPO / 'configs/taxonomy-v1.json'

FAMILIES = {'table': ('table', 'dining table', 'coffee table', 'desk'), 'carpet': ('carpet', 'rug'),
            'rug': ('carpet', 'rug'), 'lamp': ('lamp', 'floor lamp'), 'shelf': ('shelf', 'bookcase')}
SPECIFIC = {'dining table': 'table', 'coffee table': 'table', 'desk': 'table', 'floor lamp': 'lamp',
            'bookcase': 'shelf'}


def anchor_labels(anchor: str) -> FrozenSet[str]:
    """Detector labels that count as ``anchor`` for a relation."""
    if anchor in FAMILIES:
        return frozenset(FAMILIES[anchor])
    return frozenset((anchor, SPECIFIC[anchor])) if anchor in SPECIFIC else frozenset((anchor,))


@lru_cache(maxsize=4)
def vocabulary(path: Path = TAXONOMY) -> Tuple[Tuple[str, str], ...]:
    """(term, taxonomy label) pairs: every category name and alias."""
    tax = json.loads(Path(path).read_text())
    pairs = {c: c for c in tax['categories']}
    pairs.update(tax['aliases'])
    return tuple(sorted(pairs.items()))


@lru_cache(maxsize=256)
def _pattern(term: str):
    return re.compile(r'\b%s(e?s)?\b' % re.escape(term).replace(r'\ ', r'\s+'))


def anchors_in(text: str, own_labels: Iterable[str] = (), vocab=None) -> List[str]:
    """Taxonomy labels named in ``text`` (sorted), keeping 'dining table' rather than also 'table'."""
    text = text.lower()
    found = {label for term, label in (vocab or vocabulary()) if _pattern(term).search(text)}
    found = {f for f in found if not any(f != g and re.search(r'\b%s$' % re.escape(f), g) for g in found)}
    return sorted(found - set(own_labels))


def parse_instance(category: str, intrinsic: str, extrinsic: str, own_labels: Iterable[str], *,
                   near_m: float = 0.5) -> TargetSpec:
    """InstanceNav text goal -> spec: every anchor of the surroundings text as ``near``, the instance text
    as an attribute."""
    rels = tuple(Relation('near', a, near_m) for a in anchors_in(extrinsic, own_labels))
    attrs = (intrinsic.strip(),) if intrinsic.strip() else ()
    return TargetSpec(category, relations=rels, attributes=attrs, text=(intrinsic + '\n' + extrinsic).strip())
