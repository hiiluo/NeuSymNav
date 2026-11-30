"""Category profile: every per-category setting of a B3 config, read in one place.

B3 v5 tunes several things per goal category: the confirmation rule (``b0-detection-v1``), the SigLIP
veto prompts (sofa, bed), a low detector floor (plant), extra labels (vase counts as plant) and the
context-prior weights. They live in different config blocks. This module only *reads* them: the config
stays the single source, so a profile can never disagree with the policy that runs it.

``tuned`` names the mechanisms that exist for a category only because it was tuned on DEV167; the
skill records it, so an L2+ result says which of its categories ran on hand-tuned settings. A category
outside the rule has no profile yet: choosing defaults for open-vocabulary targets is a later,
pre-registered decision (journal L2, phase 3), not something this module invents.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class CategoryProfile:
    category: str
    detector_labels: Tuple[str, ...]
    threshold: float
    min_views: int
    vote: bool
    veto_prompts: Optional[Tuple[str, ...]] = None       # target prompt first, then confusables
    low_floor: Optional[float] = None                     # detector floor of the low-confidence worker
    low_threshold: Optional[float] = None                 # confirmation threshold with that worker
    extra_labels: Dict[str, float] = field(default_factory=dict)       # raw label -> min score
    context_weights: Dict[str, float] = field(default_factory=dict)    # co-occurring label -> weight

    @property
    def tuned(self) -> Tuple[str, ...]:
        out = []
        if self.veto_prompts:
            out.append('clip_verify')
        if self.low_floor is not None:
            out.append('low_conf')
        if self.extra_labels:
            out.append('target_labels')
        if self.context_weights:
            out.append('context_prior')
        return tuple(out)

    def to_dict(self) -> dict:
        return dict(category=self.category, detector_labels=list(self.detector_labels), threshold=self.threshold,
                    min_views=self.min_views, vote=self.vote,
                    veto_prompts=None if self.veto_prompts is None else list(self.veto_prompts),
                    low_floor=self.low_floor, low_threshold=self.low_threshold,
                    extra_labels=dict(self.extra_labels), context_weights=dict(self.context_weights),
                    tuned=list(self.tuned))


def profile_for(category: str, cfg, rule: dict, categories) -> CategoryProfile:
    """The profile of ``category`` under a B3 config ``cfg``, its detection rule and goal mapping."""
    if category not in rule['categories']:
        raise KeyError('no profile for %r: it has no confirmation rule' % category)
    from ..paper.b3.policy import verify_prompts
    r = rule['categories'][category]
    veto = None
    cv = getattr(cfg, 'clip_verify', None)
    if cv is not None and category in cv['targets']:
        veto = tuple(verify_prompts(cv['targets'][category])[0])
    low_floor = low_threshold = None
    low = getattr(cfg, 'low_conf', None)
    if low is not None and category in low['targets']:
        low_floor, low_threshold = float(low['detector_confidence']), float(low['targets'][category])
    extra = {label: float(spec['min_score']) for label, spec in (cfg.target_labels or {}).items()
             if spec['goal'] == category}
    ctx = cfg.context_prior['weights'].get(category, {}) if cfg.context_prior is not None else {}
    return CategoryProfile(category=category, detector_labels=tuple(categories.labels.get(category, ())),
                           threshold=float(r['threshold']), min_views=int(r['min_views']), vote=bool(r['vote']),
                           veto_prompts=veto, low_floor=low_floor, low_threshold=low_threshold,
                           extra_labels=extra, context_weights={k: float(v) for k, v in ctx.items()})
