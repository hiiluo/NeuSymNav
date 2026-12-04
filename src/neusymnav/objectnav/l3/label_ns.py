"""Neuro-symbolic label posterior for goal candidates (journal L3-sequential 02/12, detector track D).

The open-vocabulary detector confuses goal classes systematically (dev, per detection: "sofa" is a chair/armchair
59 % of the time; "bed" 47 % precision; "tv" fires on pictures). The posterior combines, per memory candidate:

* **detector evidence** (symbolic): sum over the candidate's per-frame labels of log P(label | class), a fixed
  confusion table measured offline on the DEV scenes (``configs/objectnav/l3/label-confusion-v1.json``), tempered by
  n^-0.5 because the frames of one object are not independent, weighted by ``w_det``;
* **visual evidence** (neural): the mean SigLIP2 embedding of up to ``max_crops`` crops of the candidate (highest
  detector scores), cosine to the class prompts (max over a class's prompts), log-softmax with temperature ``tau``.

``decide(cand, T)`` is P(T) >= ``theta`` once the candidate has ``min_crops`` crops. Classes in ``classes`` use it in place of the detector rule (min views +
vote); a candidate without any crop keeps the detector rule. Runtime inputs only: the robot's RGB crops, the detector
output and the fixed table. No semantic ground truth.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

KEYS = {'table', 'classes', 'w_det', 'tau', 'theta', 'max_crops', 'min_crops'}
OPTIONAL = {'geometry', 'prompt_bank', 'theta_class', 'veto_fallback'}  # v2 (03/12): extra prompt embeddings, per-class theta
GEOMETRY_KEYS = {'strong', 'rules'}
# Commonsense size KB (v2, 02/12): checked only when the visual posterior is not strong. Each rule: feature -> (min, max)
# with features L / W (5-95 % spread along the floor-plane principal axes, m) and z_lo (5 % height above the floor, m).
GEOMETRY_FEATURES = {'L', 'W', 'z_lo'}
CONFUSABLE = {           # detections whose crops can decide a target class
    'bed': ('bed', 'sofa', 'chair'), 'chair': ('chair', 'sofa', 'bed'), 'sofa': ('sofa', 'chair', 'bed'),
    'tv_monitor': ('tv_monitor',), 'toilet': ('toilet',), 'plant': ('plant',),
}


def check_cfg(cfg: dict) -> None:
    if not KEYS <= set(cfg) <= KEYS | OPTIONAL:
        raise ValueError('label_ns needs %s (optional %s)' % (sorted(KEYS), sorted(OPTIONAL)))
    geo = cfg.get('geometry')
    if geo is not None:
        if set(geo) != GEOMETRY_KEYS or not 0 < float(geo['strong']) <= 1.0:
            raise ValueError('label_ns geometry needs exactly %s with 0 < strong <= 1' % sorted(GEOMETRY_KEYS))
        for cls, rules in geo['rules'].items():
            if cls not in CONFUSABLE or set(rules) - GEOMETRY_FEATURES:
                raise ValueError('label_ns geometry rules: goal class -> {L|W|z_lo: [min, max]}')
            for lo, hi in rules.values():
                if lo is not None and hi is not None and lo > hi:
                    raise ValueError('label_ns geometry rule with min > max')
    if not 0 < float(cfg['theta']) < 1 or float(cfg['tau']) <= 0 or float(cfg['w_det']) < 0 or int(cfg['max_crops']) < 1 \
            or not 1 <= int(cfg['min_crops']) <= int(cfg['max_crops']):
        raise ValueError('label_ns needs 0 < theta < 1, tau > 0, w_det >= 0, 1 <= min_crops <= max_crops')
    for cls, th in (cfg.get('theta_class') or {}).items():
        if cls not in CONFUSABLE or not 0 < float(th) < 1:
            raise ValueError('label_ns theta_class: goal class -> 0 < theta < 1')
    if not cfg['classes'] or set(cfg['classes']) - set(CONFUSABLE):
        raise ValueError('label_ns classes must be goal categories')


class LabelPosterior:
    def __init__(self, cfg: dict, text: Dict[str, np.ndarray], root: Optional[Path] = None):
        check_cfg(cfg)
        self.geometry = cfg.get('geometry')
        p = Path(cfg['table'])
        if not p.is_absolute() and root is not None:
            p = root / p
        t = json.loads(p.read_text())
        if cfg.get('prompt_bank'):                                        # extra prompts encoded offline (encode_prompts.py)
            q = Path(cfg['prompt_bank'])
            if not q.is_absolute() and root is not None:
                q = root / q
            z = np.load(q)
            text = dict(text)
            text.update({str(k): v for k, v in zip(z['texts'], z['emb'])})
        self.classes: List[str] = t['classes']
        self.labels: List[str] = t['labels']
        self.logL = np.asarray(t['log_likelihood'], np.float64)          # classes x labels
        self.bank = [np.stack([np.asarray(text[q], np.float64) for q in t['prompts'][c]]) for c in self.classes]
        self.targets = tuple(cfg['classes'])
        self.w_det, self.tau, self.theta = float(cfg['w_det']), float(cfg['tau']), float(cfg['theta'])
        self.veto_fallback = bool(cfg.get('veto_fallback', False))
        self.theta_class = {c: float(v) for c, v in (cfg.get('theta_class') or {}).items()}
        self.max_crops, self.min_crops = int(cfg['max_crops']), int(cfg['min_crops'])
        self.crops: Dict[int, List[tuple]] = {}                         # cid -> [(score, emb)]
        self.events: List[dict] = []
        self.n_embed = 0

    # ------------------------------------------------------------------ crops
    def wants(self, cid: int, score: float) -> bool:
        have = self.crops.get(cid, [])
        return len(have) < self.max_crops or score > min(s for s, _ in have)

    def add(self, cid: int, score: float, emb: np.ndarray) -> None:
        have = self.crops.setdefault(cid, [])
        have.append((float(score), np.asarray(emb, np.float64)))
        have.sort(key=lambda x: -x[0])
        del have[self.max_crops:]
        self.n_embed += 1

    def _embs(self, cand) -> List[np.ndarray]:
        out = []
        for cid in [cand.cid] + list(getattr(cand, 'merged_from', [])):
            out += [e for _, e in self.crops.get(cid, [])]
        return out

    # ------------------------------------------------------------------ posterior
    def posterior(self, cand) -> Optional[np.ndarray]:
        embs = self._embs(cand)
        if not embs:
            return None
        counts = {l: len(f) for l, f in cand.views.items() if l in self.labels}
        n = sum(counts.values())
        det = np.zeros(len(self.classes))
        for l, k in counts.items():
            det += k * self.logL[:, self.labels.index(l)]
        det /= max(1.0, np.sqrt(n))
        e = np.mean(embs, 0); e = e / np.linalg.norm(e)
        c = np.array([float((b @ e).max()) for b in self.bank]) / self.tau
        c -= c.max()
        z = self.w_det * det + c - np.log(np.exp(c).sum())
        z -= z.max(); p = np.exp(z)
        return p / p.sum()

    def geometry_ok(self, cand, target: str, floor_z: float) -> bool:
        rules = (self.geometry or {}).get('rules', {}).get(target)
        if not rules:
            return True
        g = shape(cand.points, floor_z)
        if g is None:
            return False
        for f, (lo, hi) in rules.items():
            if (lo is not None and g[f] < lo) or (hi is not None and g[f] > hi):
                return False
        return True

    def decide(self, cand, target: str, floor_z: Optional[float] = None) -> Optional[bool]:
        """True / False when the posterior decides ``target`` for this candidate, None to keep the detector rule."""
        if target not in self.targets:
            return None
        if not self._embs(cand):
            return None                       # no crop of a confusable label: the detector rule decides
        if len(self._embs(cand)) < self.min_crops:
            return False                      # like min_views: wait for more views
        p = self.posterior(cand)
        pt = float(p[self.classes.index(target)])
        if pt < self.theta_class.get(target, self.theta):
            return False
        if self.geometry is not None and pt < float(self.geometry['strong']) and floor_z is not None:
            return self.geometry_ok(cand, target, floor_z)
        return True

    def vetoed(self, cand, target: str) -> bool:
        """True when the posterior has enough crops and rejects ``target``: ``veto_fallback`` keeps such candidates out of
        the unconfirmed fallback / endgame pools (which otherwise stop at them without any confirmation)."""
        if not self.veto_fallback or target not in self.targets or len(self._embs(cand)) < self.min_crops:
            return False
        return float(self.posterior(cand)[self.classes.index(target)]) < self.theta_class.get(target, self.theta)

    def summary(self, cands, target: str) -> List[dict]:
        rows = []
        for c in cands:
            p = self.posterior(c)
            if p is None:
                continue
            rows.append(dict(cid=c.cid, crops=len(self._embs(c)), p_target=round(float(p[self.classes.index(target)]), 3),
                             top=self.classes[int(np.argmax(p))], p_top=round(float(p.max()), 3)))
        return rows


def shape(points: np.ndarray, floor_z: float) -> Optional[dict]:
    """L, W (5-95 % spread along the principal floor-plane axes) and z_lo (5 % height above the floor) of a point set."""
    p = np.asarray(points, np.float64).reshape(-1, 3)
    if len(p) < 3:
        return None
    xy = p[:, :2] - p[:, :2].mean(0)
    _, _, vt = np.linalg.svd(xy, full_matrices=False)
    proj = xy @ vt.T
    ext = np.percentile(proj, 95, axis=0) - np.percentile(proj, 5, axis=0)
    return dict(L=float(ext.max()), W=float(ext.min()), z_lo=float(np.percentile(p[:, 2] - floor_z, 5)))
