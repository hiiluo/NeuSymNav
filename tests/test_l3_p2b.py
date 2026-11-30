"""L3 P2b: passive room/object recorder, LangMap room-level loader, offline evaluator (synthetic data only)."""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from neusymnav.objectnav.l3 import p2b
from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig
from neusymnav.objectnav.paper.b4.scene_graph import FullSceneGraph, KnowledgeBaseV2, ObjectLayer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/objectnav/l3'))
import p2b_eval  # noqa: E402
from room_type_v3_core import RoomTypeV3  # noqa: E402


def _two_rooms(gap_m=1.0, res=0.05):
    """Two 4 x 4 m rooms side by side (x 0-4 and 4-8), wall at x = 4 with a door of ``gap_m``."""
    pts = []
    xs, ys = np.arange(0.0, 8.0, res / 2), np.arange(0.0, 4.0, res / 2)
    gx, gy = np.meshgrid(xs, ys)
    pts.append(np.c_[gx.ravel(), gy.ravel(), np.zeros(gx.size)])
    for z in (1.6, 1.9, 2.1):
        for x in (0.0, 8.0):
            pts.append(np.c_[np.full(ys.size, x), ys, np.full(ys.size, z)])
        for y in (0.0, 4.0):
            pts.append(np.c_[xs, np.full(xs.size, y), np.full(xs.size, z)])
        door = (ys > 2.0 - gap_m / 2) & (ys < 2.0 + gap_m / 2)
        pts.append(np.c_[np.full((~door).sum(), 4.0), ys[~door], np.full((~door).sum(), z)])
    return np.concatenate(pts)


def _segmented():
    rooms = IncrementalRooms(RoomSegConfig(size_m=20.0))
    rooms.add_points(_two_rooms(), base_z_m=0.0)
    rooms.segment()
    return rooms


def _clf():
    return RoomTypeV3(json.loads((ROOT / 'configs/objectnav/kb/nssearch-kb-v2.json').read_text()),
                      json.loads((ROOT / 'configs/taxonomy-v1.json').read_text()),
                      json.loads((ROOT / 'configs/objectnav/l3/room-alias-v1.json').read_text()))


def test_rle_roundtrip():
    a = np.array([[0, 0, 3, 3], [3, 1, 1, 0]])
    assert (p2b.unrle(p2b.rle(a), a.shape) == a).all()
    assert p2b.rle(np.zeros((0,), int)) == []


def test_snapshot_keeps_room_geometry_in_world_coordinates():
    rooms, objs = _segmented(), ObjectLayer()
    objs.add('bed', 0.9, (2.0, 2.0), 0.0)
    snap = p2b.snapshot(rooms, objs, step=7, views=25, robot_z=0.0)
    cells = p2b_eval.cells_of(snap['grid'])
    owner = {c: a for a, cs in cells.items() if a for c in cs}
    for xy in ((2.0, 2.0), (6.0, 2.0), (1.0, 3.5)):
        assert p2b_eval.locate(xy, owner, 0.0) == rooms.room_at(xy) > 0
    assert snap['objects'][0][:3] == ['bed', 2.0, 2.0] and snap['step'] == 7


def test_object_layer_merges_same_label_nearby_only():
    layer = ObjectLayer()
    layer.add('chair', 0.9, (0.0, 0.0), 0.0)
    layer.add('chair', 0.8, (0.4, 0.0), 0.0)        # merged (<= 0.6 m)
    layer.add('chair', 0.8, (2.0, 0.0), 0.0)        # new node
    layer.add('table', 0.8, (0.1, 0.0), 0.0)        # other label
    layer.add('table', 0.2, (5.0, 0.0), 0.0)        # below min score
    assert [n['label'] for n in layer.nodes] == ['chair', 'chair', 'table'] and layer.nodes[0]['n'] == 2


def test_on_detection_default_is_a_noop_hook():
    from neusymnav.objectnav.paper.b0 import PaperB0Policy
    assert PaperB0Policy._on_detection(object(), 'bed', 0.9, np.zeros((3, 3)), 0.0) is None
    assert p2b.FindP2bPolicy._on_detection is not PaperB0Policy._on_detection


def _grid(x0, x1, y0, y1):
    """GT region grid (p2b_gt format) covering [x0, x1) x [y0, y1) at 0.10 m."""
    ix0, ix1, iy0, iy1 = (int(round(v / 0.1)) for v in (x0, x1, y0, y1))
    g = np.ones((iy1 - iy0, ix1 - ix0), np.int8)
    return dict(res=0.1, origin=[ix0 * 0.1, iy0 * 0.1], shape=list(g.shape), rle=p2b.rle(g))


def _gt():
    return dict(regions={
        'region_1': dict(label='Bedroom', floor_z=0.0, area=16.0, elong=1.0, grid=_grid(0, 4, 0, 4),
                         objects=[['bed', 2.0, 2.0], ['nightstand', 3.0, 3.0], ['toilet', 1.0, 1.0]]),
        'region_2': dict(label='Bathroom', floor_z=0.0, area=16.0, elong=1.0, grid=_grid(4, 8, 0, 4),
                         objects=[['toilet', 6.0, 2.0], ['sink', 7.0, 1.0], ['bathtub', 6.0, 3.0]]),
        'region_3': dict(label='Kitchen', floor_z=3.0, area=16.0, elong=1.0, grid=_grid(0, 4, 0, 4), objects=[])},
        region_of={'toilet_10': 'region_2', 'toilet_11': 'region_1'},
        object_level={'toilet': ['toilet_10', 'toilet_11']})


