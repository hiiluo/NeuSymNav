"""Room names of an instruction -> room functions of the v3 classifier (hand-written table, L3 plan R5).

The same table as the P2a'/P2a'' oracles (``ROOM_MAP`` of tools/objectnav/l3/room_type_oracle_v2.py). LangMap
"Tie: A & B" names accept either function. A name outside the table (Rec room, Walk-in closet, Storage, Garage) maps
to nothing: the skill then runs without a room scope and records ``scope_dropped``.
"""
from __future__ import annotations

from typing import FrozenSet

ROOM_MAP = {'Bedroom': 'bedroom', 'Bathroom': 'bathroom', 'Kitchen': 'kitchen', 'Living room': 'living_room',
            'Dining room': 'dining_room', 'Office': 'office', 'Hall': 'hallway', 'Laundry room': 'utility'}


def room_types(name: str) -> FrozenSet[str]:
    name = (name or '').strip()
    names = [s.strip() for s in name[4:].split('&')] if name.startswith('Tie:') else [name]
    return frozenset(ROOM_MAP[n] for n in names if n in ROOM_MAP)
