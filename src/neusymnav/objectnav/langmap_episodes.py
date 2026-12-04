"""LangMap room-level episodes as paper-mode episodes (L3 P2b, docs/objectnav/L3-plan.md §10.8).

Source: LangMap annotations (``~/dl/langmap/annotations/<scene>.json.gz``, downloaded 29/11 with user approval;
README.hf.md lists the excluded episodes). HM3D v0.2 val scenes.

Only episodes whose LangMap object category maps to one of the six Find goal categories are kept (the Find v2g
skill searches those six; ``FIND_GOAL``). P2b uses the trajectories as a source of views for the room classifier;
the Find target is the mapped category, not the room. Split ``dev`` / ``test`` follows
``configs/objectnav/splits/iin_text-val-dev.json`` (dev scenes; every other LangMap scene is test).

Evaluator-only fields (a policy must not read them): ``langmap_category``, ``target_object_ids``, ``goals``.
``room_name`` is the room the instruction names ("find a couch in the Living room"): an input of the L3b room-scoped
search (``find.scope.source: episode_room``), never a label of any region; P2b (find-p2b) does not read it.
``instruction_noun`` is the object noun the same instruction names ("armchair" in "Find the armchair in the Hall"; a
room-level LangMap instruction is "Find the <object_category> in the <room_name>", see the released PlaNaVid logs): an
input, like ``room_name`` (``find.noun_attr``, 03/12). It equals the raw category string, which stays evaluator-only
under the name ``langmap_category`` for the scoring code.
"""
from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .episodes import Episode, ObjectGoal, _vec, dataset_configs, resolve_scene

DEFAULT_ROOT = Path.home() / 'dl/langmap'
REPO = Path(__file__).resolve().parents[3]
DEV_SPLIT = REPO / 'configs/objectnav/splits/iin_text-val-dev.json'
LANGMAP_SETS = ('langmap_room',)
# LangMap object category -> Find goal category (goal-categories-v1); fixed before any P2b run.
FIND_GOAL = {'chair': 'chair', 'armchair': 'chair', 'bed': 'bed', 'couch': 'sofa', 'sofa': 'sofa',
             'tv': 'tv_monitor', 'television': 'tv_monitor', 'toilet': 'toilet', 'plant': 'plant',
             'potted plant': 'plant'}


@dataclass(frozen=True)
class LangMapEpisode(Episode):
    room_name: str = ''                                   # instruction room (L3b input), not a region label
    instruction_noun: str = ''                            # instruction object noun (input, find.noun_attr)
    langmap_category: str = ''                            # evaluator side
    target_object_ids: Tuple[str, ...] = field(default_factory=tuple)   # evaluator side
    langmap_split: str = ''                               # dev / test


def _load_gz(path: Path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return json.load(stream)


def excluded_ids(root: Path) -> set:
    return set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', (root / 'README.hf.md').read_text()))


def load_langmap_set(episode_set: str, split: str, habitat_data: Path, *, root: Optional[Path] = None,
                     scenes: Optional[Iterable[str]] = None, dev_split: Path = DEV_SPLIT) -> List[LangMapEpisode]:
    """``split``: 'dev', 'test' or 'all' (LangMap scene split, see module doc)."""
    if episode_set not in LANGMAP_SETS:
        raise ValueError('unknown LangMap episode set %r' % episode_set)
    if split not in ('dev', 'test', 'all'):
        raise ValueError("LangMap split is 'dev', 'test' or 'all'")
    root = Path(root or DEFAULT_ROOT)
    dev = set(json.loads(Path(dev_split).read_text())['dev_scenes'])
    excl = excluded_ids(root)
    wanted = None if scenes is None else set(scenes)
    out, seen = [], set()
    for path in sorted((root / 'annotations').glob('*.json.gz')):
        sf = path.name[:-len('.json.gz')]
        short = sf.split('-', 1)[1]
        part = 'dev' if short in dev else 'test'
        if split != 'all' and part != split or wanted is not None and short not in wanted:
            continue
        data = _load_gz(path)
        goals = {g['object_id']: g for g in data['goals']}
        scene_id = 'hm3d_v0.2/val/%s/%s.basis.glb' % (sf, short)
        scene_path = resolve_scene(habitat_data, scene_id)
        runtime_cfg, eval_cfg = dataset_configs(habitat_data, scene_path)
        for raw in data['episodes_by_room_level']:
            if '%s_room_%d' % (sf, raw['episode_id']) in excl:
                continue
            goal = FIND_GOAL.get(str(raw['object_category']))
            if goal is None:
                continue
            tids = tuple(raw['target_object_ids'])
            og = []
            for t in tids:
                g = goals.get(t)
                if g is None:
                    raise ValueError('%s room episode %s: no goal %s' % (sf, raw['episode_id'], t))
                vps = tuple(_vec(v['agent_state']['position'], 3, 'view point') for v in g.get('view_points', []))
                og.append(ObjectGoal(int(t.rsplit('_', 1)[1]), goal, _vec(g['position'], 3, 'goal position'), vps))
            dist = (raw.get('min_dist') or [{}])[0].get('geodesic_distance')
            ep = LangMapEpisode(
                episode_set=episode_set, split=part, episode_id='room_%d' % raw['episode_id'], scene_id=scene_id,
                scene_short=short, scene_path=str(scene_path), runtime_dataset_config=runtime_cfg,
                eval_dataset_config=eval_cfg, start_position=_vec(raw['start_position'], 3, 'start_position'),
                start_rotation_xyzw=_vec(raw['start_rotation'], 4, 'start_rotation'), object_category=goal,
                stored_geodesic_m=None if dist is None else float(dist), goals=tuple(og),
                room_name=str(raw['room_name']), instruction_noun=str(raw['object_category']),
                langmap_category=str(raw['object_category']),
                target_object_ids=tids, langmap_split=part)
            if ep.uid in seen:
                raise ValueError('duplicate episode uid %s' % ep.uid)
            seen.add(ep.uid)
            out.append(ep)
    return out
