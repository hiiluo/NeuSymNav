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
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

import numpy as np

from ..paper.b3.policy import PaperB3Config, PaperB3Policy, crop_box
from ..paper.b3.policy import make_policy_factory as _b3_factory
from . import predicates
from .profile import profile_for
from .scene_objects import ContextObjects, SceneView
from .spec import FindResult, TargetSpec
from .text_parse import parse_instance

FIND_KEYS = {'parse', 'near_m', 'settle_step', 'attr', 'level_guard_m', 'full_rank', 'explore_text', 'anchor_explore'}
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
        return spec or TargetSpec(category=episode.object_category)

    def reset(self, episode) -> None:
        spec = self._spec_for(episode)
        if spec.category != episode.object_category:
            raise ValueError('target spec category %r differs from the episode category %r'
                             % (spec.category, episode.object_category))
        super().reset(episode)
        self.spec = spec
        self.profile = profile_for(spec.category, self.cfg, self.rule, self.categories)
        self.preds = [predicates.build(r) for r in spec.relations]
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

    def _attr_text(self, spec: TargetSpec):
        attr = self._find_cfg().get('attr')
        if attr is None or not spec.attributes:
            return None
        texts = load_texts(str(attr['texts']))
        emb = texts.get(text_sha(spec.attributes[0]))
        if emb is None:
            raise ValueError('instance text not in %s: %r' % (attr['texts'], spec.attributes[0][:80]))
        return emb

    def _view_score(self, feat) -> float:
        cat = super()._view_score(feat)
        mix = self._find_cfg().get('explore_text')
        if mix is None or self.attr_text is None:
            return cat
        text = float(np.asarray(feat)[0] @ self.attr_text)
        self.explore_text_views += 1
        return (1.0 - float(mix)) * cat + float(mix) * text

    # ---------------------------------------------------------------- anchor-guided exploration
    def _frontier_scores(self, frontiers):
        score, costs = super()._frontier_scores(frontiers)
        if self.anchor_explore is None or not self.preds:
            return score, costs
        bonus = self._anchor_bonus(frontiers)
        self.ae['choices'] += 1
        if bonus.any():
            self.ae['active'] += 1
            self.ae['changed'] += int(int(np.argmin(score - bonus)) != int(np.argmin(score)))
        return score - bonus, costs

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
        return sorted(rows, key=lambda r: (-r[0], math.dist(r[3].centroid_xy, self.nav.robot_xy)))

    @property
    def scene(self) -> SceneView:
        return SceneView(self.memory, self.context, self.categories.goal_category)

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
            return self._settle_next()
        return super()._exhausted_hook()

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
                           full_rank=self.full_rank, doubted=sorted(self._doubted),
                           prefer='g%d' % self._prefer_cid if self._prefer_cid is not None else None,
                           defer_z={'g%d' % k: None if v is None else round(v, 3) for k, v in self._defer_z.items()},
                           spec=self.spec.to_dict(), profile=self.profile.to_dict(), result=self.result().to_dict(),
                           predicates=self.pred_events, settle_step=self.settle_step, settling=self.settling,
                           context_objects=self.context.summary(), attr=self.attr_events)
        return rec


def make_policy_factory(config_path, *, evidence_dir=None, clip_factory=None):
    return _b3_factory(config_path, evidence_dir=evidence_dir, clip_factory=clip_factory,
                       config_cls=FindConfig, policy_cls=FindPolicy, name='paper_find')
