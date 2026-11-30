"""InstanceNav text-goal episodes: one goal instance per episode, PSL text attached, ObjectNav record type."""
import gzip
import json

import pytest

from neusymnav.objectnav.episodes import load_episode_set
from neusymnav.objectnav.instance_episodes import IIN_DIR, InstanceEpisode, load_instance_set

SCENE = 'hm3d_v0.2/val/00877-AbCdEfGhIjK/AbCdEfGhIjK.basis.glb'


def _gz(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, 'wt') as f:
        json.dump(data, f)


def _goal(oid, cat, vps=1):
    return dict(position=[1.0, 0.0, float(oid)], object_id=oid, object_category=cat,
                view_points=[dict(agent_state=dict(position=[0.5, 0.0, float(oid) + i]), iou=0.2) for i in range(vps)])


def _episode(eid, oid, cat='chair'):
    return dict(episode_id=str(eid), scene_id=SCENE, start_position=[0.0, 0.0, 0.0], start_rotation=[0, 0, 0, 1],
                info=dict(geodesic_distance=4.2), object_category=cat, goal_object_id=str(oid), goal_image_id=0)


def _tree(tmp_path, episodes, goals, text):
    root, hab = tmp_path / 'iin', tmp_path / 'habitat'
    _gz(root / IIN_DIR / 'val/content/AbCdEfGhIjK.json.gz', dict(episodes=episodes, goals=goals))
    _gz(root / 'text/val_text.json.gz', dict(episodes=[], attribute_data=text))
    glb = hab / 'scene_datasets' / SCENE
    glb.parent.mkdir(parents=True)
    glb.write_bytes(b'')
    return root, hab


def _text(desc):
    return dict(image='x.png', intrinsic_attributes=desc, extrinsic_attributes='next to a table')


def test_one_goal_instance_and_its_text(tmp_path):
    goals = {'AbCdEfGhIjK_8': _goal(8, 'chair', vps=3), 'AbCdEfGhIjK_9': _goal(9, 'chair')}
    root, hab = _tree(tmp_path, [_episode(0, 8), _episode(1, 9)], goals,
                      {'AbCdEfGhIjK_8': _text('a red chair'), 'AbCdEfGhIjK_9': _text('a blue chair')})
    eps = load_instance_set('iin_text', 'val', hab, root=root)
    assert [e.uid for e in eps] == ['iin_text/val/AbCdEfGhIjK/0', 'iin_text/val/AbCdEfGhIjK/1']
    e = eps[0]
    assert isinstance(e, InstanceEpisode) and e.goal_key == 'AbCdEfGhIjK_8' and e.intrinsic == 'a red chair'
    assert [g.object_id for g in e.goals] == [8] and len(e.view_points) == 3   # the other chair is not a goal
    assert e.target_spec is None and e.stored_geodesic_m == 4.2 and e.object_category == 'chair'


@pytest.mark.parametrize('broken', ['no_goal', 'no_text', 'category', 'no_view_points'])
def test_inconsistent_sources_are_refused(tmp_path, broken):
    goals = {'AbCdEfGhIjK_8': _goal(8, 'bed' if broken == 'category' else 'chair', vps=0 if broken == 'no_view_points' else 1)}
    text = {} if broken == 'no_text' else {'AbCdEfGhIjK_8': _text('a chair')}
    root, hab = _tree(tmp_path, [_episode(0, 7 if broken == 'no_goal' else 8)], goals, text)
    with pytest.raises(ValueError):
        load_instance_set('iin_text', 'val', hab, root=root)


def test_episode_set_dispatch(monkeypatch, tmp_path):
    goals = {'AbCdEfGhIjK_8': _goal(8, 'chair')}
    root, hab = _tree(tmp_path, [_episode(0, 8)], goals, {'AbCdEfGhIjK_8': _text('a chair')})
    import neusymnav.objectnav.instance_episodes as ie
    monkeypatch.setattr(ie, 'DEFAULT_ROOT', root)
    assert [e.goal_key for e in load_episode_set('iin_text', 'val', hab)] == ['AbCdEfGhIjK_8']
