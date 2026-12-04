"""``find``: B3 v5 as a skill with a target spec, anchor objects, a match score and a structured result.

Equivalence with B3 v5 (the L1 gate): for a plain spec (a category, no relation) every decision goes
through the B3 code unchanged (``_act_explore``, ``_stop_veto`` and ``_exhausted_hook`` only add work when
the spec has relations). The skill only adds bookkeeping that no decision reads: context objects fed by
the B0 ``_on_other_detection`` hook, the category profile, and the result record.

With relations, a candidate's score is the number of relations it satisfies (soft: the 26/11 oracle
study shows a hard AND loses the goal in ~2/3 of InstanceNav episodes). STOP rule, two phases:
  * search (step < ``settle_step``): stop only at a full match; a partial match is deferred
    (``predicate_partial:<k>/<n>``) and re-scored while exploring, back in the pool once it matches fully;
  * settle (from ``settle_step``, or when the frontiers run out): go to the best-ranked deferred
    candidate and stop at any candidate scoring at least the best known.

Attributes (``find.attr``, optional): the instance text is matched against each candidate's best crop
with the B3 SigLIP model; the text embedding comes from a file exported offline
(tools/objectnav/instance/export_instance_texts.py; the runtime has no text encoder). The 27/11 oracle
study shows the raw similarity has no usable absolute threshold (goal and same-category distractors
overlap), so it only ranks: settle picks max(relations satisfied + weight * z(similarity among the
deferred candidates)), nearest among ties. The search-phase STOP rule is unchanged.

Level guard (``find.level_guard_m``, optional): the obstacle map keeps one grid per floor level
(paper/obstacle_map.py, level_change 0.5 m) and cannot plan across levels, so a candidate deferred on one
floor is unreachable once the robot is on another (dev160 27/11: 17 episodes; 5 ended with no STOP). With
the guard, each deferred candidate keeps the robot base height at its deferral; when the robot base moves
more than ``level_guard_m`` from it (stairs, before the map switches level) settle starts at once, and
settle only targets candidates deferred on the robot's current map level (the other ones stay deferred).
Without the key every decision is the one of the unguarded policy.

Full-match rank (``find.full_rank: true``, optional, needs ``attr``): in the search phase a full match
stops at once even when other candidates are deferred, so with a common anchor ("near a table") the
first instance that matches wins (dev160 28/11: 17 search-phase full-match stops had a deferred
competitor, 8 of them at a wrong instance). With the key, the full match is ranked with the deferred
candidates by the settle rank (relations + weight * z(similarity)); when a deferred candidate ranks first
the full match is deferred too and the robot goes to that candidate, which may stop at k < n. Once per
episode, so it cannot oscillate; the deferred full match stays in the settle pool. Without the key every
decision is the one of the policy without it.

Instruction noun (``find.noun_attr: {texts, prompt}``, optional, needs ``attr``): when the spec has no attribute text
and the episode carries the noun its instruction names (LangMap: "Find the *armchair* in the Hall" for category
chair), ``prompt.format(noun)`` is the text the attribute scorer ranks with, so it only breaks settle ties: candidates
of one room tier and P(scope) (the in_room rank comes first) are ordered by crop similarity to the noun instead of
distance alone (L3 03/12: nsadj dev40 TEEsavR23oF/room_10 settled on a desk chair 3 m from the goal armchair of the
same room). The noun is part of the instruction the agent is given, like the room name. Without the key every decision
is the one of the policy without it.

Text-guided exploration (``find.explore_text: a``, optional, needs ``attr``): the value map of B3 v5 scores
each view by its similarity to the category prompt; with the key, a view scores
(1 - a) * sim(category prompt) + a * sim(instance text), the instance text embedding being the one of the
attribute scorer. Aimed at the dev160 wrong-instance stops where the goal was never a candidate (32/61 for
v1). Changes every episode with an instance text (no gated subset). Without the key, the B3 v5 value.

Anchor-guided exploration (``find.anchor_explore: {bonus_m, radius_m, sigma_m}``, optional): the frontier
score of B3 (path cost - value map term - context bonus) also subtracts
    bonus_m * mean over the spec's relations of max_{anchor a of the relation} exp(-d(f, a) / sigma_m)
over the anchors seen on the robot's floor (context objects within the level, goal-category candidates) with
d(f, a) <= radius_m, d the floor-plan distance from the frontier to the anchor's box. The mean over relations
favours places where several different anchors of the text were seen (the 29/11 offline study on v2g
dev160: a single common anchor is near the goal for ~6 % of the anchor objects seen, so a max over
anchors would chase distractors). Aimed at the wrong-instance stops where the goal was never a candidate.
Changes every episode with relations once an anchor is seen (no gated subset); without the key, or for
a spec with no relation, every decision is the one of the policy without it.

The spec comes from ``episode.target_spec`` when the episode carries one; else, with ``find.parse``
set, from the episode text (skill/text_parse.py); else it is the episode's object category.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

import numpy as np

from ..paper.b3.policy import PaperB3Config, PaperB3Policy, crop_box
from ..paper.b3.policy import make_policy_factory as _b3_factory
from . import predicates
from .profile import profile_for
from .scene_objects import ContextObjects, SceneView
from .spec import FindResult, RoomScope, TargetSpec
from .text_parse import parse_instance

FIND_KEYS = {'parse', 'near_m', 'settle_step', 'attr', 'level_guard_m', 'full_rank', 'explore_text', 'anchor_explore',
             'scope', 'noun_attr'}
NOUN_ATTR_KEYS = {'texts', 'prompt'}
SCOPE_KEYS = {'source', 'radius_m', 'kb', 'taxonomy', 'alias', 'segment_every', 'depth_stride'}
SCOPE_OPTIONAL = {'seg', 'dw', 'self_label', 'hall_rule', 'explore', 'maj_label', 'ns', 'room_pull', 'stay'}
ROOM_PULL_KEYS = {'weight_m', 'adj_mix'}
NS_KEYS = {'beta', 'k', 'half_fov_deg', 'max_m', 'tau'}               # seg: RoomSegConfig overrides (L3 S1: {"high_min_bins": 3}); absent = V0
                                             # dw: in_room distance weights [d_full, d_zero] m (L3 DW); absent = flat
                                             # self_label / hall_rule: bool, L3 SL / HX (journal 01/12); absent = off
                                             # explore: L3 H3 room-directed exploration (l3/room_explore.py); absent = off
                                             # maj_label: bool, L3 T0.2 (candidates named by their majority label); absent = off
                                             # ns: L3 NS view room evidence {beta, k, half_fov_deg, max_m, tau}; absent = off
                                             # room_pull: L3 RoomAdj frontier pull {weight_m, adj_mix} (needs ns); absent = off
                                             # stay: L3 Stay {bonus_m} (needs ns): search the current room when NS says A, leave on R
ATTR_KEYS = {'texts', 'weight'}
ANCHOR_EXPLORE_KEYS = {'bonus_m', 'radius_m', 'sigma_m'}
REPO = Path(__file__).resolve().parents[4]


def text_sha(text: str) -> str:
    """Key of an instance text in the exported file (same as export_instance_texts.py)."""
    return hashlib.sha256(text.strip().encode('utf-8')).hexdigest()


@lru_cache(maxsize=4)
def load_texts(path: str) -> Dict[str, np.ndarray]:
    """sha256(text) -> unit text embedding, from an export_instance_texts.py file."""
    p = Path(path) if Path(path).is_absolute() else REPO / path
    z = np.load(p, allow_pickle=False)
    meta = json.loads(str(z['meta']))
    if meta.get('prefix') != '' or not meta.get('normalized'):
        raise ValueError('%s: unexpected text encoding %s' % (p, meta))
    return {str(k): v.astype(np.float32) for k, v in zip(z['sha'], z['emb'])}
PARSERS = (None, 'iin_text')
PARTIAL = 'predicate_partial:'
ROOM_REJECT = 'predicate_reject:in_room'


@dataclass(frozen=True)
class FindConfig(PaperB3Config):
    find: Optional[dict] = None            # {parse: null|'iin_text', near_m, settle_step, attr: {texts, weight}}

    def __post_init__(self):
        super().__post_init__()
        f = self.find
        if f is None:
            return
        if set(f) - FIND_KEYS:
            raise ValueError('unknown find keys %s' % sorted(set(f) - FIND_KEYS))
        if f.get('parse') not in PARSERS:
            raise ValueError('find.parse must be one of %s' % (PARSERS,))
        if not 0 < float(f.get('near_m', 0.5)) <= 5.0 or int(f.get('settle_step', 300)) < 0:
            raise ValueError('find needs near_m in (0, 5] and settle_step >= 0')
        attr = f.get('attr')
        if attr is not None:
            if set(attr) != ATTR_KEYS or not 0 < float(attr['weight']) <= 10:
                raise ValueError('find.attr needs exactly %s with weight in (0, 10]' % sorted(ATTR_KEYS))
            if not self.semantic:
                raise ValueError('find.attr uses the semantic (SigLIP) model: give a semantic block')
        guard = f.get('level_guard_m')
        if guard is not None and not 0 < float(guard) <= 2.0:
            raise ValueError('find.level_guard_m must be in (0, 2]')
        na = f.get('noun_attr')
        if na is not None:
            if not isinstance(na, dict) or set(na) != NOUN_ATTR_KEYS or '{}' not in str(na['prompt']):
                raise ValueError('find.noun_attr needs exactly %s, prompt with {}' % sorted(NOUN_ATTR_KEYS))
            if attr is None:
                raise ValueError('find.noun_attr ranks with the attribute weight: give find.attr')
        if f.get('full_rank') not in (None, True, False):
            raise ValueError('find.full_rank must be a boolean')
        if f.get('full_rank') and attr is None:
            raise ValueError('find.full_rank ranks by the attribute: give find.attr')
        mix = f.get('explore_text')
        if mix is not None and (attr is None or not 0 < float(mix) <= 1.0):
            raise ValueError('find.explore_text needs find.attr and a weight in (0, 1]')
        ae = f.get('anchor_explore')
        if ae is not None:
            if not isinstance(ae, dict) or set(ae) != ANCHOR_EXPLORE_KEYS \
                    or not all(0 < float(ae[k]) <= 20 for k in ANCHOR_EXPLORE_KEYS):
                raise ValueError('find.anchor_explore needs exactly %s, each in (0, 20]' % sorted(ANCHOR_EXPLORE_KEYS))
            if not self.semantic:
                raise ValueError('find.anchor_explore adds to the B3 frontier score: give a semantic block')
        sc = f.get('scope')
        if sc is not None:
            if not isinstance(sc, dict) or not SCOPE_KEYS <= set(sc) <= SCOPE_KEYS | SCOPE_OPTIONAL:
                raise ValueError('find.scope needs exactly %s (optional %s)' % (sorted(SCOPE_KEYS), sorted(SCOPE_OPTIONAL)))
            if 'seg' in sc:
                import dataclasses
                from ..paper.b4.rooms import RoomSegConfig
                names = {f.name for f in dataclasses.fields(RoomSegConfig)}
                if not isinstance(sc['seg'], dict) or not set(sc['seg']) <= names:
                    raise ValueError('find.scope.seg keys must be RoomSegConfig fields')
            if 'dw' in sc:
                dw = sc['dw']
                if (not isinstance(dw, list) or len(dw) != 2
                        or not 0 <= float(dw[0]) < float(dw[1]) <= float(sc['radius_m'])):
                    raise ValueError('find.scope.dw must be [d_full, d_zero] with 0 <= d_full < d_zero <= radius_m')
            for k in ('self_label', 'hall_rule', 'maj_label'):
                if k in sc and not isinstance(sc[k], bool):
                    raise ValueError('find.scope.%s must be true or false' % k)
            if 'ns' in sc:
                ns = sc['ns']
                if (not isinstance(ns, dict) or set(ns) != NS_KEYS or not 0 < float(ns['beta']) <= 2
                        or int(ns['k']) < 1 or not 0 < float(ns['half_fov_deg']) <= 90 or not 0 < float(ns['max_m']) <= 10
                        or not 0 < float(ns['tau']) <= 1000):
                    raise ValueError('find.scope.ns needs exactly %s: beta in (0, 2], k >= 1, half_fov_deg in (0, 90], '
                                     'max_m in (0, 10], tau in (0, 1000]' % sorted(NS_KEYS))
            if 'room_pull' in sc:
                rp = sc['room_pull']
                if 'ns' not in sc:
                    raise ValueError('find.scope.room_pull uses the NS view room probabilities: give find.scope.ns')
                if (not isinstance(rp, dict) or set(rp) != ROOM_PULL_KEYS or not 0 < float(rp['weight_m']) <= 20
                        or not 0 <= float(rp['adj_mix']) <= 1):
                    raise ValueError('find.scope.room_pull needs exactly %s: weight_m in (0, 20], adj_mix in [0, 1]'
                                     % sorted(ROOM_PULL_KEYS))
            if 'stay' in sc:
                st = sc['stay']
                if 'ns' not in sc or not isinstance(st, dict) or set(st) != {'bonus_m'} or not 0 < float(st['bonus_m']) <= 20:
                    raise ValueError('find.scope.stay needs find.scope.ns and exactly {bonus_m} in (0, 20]')
            if 'explore' in sc:
                from ..l3.room_explore import check_explore_cfg
                check_explore_cfg(sc['explore'])
            if sc['source'] != 'episode_room':
                raise ValueError("find.scope.source must be 'episode_room'")
            if not 0 < float(sc['radius_m']) <= 10 or int(sc['segment_every']) < 1 or int(sc['depth_stride']) < 1:
                raise ValueError('find.scope needs radius_m in (0, 10], segment_every >= 1, depth_stride >= 1')
            if not self.semantic:
                raise ValueError('find.scope segments rooms on the semantic views: give a semantic block')


class FindPolicy(PaperB3Policy):
    name = 'paper_find'

    def _find_cfg(self) -> dict:
        return getattr(getattr(self, 'cfg', None), 'find', None) or {}

    def own_labels(self, category: str) -> set:
        """Detector labels the memory counts as ``category`` (never an anchor of it)."""
        own = set(self.categories.labels.get(category, [category]))
        own |= {l for l, s in (self.cfg.target_labels or {}).items() if s['goal'] == category}
        return own

    def _spec_for(self, episode) -> TargetSpec:
        spec = getattr(episode, 'target_spec', None)
        f = self._find_cfg()
        if spec is None and f.get('parse') == 'iin_text' and hasattr(episode, 'extrinsic'):
            spec = parse_instance(episode.object_category, episode.intrinsic, episode.extrinsic,
                                  self.own_labels(episode.object_category), near_m=float(f.get('near_m', 0.5)))
        spec = spec or TargetSpec(category=episode.object_category)
        self.scope_dropped = None
        sc = f.get('scope')
        if sc is not None and spec.scope is None and getattr(episode, 'room_name', None):
            from ..l3.room_scope import room_types
            types = room_types(episode.room_name)
            if types:
                spec = replace(spec, scope=RoomScope(tuple(sorted(types)), episode.room_name))
            else:
                self.scope_dropped = episode.room_name            # a room outside the v3 types: plain search
        return spec

    def _room_classifier(self):
        sc = self._find_cfg()['scope']
        key = (sc['kb'], sc['taxonomy'], sc['alias'])
        cache = FindPolicy.__dict__.get('_clf_cache') or {}
        if key not in cache:
            from ..l3.room_type_v3 import RoomTypeV3
            cache[key] = RoomTypeV3.load(*(p if Path(p).is_absolute() else REPO / p for p in key))
            FindPolicy._clf_cache = cache
        return cache[key]

    def reset(self, episode) -> None:
        self._noun = str(getattr(episode, 'instruction_noun', '') or '').strip()   # instruction noun (noun_attr)
        self.noun_text = None
        spec = self._spec_for(episode)
        if spec.category != episode.object_category:
            raise ValueError('target spec category %r differs from the episode category %r'
                             % (spec.category, episode.object_category))
        super().reset(episode)
        self.spec = spec
        self.profile = profile_for(spec.category, self.cfg, self.rule, self.categories)
        self.preds = [predicates.build(r) for r in spec.relations]
        self.rooms, self.in_room, self._room_views, self._room_fallback_cid = None, None, 0, None
        self.room_explore, self._room_prompts, self._room_mix = None, [], 0.0
        self.view_rooms = None
        self._rp = None
        from collections import Counter as _Counter
        self._stay_stats = _Counter()
        self.room_events = []
        if spec.scope is not None:
            from ..l3.in_room import InRoomPredicate
            from ..paper.b4.rooms import IncrementalRooms, RoomSegConfig
            if self.cfg.semantic is None:
                raise ValueError('a room scope needs the semantic (SigLIP) views of the find config')
            seg = {k: tuple(v) if isinstance(v, list) else v
                   for k, v in (self._find_cfg()['scope'].get('seg') or {}).items()}
            self.rooms = IncrementalRooms(RoomSegConfig(**seg))
            dw = self._find_cfg()['scope'].get('dw')
            ns = self._find_cfg()['scope'].get('ns')
            if ns is not None:
                from ..l3.in_room import ViewRooms
                kbj = json.loads(self._abs_path(self._find_cfg()['scope']['kb']).read_text())
                self.view_rooms = ViewRooms(int(ns['k']), float(ns['half_fov_deg']), float(ns['max_m']))
                self._ns_types = list(self._room_classifier().types)
                self._ns_prompts = [kbj['room_prompts'][t] for t in self._ns_types]
                self._ns_tau = float(ns['tau'])
                rp = self._find_cfg()['scope'].get('room_pull')
                if rp is not None:                     # L3 RoomAdj: value map of P(view shows / leads to a scope room)
                    from ..paper.b3.value_map import ValueMap
                    types = self._ns_types
                    A = np.array([[float(kbj['adjacency'][x][y]) for y in types] for x in types])
                    A = A / A.sum(axis=1, keepdims=True)
                    idx = [types.index(t) for t in spec.scope.types]
                    self._rp = dict(weight=float(rp['weight_m']), mix=float(rp['adj_mix']), idx=idx, adj_T=A[:, idx].sum(axis=1),
                                    vmap=None, choices=0, flat=0, changed=0)
            self.in_room = InRoomPredicate(spec.scope, self._room_classifier(),
                                           float(self._find_cfg()['scope']['radius_m']),
                                           dw=None if dw is None else (float(dw[0]), float(dw[1])),
                                           self_label=(self.categories.labels.get(spec.category, [spec.category])[0]
                                                       if self._find_cfg()['scope'].get('self_label') else None),
                                           hall_rule=bool(self._find_cfg()['scope'].get('hall_rule')),
                                           views=self.view_rooms, ns_beta=0.0 if ns is None else float(ns['beta']))
            self.preds.append(self.in_room)
            ex = self._find_cfg()['scope'].get('explore')
            if ex is not None:
                from ..l3.room_explore import RoomExplore
                kb = json.loads(self._abs_path(self._find_cfg()['scope']['kb']).read_text())
                self.room_explore = RoomExplore(spec.scope.types, self._room_classifier(), kb['adjacency'],
                                                weight_m=float(ex['weight_m']), unknown_k=float(ex['unknown_k']),
                                                unknown_radius_m=float(ex['unknown_radius_m']))
                self._room_prompts, self._room_mix = [kb['room_prompts'][t] for t in spec.scope.types], float(ex['prompt_mix'])
        self.context = ContextObjects()
        self.pred_events, self.vetoed = [], []
        self.settle_step = int(self._find_cfg().get('settle_step', 300))
        self.settling = None                       # step the settle phase began
        self.attr_text, self.attr_events, self._attr_cache = self._attr_text(spec), [], {}
        self.explore_text_views = 0
        self._settle_cid = None                    # the candidate settle chose (its rank may beat a higher k)
        guard = self._find_cfg().get('level_guard_m')
        self.level_guard = None if guard is None else float(guard)
        self._z, self._defer_z = None, {}          # robot base height now / at each candidate's deferral
        self.full_rank = bool(self._find_cfg().get('full_rank', False))
        self._doubted, self._prefer_cid = set(), None   # full matches deferred by rank / the candidate chosen over them
        self.anchor_explore = self._find_cfg().get('anchor_explore')
        self.ae = dict(choices=0, active=0, changed=0)   # frontier choices / with an anchor bonus / moved by it

    def act(self, ctx):
        self._z = float(ctx.obs.z_m)
        return super().act(ctx)

    def _perceive(self, obs) -> None:
        if self.rooms is None:
            return super()._perceive(obs)
        before = self._sem_view
        super()._perceive(obs)
        if self._sem_view == before:                  # no new view: same rule as the B4 graph
            return
        sc, o = self._find_cfg()['scope'], obs.observation
        k = int(sc['depth_stride'])
        self.rooms.add_depth(np.asarray(o.depth_m)[::k, ::k], np.asarray(o.valid_depth)[::k, ::k], o.K,
                             o.T_world_camera, float(obs.z_m), k, 0, 0)
        self._room_views += 1
        if self._room_views % int(sc['segment_every']) == 0:
            self.rooms.segment()
        if self.view_rooms is not None and getattr(self, '_last_feat', None) is not None:      # L3 NS: view room evidence
            sims = np.asarray(self.clip.scores(self._last_feat, self._ns_prompts), np.float64)[0] * self._ns_tau
            e = np.exp(sims - sims.max()); e /= e.sum()
            T = np.asarray(o.T_world_camera, np.float64)
            self.view_rooms.add((T[0, 3], T[1, 3]), math.atan2(T[1, 2], T[0, 2]), dict(zip(self._ns_types, e.tolist())))
            if self._rp is not None:
                if self._rp['vmap'] is None:
                    from ..paper.b3.value_map import ValueMap
                    self._rp['vmap'] = ValueMap(self._hfov(obs))
                pin = float(e[self._rp['idx']].sum())
                val = pin + self._rp['mix'] * float(e @ self._rp['adj_T']) * (1.0 - pin)
                self._rp['vmap'].update(self.nav.map, self.nav.robot_xy, self.nav.yaw, val)

    def _attr_text(self, spec: TargetSpec):
        attr = self._find_cfg().get('attr')
        if attr is None:
            return None
        na = self._find_cfg().get('noun_attr')
        if not spec.attributes and na is not None and getattr(self, '_noun', ''):
            text = str(na['prompt']).format(self._noun)
            emb = load_texts(str(na['texts'])).get(text_sha(text))
            if emb is None:
                raise ValueError('noun text not in %s: %r' % (na['texts'], text))
            self.noun_text = text
            return emb
        if not spec.attributes:
            return None
        texts = load_texts(str(attr['texts']))
        emb = texts.get(text_sha(spec.attributes[0]))
        if emb is None:
            raise ValueError('instance text not in %s: %r' % (attr['texts'], spec.attributes[0][:80]))
        return emb

    def _view_score(self, feat) -> float:
        val = super()._view_score(feat)
        mix = self._find_cfg().get('explore_text')
        if mix is not None and self.attr_text is not None:
            text = float(np.asarray(feat)[0] @ self.attr_text)
            self.explore_text_views += 1
            val = (1.0 - float(mix)) * val + float(mix) * text
        if getattr(self, 'room_explore', None) is not None and self._room_mix > 0:      # L3 H3 neural term
            room = float(np.max(self.clip.scores(feat, self._room_prompts)[0]))
            val = (1.0 - self._room_mix) * val + self._room_mix * room
        return val

    @staticmethod
    def _abs_path(p) -> Path:
        return Path(p) if Path(p).is_absolute() else REPO / p

    # ---------------------------------------------------------------- anchor-guided exploration
    def _frontier_scores(self, frontiers):
        score, costs = super()._frontier_scores(frontiers)
        if self.anchor_explore is not None and self.preds:
            bonus = self._anchor_bonus(frontiers)
            self.ae['choices'] += 1
            if bonus.any():
                self.ae['active'] += 1
                self.ae['changed'] += int(int(np.argmin(score - bonus)) != int(np.argmin(score)))
            score = score - bonus
        if getattr(self, 'room_explore', None) is not None:                             # L3 H3 symbolic term
            m = self.nav.map
            rb, _trace = self.room_explore.bonus(frontiers, self.rooms, self.scene, m.level.explored, m.res)
            if rb.any():
                self.room_explore.stats['changed'] += int(int(np.argmin(score - rb)) != int(np.argmin(score)))
                score = score - rb
        st = (self._find_cfg().get('scope') or {}).get('stay') if getattr(self, 'in_room', None) is not None else None
        if st is not None and self.view_rooms is not None:                                 # L3 Stay (HOZ / BRM)
            from ..l3.in_room import current_room_decision, room_of
            dec, cur = current_room_decision(self.rooms, self.scene, self._room_classifier(), self.view_rooms,
                                             self.spec.scope.types, self.nav.robot_xy)
            self._stay_stats[dec or 'none'] += 1
            if dec in ('A', 'R') and cur:
                rid_f = np.array([room_of(self.rooms, f.xy, 1.0) for f in frontiers])
                b = float(st['bonus_m']) * ((rid_f == cur) if dec == 'A' else (rid_f != cur))
                if b.any():
                    self._stay_stats['changed'] += int(int(np.argmin(score - b)) != int(np.argmin(score)))
                    score = score - b
        rp = getattr(self, '_rp', None)
        if rp is not None and rp['vmap'] is not None:                                      # L3 RoomAdj pull
            m, sem = self.nav.map, self.cfg.semantic
            vals = [rp['vmap'].at(m, f.cell, int(sem['window_cells'])) for f in frontiers]
            known = [v for v in vals if v is not None]
            rp['choices'] += 1
            if len(known) >= 2 and max(known) - min(known) >= float(sem['min_spread']):
                lo, hi = min(known), max(known)
                rel = np.array([0.0 if v is None else (v - lo) / (hi - lo) for v in vals])
                pull = rp['weight'] * rel
                rp['changed'] += int(int(np.argmin(score - pull)) != int(np.argmin(score)))
                score = score - pull
            else:
                rp['flat'] += 1
        return score, costs

    def _anchor_boxes(self):
        """Per relation, the floor-plan boxes of its anchors seen on the robot's current floor."""
        z, level = self.nav.map.level.z_m, float(self.nav.map.level_change)
        out = []
        for pred in self.preds:
            boxes = []
            for obj in self.scene.objects(pred.labels):
                if obj.oid.startswith('c') and abs(self.context.objects[int(obj.oid[1:])].floor_z_m - z) > level:
                    continue
                boxes.append(obj.box_xy)
            out.append(boxes)
        return out

    def _anchor_bonus(self, frontiers) -> np.ndarray:
        ae = self.anchor_explore
        radius, sigma, scale = float(ae['radius_m']), float(ae['sigma_m']), float(ae['bonus_m'])
        per_rel = self._anchor_boxes()
        bonus = np.zeros(len(frontiers))
        if not any(per_rel):
            return bonus
        for j, f in enumerate(frontiers):
            x, y = float(f.xy[0]), float(f.xy[1])
            total = 0.0
            for boxes in per_rel:
                best = 0.0
                for x0, y0, x1, y1 in boxes:
                    d = math.hypot(max(0.0, x0 - x, x - x1), max(0.0, y0 - y, y - y1))
                    if d <= radius:
                        best = max(best, math.exp(-d / sigma))
                total += best
            bonus[j] = scale * total / len(per_rel)
        return bonus

    def _wants_crop(self, goal: str) -> bool:
        return (getattr(self, 'attr_text', None) is not None and goal == self.target) or super()._wants_crop(goal)

    def _make_crop(self, rgb, bbox, mask_shape):
        if self.cfg.clip_verify is None and self.vlm is None:
            return crop_box(rgb, bbox, mask_shape, 0.15)         # attribute crops without clip_verify
        return super()._make_crop(rgb, bbox, mask_shape)

    def _attr(self, cand) -> Optional[float]:
        """Similarity of the candidate's best crop to the instance text; None without a usable crop."""
        if self.attr_text is None:
            return None
        crop = self._best_crop(cand)
        if crop is None or min(crop[2].shape[:2]) < 8:
            return None
        key = (cand.cid, crop[0], crop[1])
        if key not in self._attr_cache:
            feat = np.asarray(self.clip.embed([crop[2]]))[0]
            self._attr_cache[key] = float(feat @ self.attr_text)
            self.attr_events.append(dict(step=self.step, cid=cand.cid, frame=crop[0], sim=round(self._attr_cache[key], 4)))
        return self._attr_cache[key]

    def _ranked(self, pool):
        """[(rank score, relations satisfied, similarity, cand)] best first, nearest among ties."""
        rel = [self._score(c) for c in pool]
        sims = [self._attr(c) for c in pool]
        have = [s for s in sims if s is not None]
        w = float((self._find_cfg().get('attr') or {}).get('weight', 0.0))
        mu, sd = (float(np.mean(have)), float(np.std(have))) if len(have) >= 2 else (0.0, 0.0)
        z = [0.0 if s is None or sd < 1e-6 else (s - mu) / sd for s in sims]
        rows = [(k + w * zz, k, s, c) for k, s, zz, c in zip(rel, sims, z, pool)]
        if getattr(self, 'in_room', None) is not None:     # L3b: accepted room > pending (by P) > the rest
            cls = {predicates.ACCEPT: 2, predicates.PENDING: 1, predicates.REJECT: 0}
            room = {}
            for c in pool:
                v = self.in_room.check('g%d' % c.cid, c.points[:, :2], self.scene)
                room[c.cid] = (cls[v.answer], self.in_room.p_scope(v))
            return sorted(rows, key=lambda r: (-room[r[3].cid][0], -room[r[3].cid][1], -r[0],
                                               math.dist(r[3].centroid_xy, self.nav.robot_xy)))
        return sorted(rows, key=lambda r: (-r[0], math.dist(r[3].centroid_xy, self.nav.robot_xy)))

    @property
    def scene(self) -> SceneView:
        if getattr(self, 'rooms', None) is None:
            return SceneView(self.memory, self.context, self.categories.goal_category)
        from ..l3.in_room import RoomSceneView
        floor = self._z if getattr(self, '_z', None) is not None else 0.0
        return RoomSceneView(self.memory, self.context, self.categories.goal_category, rooms=self.rooms,
                             floor_z_m=floor, label_of=lambda cat: self.categories.labels.get(cat, [cat])[0],
                             maj_label=bool((self._find_cfg().get('scope') or {}).get('maj_label')))

    def _on_other_detection(self, frame_index, label, score, points_world, floor_z_m) -> None:
        super()._on_other_detection(frame_index, label, score, points_world, floor_z_m)
        self.context.add(frame_index, label, score, points_world, floor_z_m)

    # ---------------------------------------------------------------- scoring
    def _score(self, cand, *, log: bool = False) -> int:
        oid, points, k = 'g%d' % cand.cid, cand.points[:, :2], 0
        for pred in self.preds:
            v = pred.check(oid, points, self.scene)
            k += v.answer == predicates.ACCEPT
            if log:
                self.pred_events.append(dict(step=self.step, cid=cand.cid, predicate=pred.name, answer=v.answer,
                                             **v.detail))
        return k

    def _deferred(self):
        return [c for c in self.memory.candidates.values() if (c.rejected or '').startswith(PARTIAL)]

    def _best_known(self) -> int:
        return max((self._score(c) for c in self._deferred()), default=0)

    # ---------------------------------------------------------------- STOP rule
    def _stop_veto(self, cand) -> Optional[str]:
        veto = super()._stop_veto(cand)
        if veto is None and getattr(self, 'in_room', None) is not None:
            if cand.cid == self._room_fallback_cid:     # last resort: only room-rejected candidates were left
                return None
            v = self.in_room.check('g%d' % cand.cid, cand.points[:, :2], self.scene)
            if v.answer == predicates.REJECT:
                self.pred_events.append(dict(step=self.step, cid=cand.cid, predicate=self.in_room.name,
                                             answer=v.answer, **v.detail))
                self.vetoed.append(('g%d' % cand.cid, ROOM_REJECT))
                return ROOM_REJECT
        if veto is None and self.preds:
            k, n = self._score(cand, log=True), len(self.preds)
            settled = (self.settling is not None and (cand.cid == self._settle_cid or k >= self._best_known())) \
                or cand.cid == self._prefer_cid
            if k < n and not settled:
                veto = '%s%d/%d' % (PARTIAL, k, n)
                self._defer_z.setdefault(cand.cid, self._z)
            elif k == n and not settled and self._rank_doubt(cand):
                veto = '%s%d/%d' % (PARTIAL, k, n)
                self._defer_z.setdefault(cand.cid, self._z)
        if veto is not None:
            self.vetoed.append(('g%d' % cand.cid, veto))
        return veto

    def _rank_doubt(self, cand) -> bool:
        """Full-match rank: True when a deferred candidate (this map level) ranks above the full match."""
        if not self.full_rank or self.settling is not None or self._doubted:
            return False
        pool = self._level_pool([c for c in self._deferred() if c.cid != cand.cid])
        if not pool:
            return False
        ranked = self._ranked(pool + [cand])
        rank, k, sim, top = ranked[0]
        mine = next(r for r in ranked if r[3] is cand)
        self.pred_events.append(dict(step=self.step, cid=cand.cid, kind='full_rank', top=top.cid, pool=len(pool),
                                     rank=round(mine[0], 4), sim=None if mine[2] is None else round(mine[2], 4),
                                     top_rank=round(rank, 4), top_score=k, top_sim=None if sim is None else round(sim, 4)))
        if top is cand:
            return False
        self._doubted.add(cand.cid)
        self._prefer_cid = top.cid
        return True

    def _level_pool(self, pool):
        if self.level_guard is None:
            return pool
        m = self.nav.map
        return [c for c in pool if abs(self._defer_z.get(c.cid, m.level.z_m) - m.level.z_m) <= m.level_change]

    def _act_explore(self):
        if self.preds and self._review():
            return None                                  # now APPROACH: B0 acts again within this step
        return super()._act_explore()

    def _review(self) -> bool:
        """Re-score deferred candidates (anchors seen since may complete them); settle on time.
        True when the state changed."""
        n = len(self.preds)
        if getattr(self, 'in_room', None) is not None:
            for cand in [c for c in self.memory.candidates.values() if c.rejected == ROOM_REJECT]:
                v = self.in_room.check('g%d' % cand.cid, cand.points[:, :2], self.scene)
                if v.answer != predicates.REJECT:
                    self.pred_events.append(dict(step=self.step, cid=cand.cid, kind='unreject', after=v.answer,
                                                 room=v.detail.get('room'), P=v.detail.get('P')))
                    cand.rejected = PARTIAL + 'in_room'
                    self._defer_z.setdefault(cand.cid, self._z)
        for cand in self._deferred():
            if cand.cid not in self._doubted and self._score(cand) == n:
                self.pred_events.append(dict(step=self.step, cid=cand.cid, kind='revive', before=cand.rejected,
                                             after='full'))
                cand.rejected = None
        if self.settling is None and self.step >= self.settle_step and self._deferred():
            self._settle('settle_step')
        if self.settling is None and self.level_guard is not None and any(
                abs(self._z - self._defer_z.get(c.cid, self._z)) > self.level_guard for c in self._deferred()):
            self._settle('level_change')
        if self._prefer_cid is not None and self.settling is None and not self.memory.confirmed_for(self.target):
            best = self.memory.candidates.get(self._prefer_cid)
            if best is not None and (best.rejected or '').startswith(PARTIAL):
                best.rejected = None
                self._target_cid, self._fallback = best.cid, False
                self._to('APPROACH', 'full_rank')
                return True
        return self.settling is not None and not self.memory.confirmed_for(self.target) and self._settle_next()

    def _settle(self, why: str) -> None:
        self.settling = self.step
        self.pred_events.append(dict(step=self.step, kind='settle', why=why, deferred=len(self._deferred())))

    def _settle_next(self) -> bool:
        """Approach the best-ranked deferred candidate (relations + attribute z, nearest among ties)."""
        pool = self._level_pool(self._deferred())
        if not pool:
            return False
        ranked = self._ranked(pool)
        rank, k, sim, best = ranked[0]
        self.pred_events.append(dict(step=self.step, cid=best.cid, kind='settle_target', score=k, rank=round(rank, 4),
                                     sim=None if sim is None else round(sim, 4), pool=len(pool), before=best.rejected))
        best.rejected = None
        self._settle_cid = best.cid
        self._target_cid, self._fallback = best.cid, False
        self._to('APPROACH', 'settle')
        return True

    def _exhausted_hook(self) -> bool:
        if self.preds and self._deferred():
            if self.settling is None:
                self._settle('exhausted')
            if self._settle_next():
                return True
        if getattr(self, 'in_room', None) is not None and self._room_fallback():
            return True
        return super()._exhausted_hook()

    def _room_fallback(self) -> bool:
        """Frontiers exhausted and only room-rejected candidates of this map level remain: stop at the one whose room
        is most likely of the scope types (the user's choice 30/11: stopping beats no STOP)."""
        pool = self._level_pool([c for c in self.memory.candidates.values()
                                 if c.rejected == ROOM_REJECT and c.views.get(self.target)])
        if not pool or self._room_fallback_cid is not None:
            return False
        scored = [(self.in_room.p_scope(self.in_room.check('g%d' % c.cid, c.points[:, :2], self.scene)),
                   -math.dist(c.centroid_xy, self.nav.robot_xy), c) for c in pool]
        p, _, best = max(scored, key=lambda r: (r[0], r[1]))
        self.pred_events.append(dict(step=self.step, cid=best.cid, kind='room_fallback', P=round(p, 3), pool=len(pool)))
        best.rejected = None
        self._room_fallback_cid = best.cid
        self._target_cid, self._fallback = best.cid, not self.memory.confirmed(best, self.target)
        self._to('APPROACH', 'room_fallback')
        return True

    # ---------------------------------------------------------------- record
    def result(self) -> FindResult:
        stop = self.stop_record or {}
        note = stop.get('note')
        if note in ('confirmed_target', 'fallback_target'):
            status, oid = 'found', 'g%d' % stop['cid']
        elif note == 'frontiers_exhausted':
            status, oid = 'exhausted', None
        else:
            status, oid = 'budget', None
        return FindResult(status=status, object_id=oid, fallback=note == 'fallback_target', steps=self.step,
                          rejected=tuple(self.vetoed))

    def end_episode(self) -> dict:
        rec = super().end_episode()
        rec['find'] = dict(anchor_explore=self.anchor_explore, anchor_explore_counts=dict(self.ae),
                           explore_text=self._find_cfg().get('explore_text'),
                           explore_text_views=self.explore_text_views, level_guard_m=self.level_guard,
                           full_rank=self.full_rank, doubted=sorted(self._doubted), noun_text=self.noun_text,
                           prefer='g%d' % self._prefer_cid if self._prefer_cid is not None else None,
                           defer_z={'g%d' % k: None if v is None else round(v, 3) for k, v in self._defer_z.items()},
                           spec=self.spec.to_dict(), profile=self.profile.to_dict(), result=self.result().to_dict(),
                           predicates=self.pred_events, settle_step=self.settle_step, settling=self.settling,
                           context_objects=self.context.summary(), attr=self.attr_events)
        if getattr(self, 'in_room', None) is not None or getattr(self, 'scope_dropped', None):
            rec['find']['in_room'] = dict(scope_dropped=self.scope_dropped,
                                          radius_m=None if self.in_room is None else self.in_room.radius_m,
                                          room_fallback='g%d' % self._room_fallback_cid if self._room_fallback_cid else None,
                                          rooms=None if self.rooms is None else self.rooms.summary(),
                                          room_views=self._room_views,
                                          explore=None if self.room_explore is None else dict(self.room_explore.stats),
                                          room_pull=None if self._rp is None else {k: self._rp[k] for k in ('choices', 'flat', 'changed')},
                                          stay=dict(self._stay_stats) or None)
        return rec


def make_policy_factory(config_path, *, evidence_dir=None, clip_factory=None):
    return _b3_factory(config_path, evidence_dir=evidence_dir, clip_factory=clip_factory,
                       config_cls=FindConfig, policy_cls=FindPolicy, name='paper_find')