def test_evaluator_three_tiers_on_two_rooms():
    rooms, objs = _segmented(), ObjectLayer()
    for lab, xy in (('toilet', (6.0, 2.0)), ('sink', (7.0, 1.0)), ('bed', (2.0, 2.0)), ('nightstand', (3.0, 3.0))):
        objs.add(lab, 0.9, xy, 0.0)
    snap = p2b.snapshot(rooms, objs, step=50, views=25, robot_z=0.0)
    gt, clf = _gt(), _clf()
    res = p2b_eval.evaluate_snapshot(snap, gt, clf)
    assert res['O'] == {'region_1', 'region_2'}                  # region_3 is on another level
    assert set(res['match']) == {'region_1', 'region_2'} and res['unmatched_agent'] == 0
    assert res['tiers']['iii']['region_2']['decision']['bathroom'] == 'A'
    assert res['tiers']['iii']['region_1']['decision']['bedroom'] == 'A'
    assert 'toilet' in res['tiers']['i']['region_1']['kb'] and 'toilet' not in res['tiers']['ii']['region_1']['kb']
    ep = dict(room_name='Bathroom', target_object_ids=('toilet_10',), langmap_category='toilet')
    o = p2b_eval.task_outcome(res, 'iii', ep, gt)
    assert o['hit'] and o['cost'] == 0 and o['n_d'] == 1 and o['d_acc'] == 0
    assert p2b_eval.task_outcome(res, 'iii', dict(ep, room_name='Rec room'), gt) is None


def test_unmatched_target_region_is_not_a_rejection():
    rooms, objs = _segmented(), ObjectLayer()
    snap = p2b.snapshot(rooms, objs, step=50, views=25, robot_z=0.0)
    gt = _gt()
    gt['regions']['region_2']['grid'] = _grid(4, 8, 0, 4)
    res = p2b_eval.evaluate_snapshot(snap, gt, _clf())
    res['match'].pop('region_2'); res['tiers']['iii'].pop('region_2')
    o = p2b_eval.task_outcome(res, 'iii', dict(room_name='Bathroom', target_object_ids=('toilet_10',),
                                               langmap_category='toilet'), gt)
    assert o['unmatched'] == 1 and o['cost'] == 0 and not o['hod']


def test_langmap_loader_keeps_only_find_categories(tmp_path, monkeypatch):
    from neusymnav.objectnav import langmap_episodes as L
    root = tmp_path / 'langmap'; (root / 'annotations').mkdir(parents=True)
    (root / 'README.hf.md').write_text('excluded: "00800-TEEsavR23oF_room_2"\n')
    goal = lambda oid: dict(object_id=oid, object_category=oid.rsplit('_', 1)[0], position=[0, 0, 0],
                            view_points=[dict(agent_state=dict(position=[1, 0, 1], rotation=[0, 0, 0, 1]))])
    ep = lambda i, cat, ids: dict(episode_id=i, start_position=[0, 0, 0], start_rotation=[0, 0, 0, 1], room_name='Bedroom',
                                  object_category=cat, target_object_ids=ids, min_dist=[dict(geodesic_distance=3.0)])
    data = dict(goals=[goal('couch_5'), goal('wardrobe_9'), goal('bed_3')],
                episodes_by_room_level=[ep(0, 'couch', ['couch_5']), ep(1, 'wardrobe', ['wardrobe_9']), ep(2, 'bed', ['bed_3'])])
    with gzip.open(root / 'annotations/00800-TEEsavR23oF.json.gz', 'wt') as fo:
        json.dump(data, fo)
    dev = tmp_path / 'dev.json'; dev.write_text(json.dumps(dict(dev_scenes=['TEEsavR23oF'])))
    monkeypatch.setattr(L, 'resolve_scene', lambda hd, sid: Path('/x/%s' % sid))
    monkeypatch.setattr(L, 'dataset_configs', lambda hd, p: (None, None))
    eps = L.load_langmap_set('langmap_room', 'dev', tmp_path, root=root, dev_split=dev)
    assert [(e.episode_id, e.object_category, e.langmap_category) for e in eps] == [('room_0', 'sofa', 'couch')]
    assert eps[0].goals[0].object_id == 5 and eps[0].uid == 'langmap_room/dev/TEEsavR23oF/room_0'
    assert L.load_langmap_set('langmap_room', 'test', tmp_path, root=root, dev_split=dev) == []
    with pytest.raises(ValueError):
        L.load_langmap_set('langmap_room', 'val', tmp_path, root=root, dev_split=dev)


def test_snapshot_records_b4_belief_per_room():
    kb = KnowledgeBaseV2(ROOT / p2b.KB_PATH)
    g = FullSceneGraph(_segmented(), kb, 'toilet', {})
    world = _two_rooms()[::50]
    probs = np.zeros(len(kb.types)); probs[kb.types.index('bathroom')] = 1.0
    g.add_view(world[world[:, 0] > 4.2], probs)
    g.add_object('toilet', 0.9, np.array([[6.0, 2.0, 0.4]]), 0.0)
    snap = p2b.snapshot(g.rooms, g.objects, step=1, views=1, robot_z=0.0, graph=g)
    right = str(g.rooms.room_at((6.0, 2.0)))
    b = snap['b4'][right]
    assert abs(sum(b) - 1) < 1e-3 and kb.types[int(np.argmax(b))] == 'bathroom'
    assert snap['objects'][0][0] == 'toilet'
