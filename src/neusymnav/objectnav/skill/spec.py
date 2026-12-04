"""What the ``find`` skill is asked for, and what it returns."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional, Tuple

RELATIONS = ('near',)                 # geometric relations the skill can check (skill/predicates.py)


@dataclass(frozen=True)
class Relation:
    """``rel`` between the target and an object of detector label (or goal category) ``anchor``."""
    rel: str
    anchor: str
    max_m: float = 1.0

    def __post_init__(self):
        if self.rel not in RELATIONS:
            raise ValueError('unknown relation %r (known: %s)' % (self.rel, ', '.join(RELATIONS)))
        if not self.anchor:
            raise ValueError('relation needs an anchor label')
        if not 0 < self.max_m <= 5.0:
            raise ValueError('relation max_m must be in (0, 5] m')


@dataclass(frozen=True)
class RoomScope:
    """The target must lie in a room of one of ``types`` (room functions of the v3 classifier: bedroom, kitchen, ...).
    ``text`` is the room name of the instruction (e.g. 'Living room', 'Tie: Kitchen & Living room')."""
    types: Tuple[str, ...]
    text: str = ''

    def __post_init__(self):
        if not self.types:
            raise ValueError('a room scope needs at least one room type')


@dataclass(frozen=True)
class TargetSpec:
    """A goal category plus the instance constraints a symbolic layer derived from an instruction.

    ``attributes`` are free text kept for the record (no attribute predicate exists yet);
    ``text`` is the instruction the spec came from, if any.
    """
    category: str
    relations: Tuple[Relation, ...] = ()
    attributes: Tuple[str, ...] = ()
    text: str = ''
    scope: Optional[RoomScope] = None          # L3b: the room the instruction names (in_room predicate)

    def __post_init__(self):
        if not self.category:
            raise ValueError('target spec needs a category')

    @property
    def plain(self) -> bool:
        """No instance or room constraint: the skill is B3 v5."""
        return not self.relations and self.scope is None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class FindResult:
    """found: stopped at an object (``fallback`` when it was never confirmed); exhausted: no frontier left;
    budget: the episode ended before the skill decided."""
    status: str
    object_id: Optional[str] = None
    fallback: bool = False
    steps: int = 0
    rejected: Tuple[Tuple[str, str], ...] = field(default=())      # (object id, reason) per vetoed STOP

    STATUSES = ('found', 'exhausted', 'budget')

    def __post_init__(self):
        if self.status not in self.STATUSES:
            raise ValueError('unknown find status %r' % self.status)
        if (self.status == 'found') != (self.object_id is not None):
            raise ValueError('an object id goes with status found, and only with it')

    def to_dict(self) -> dict:
        return dict(status=self.status, object_id=self.object_id, fallback=self.fallback, steps=self.steps,
                    rejected=[list(r) for r in self.rejected])
