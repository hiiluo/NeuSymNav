"""Room-type classifier v3 for the runtime (L3b ``in_room``). Same values and logic as the frozen P2a'' oracle
(tools/objectnav/l3/room_type_oracle_v3.py, journal L3-sequential 29-30/11); tests/test_l3b_in_room.py checks that this
copy scores exactly like tools/objectnav/l3/room_type_v3_core.py. Any change needs a new registration.

P(t | evidence) = sigmoid(b + sum_unique w+ + sum R + sum G - sum E), one Bernoulli per room function;
decision per function: 'A' (P >= 0.50), 'D' (0.10 <= P < 0.50), 'R' (P < 0.10). Inputs are detector labels and floor-plan
positions only (no semantic GT): objs = [dict(name, center=(x, y))], shape = dict(area, elong) or None.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Optional

# ---- frozen values (P2a'', primary config without E0) ----
B = math.log(1 / 7)
EPS_OBJ = 0.05
TAU_A, TAU_R = 0.50, 0.10
REL = dict(office_desk_chair=2.0, office_device=1.0, dining_table_chairs=3.0, util_washer_dryer=1.5, util_dryer_only=1.5)
D_DESK_CHAIR, D_DESK_DEV, D_TABLE_CHAIR, D_WASH_DRY = 1.0, 1.5, 1.2, 1.5
G_ELONG, G_KBDENS, G_STAIRS, G_OPEN = (1.8, 1.0), (0.05, 1.0), 1.5, (30.0, 1.3, -0.5)
EXCL = [
    ('E1_bed', {'bed'}, ('office', 'living_room', 'dining_room', 'kitchen'), 2.0),
    ('E2_toilet_bath', {'toilet', 'bathtub'}, ('kitchen', 'dining_room', 'living_room', 'office'), 2.0),
    ('E3_bath_utility', {'toilet', 'bathtub'}, ('utility',), 1.0),
    ('E4_kitchen_appl', {'fridge', 'oven', 'dishwasher'}, ('bedroom', 'bathroom'), 2.0),
]
OFFICE_DEV = {'computer monitor', 'laptop', 'printer'}


def _head(n: str) -> str:
    w = n.split()
    return w[-1] if w else ''


def _sig(x: float) -> float:
    return 1 / (1 + math.exp(-x))


class RoomTypeV3:
    def __init__(self, kb: dict, taxonomy: dict, alias: dict, *, ev_min_views: int = 1, excl_min_views: int = 1,
                 g_elong_w: float = G_ELONG[1]):
        # L3 classifier variants (journal 01/12, defaults = frozen v3): an object counts as evidence only with
        # views >= ev_min_views (the candidate itself, key 'keep', always counts); exclusion rules E1-E4 fire only
        # from objects with views >= excl_min_views; g_elong_w is the hallway elongation weight. Objects without
        # 'views' count as 1 view.
        self.ev_min_views, self.excl_min_views, self.g_elong_w = int(ev_min_views), int(excl_min_views), float(g_elong_w)
        self.types: List[str] = list(kb['room_prompts'])
        self.wpos: Dict[str, List[float]] = {}
        for lab, v in kb['object_room'].items():
            if lab.startswith('_'):
                continue
            p = [float(v[t]) for t in self.types]
            m = sum(p) / len(p)
            self.wpos[lab] = [max(0.0, math.log((x + EPS_OBJ) / (m + EPS_OBJ))) for x in p]
        self.talias, self.to_kb, self.rn = taxonomy['aliases'], alias['to_kb'], alias['rule_names']

    @classmethod
    def load(cls, kb_path, taxonomy_path, alias_path, **variant) -> 'RoomTypeV3':
        return cls(*(json.loads(Path(p).read_text()) for p in (kb_path, taxonomy_path, alias_path)), **variant)

    def label(self, n: str) -> Optional[str]:
        w = n.split()
        for c in (n, ' '.join(w[-2:]), _head(n)):
            if not c:
                continue
            for x in (c, self.talias.get(c), self.to_kb.get(c)):
                if x and x in self.wpos:
                    return x
        return None

    def score(self, objs: List[dict], shape: Optional[dict]) -> dict:
        T, rn = self.types, self.rn
        nv = lambda o: int(o.get('views', 1))
        if self.ev_min_views > 1:
            objs = [o for o in objs if o.get('keep') or nv(o) >= self.ev_min_views]
        labs_ex = {l for l in (self.label(o['name']) for o in objs if o.get('keep') or nv(o) >= self.excl_min_views) if l}
        lw: Dict[str, float] = {}                     # per label: largest object weight 'w' (default 1 = frozen v3)
        for o in objs:
            l = self.label(o['name'])
            if l:
                lw[l] = max(lw.get(l, 0.0), float(o.get('w', 1.0)))
        labs = set(lw)
        pos = {t: sum(self.wpos[l][i] * lw[l] for l in labs) for i, t in enumerate(T)}
        rel = dict.fromkeys(T, 0.0)
        fired = []
        d = lambda a, b: math.dist(a['center'][:2], b['center'][:2])
        chairs = [o for o in objs if _head(o['name']) in rn['chair_head_nouns']]
        desks = [o for o in objs if _head(o['name']) in rn['desk_head_nouns']]
        devs = [o for o in objs if self.label(o['name']) in OFFICE_DEV]
        tables = [o for o in objs if o['name'] in rn['dining_table_exact']]
        wash = [o for o in objs if o['name'] in rn['washer_exact']]
        dry = [o for o in objs if o['name'] in rn['dryer_exact']]
        if any(d(k, c) <= D_DESK_CHAIR for k in desks for c in chairs):
            rel['office'] += REL['office_desk_chair']; fired.append('office_desk_chair')
            if any(d(k, v) <= D_DESK_DEV for k in desks for v in devs):
                rel['office'] += REL['office_device']; fired.append('office_device')
        if any(sum(d(t, c) <= D_TABLE_CHAIR for c in chairs) >= 3 for t in tables):
            rel['dining_room'] += REL['dining_table_chairs']; fired.append('dining_table_chairs')
        if wash and any(d(w, y) <= D_WASH_DRY for w in wash for y in dry):
            rel['utility'] += REL['util_washer_dryer']; fired.append('util_washer_dryer')
        elif dry and not wash:
            rel['utility'] += REL['util_dryer_only']; fired.append('util_dryer_only')
        g = 0.0
        if shape:
            if shape['elong'] >= G_ELONG[0]:
                g += self.g_elong_w; fired.append('g_elong')
            if len(labs) / max(shape['area'], 1.0) < G_KBDENS[0]:
                g += G_KBDENS[1]; fired.append('g_kbdens')
            if shape['area'] > G_OPEN[0] and shape['elong'] < G_OPEN[1]:
                g += G_OPEN[2]; fired.append('g_open')
        if any('stair' in o['name'] or o.get('mpcat40') == 'stairs' for o in objs):
            g += G_STAIRS; fired.append('g_stairs')
        neg = dict.fromkeys(T, 0.0)
        for name, trig, funcs, eta in EXCL:
            if labs_ex & trig:
                fired.append(name)
                wx = max(lw.get(l, 1.0) for l in labs_ex & trig)
                for t in funcs:
                    neg[t] += eta * wx
        support = {t: pos[t] + rel[t] + (max(g, 0.0) if t == 'hallway' else 0.0) for t in T}
        P = {t: _sig(B + pos[t] + rel[t] + (g if t == 'hallway' else 0.0) - neg[t]) for t in T}
        dec = {t: 'A' if p >= TAU_A else ('D' if p >= TAU_R else 'R') for t, p in P.items()}
        return dict(P=P, decision=dec, support=support, fired=fired, kb=sorted(labs))
