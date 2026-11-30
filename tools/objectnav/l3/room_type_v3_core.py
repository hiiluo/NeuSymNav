"""Room-type classifier v3 scoring core, input-agnostic (for P2b on real trajectories and for the HM3D dev check).

Same frozen values and logic as room_type_oracle_v3.py (P2a'', primary config without E0). Equivalence against the
frozen script is checked on MP3D train regions (journal L3-sequential, 30/11); any change here needs a new registration.

  clf = RoomTypeV3(kb_json, taxonomy_json, alias_json)
  out = clf.score(objs, shape)
    objs : list of dict(name=str (lowercase), center=(x, y) metres, optional mpcat40=str)
    shape: dict(area=m^2, elong=length/width) or None when no floor footprint is known
    out  : dict(P={type: p}, decision={type: 'A'|'D'|'R'}, support={type: positive evidence}, fired=[rules], kb=[labels])
Runtime note: at P2b the names are detector categories and the shape comes from the agent's own region (HOV-SG);
semantic GT is never an input there.
"""
import math

from room_type_oracle_v3 import (B, D_DESK_CHAIR, D_DESK_DEV, D_TABLE_CHAIR, D_WASH_DRY, EPS_OBJ, EXCL, G_ELONG,
                                 G_KBDENS, G_OPEN, G_STAIRS, OFFICE_DEV, REL, TAU_A, TAU_R, head, sig)


class RoomTypeV3:
    def __init__(self, kb, taxonomy, alias):
        self.types = list(kb['room_prompts'])
        self.wpos = {}
        for lab, v in kb['object_room'].items():
            if lab.startswith('_'): continue
            p = [float(v[t]) for t in self.types]; m = sum(p) / len(p)
            self.wpos[lab] = [max(0.0, math.log((x + EPS_OBJ) / (m + EPS_OBJ))) for x in p]
        self.talias = taxonomy['aliases']; self.to_kb = alias['to_kb']; self.rn = alias['rule_names']

    def label(self, n):
        w = n.split()
        for c in (n, ' '.join(w[-2:]), head(n)):
            if not c: continue
            for x in (c, self.talias.get(c), self.to_kb.get(c)):
                if x and x in self.wpos: return x
        return None

    def score(self, objs, shape):
        T = self.types; rn = self.rn
        labs = {l for l in (self.label(o['name']) for o in objs) if l}
        pos = {t: sum(self.wpos[l][i] for l in labs) for i, t in enumerate(T)}
        rel = dict.fromkeys(T, 0.0); fired = []
        d = lambda a, b: math.dist(a['center'][:2], b['center'][:2])
        chairs = [o for o in objs if head(o['name']) in rn['chair_head_nouns']]
        desks = [o for o in objs if head(o['name']) in rn['desk_head_nouns']]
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
            if shape['elong'] >= G_ELONG[0]: g += G_ELONG[1]; fired.append('g_elong')
            if len(labs) / max(shape['area'], 1.0) < G_KBDENS[0]: g += G_KBDENS[1]; fired.append('g_kbdens')
            if shape['area'] > G_OPEN[0] and shape['elong'] < G_OPEN[1]: g += G_OPEN[2]; fired.append('g_open')
        if any('stair' in o['name'] or o.get('mpcat40') == 'stairs' for o in objs): g += G_STAIRS; fired.append('g_stairs')
        neg = dict.fromkeys(T, 0.0)
        for name, trig, funcs, eta in EXCL:
            if labs & trig:
                fired.append(name)
                for t in funcs: neg[t] += eta
        support = {t: pos[t] + rel[t] + (max(g, 0.0) if t == 'hallway' else 0.0) for t in T}
        P = {t: sig(B + pos[t] + rel[t] + (g if t == 'hallway' else 0.0) - neg[t]) for t in T}
        dec = {t: 'A' if p >= TAU_A else ('D' if p >= TAU_R else 'R') for t, p in P.items()}
        return dict(P=P, decision=dec, support=support, fired=fired, kb=sorted(labs))
