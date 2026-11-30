"""Load the HM3D InstanceNav text-goal episodes (Instance-ImageNav v3 + PSL text descriptions).

Sources (downloaded 26/11/2026, sha256 in docs/objectnav/journal/L2-instance-relational.md)::

    <root>/iin_v3/instance_imagenav_hm3d_v3/<split>/content/<scene>.json.gz   episodes + goals
    <root>/text/<split>_text.json.gz                                          attribute_data

Each episode has ONE goal instance (``goal_object_id``); its goal key ``<scene>_<object_id>`` keys
both the IIN ``goals`` (position, view points) and the PSL ``attribute_data`` (intrinsic /
extrinsic text written from the goal image). Success is scored on that instance's view points only,
so the ObjectNav scorer applies unchanged.

The episode carries the text for a language parser; ``target_spec`` stays ``None`` here (the
policy then searches the plain category: the ``v5-naive`` baseline). The goal image and the
instance id are evaluator data: a policy must not read ``goals`` or ``goal_key``.

Python 3.9 compatible (``episodes.py`` dispatches here and the Habitat interpreter imports it).
"""
from __future__ import annotations

import gzip
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

from .episodes import Episode, ObjectGoal, _vec, dataset_configs, resolve_scene

INSTANCE_SETS = ('iin_text',)
DEFAULT_ROOT = Path(os.environ.get('NEUSYMNAV_INSTANCENAV', str(Path.home() / 'dl/instancenav')))
IIN_DIR = 'iin_v3/instance_imagenav_hm3d_v3'


@dataclass(frozen=True)
class InstanceEpisode(Episode):
    goal_key: str = ''                    # <scene>_<object_id>; evaluator side
    intrinsic: str = ''                   # PSL description of the instance itself
    extrinsic: str = ''                   # PSL description of its surroundings (image frame)
    target_spec: Optional[object] = None  # set by a parser; None = plain category


def _load_gz(path: Path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return json.load(stream)


def source_paths(split: str, root: Optional[Path] = None) -> List[Path]:
    root = Path(root or DEFAULT_ROOT)
    content = root / IIN_DIR / split / 'content'
    return sorted(content.glob('*.json.gz')) + [root / 'text' / ('%s_text.json.gz' % split)]


def load_instance_set(episode_set: str, split: str, habitat_data: Path, *, root: Optional[Path] = None,
                      scenes: Optional[Iterable[str]] = None) -> List[InstanceEpisode]:
    if episode_set not in INSTANCE_SETS:
        raise ValueError('unknown instance episode set %r' % episode_set)
    root, habitat_data = Path(root or DEFAULT_ROOT), Path(habitat_data)
    content = root / IIN_DIR / split / 'content'
    text_path = root / 'text' / ('%s_text.json.gz' % split)
    if not content.is_dir():
        raise FileNotFoundError(content)
    text = _load_gz(text_path)['attribute_data']
    wanted = None if scenes is None else set(scenes)
    episodes, seen, scene_cache = [], set(), {}
    for path in sorted(content.glob('*.json.gz')):
        short = path.name.split('.')[0]
        if wanted is not None and short not in wanted:
            continue
        data = _load_gz(path)
        goals = data.get('goals', {})
        for raw in data.get('episodes', []):
            scene_id = raw['scene_id']
            if scene_id.rsplit('/', 1)[-1].split('.')[0] != short:
                raise ValueError('%s: episode scene %s outside its content file' % (path.name, scene_id))
            key = '%s_%s' % (short, raw['goal_object_id'])
            if key not in goals:
                raise ValueError('episode %s/%s: no goal %s' % (short, raw['episode_id'], key))
            if key not in text:
                raise ValueError('episode %s/%s: no text description for %s' % (short, raw['episode_id'], key))
            g = goals[key]
            category = str(raw['object_category'])
            if str(g.get('object_category', category)) != category:
                raise ValueError('goal %s category %r differs from the episode %r' % (key, g['object_category'], category))
            vps = tuple(_vec(v['agent_state']['position'], 3, 'view point') for v in g.get('view_points', []))
            if not vps:
                raise ValueError('goal %s has no view points' % key)
            if scene_id not in scene_cache:
                p = resolve_scene(habitat_data, scene_id)
                scene_cache[scene_id] = (p, dataset_configs(habitat_data, p))
            scene_path, (runtime_cfg, eval_cfg) = scene_cache[scene_id]
            stored = (raw.get('info') or {}).get('geodesic_distance')
            ep = InstanceEpisode(
                episode_set=episode_set, split=split, episode_id=str(raw['episode_id']),
                scene_id=scene_id, scene_short=short, scene_path=str(scene_path),
                runtime_dataset_config=runtime_cfg, eval_dataset_config=eval_cfg,
                start_position=_vec(raw['start_position'], 3, 'start_position'),
                start_rotation_xyzw=_vec(raw['start_rotation'], 4, 'start_rotation'),
                object_category=category, stored_geodesic_m=None if stored is None else float(stored),
                goals=(ObjectGoal(int(g['object_id']), category, _vec(g['position'], 3, 'goal position'), vps),),
                goal_key=key, intrinsic=str(text[key].get('intrinsic_attributes', '')),
                extrinsic=str(text[key].get('extrinsic_attributes', '')))
            if ep.uid in seen:
                raise ValueError('duplicate episode uid %s' % ep.uid)
            seen.add(ep.uid)
            episodes.append(ep)
    return episodes
