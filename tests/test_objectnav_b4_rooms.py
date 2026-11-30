"""B4 S1: incremental HOV-SG-style room segmentation (paper mode)."""
import numpy as np

from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig, segment_hovsg


def _two_rooms(gap_m=1.0, res=0.05):
    """Points of two 4 x 4 m rooms side by side, separated by a wall with a door of ``gap_m``."""
    pts = []
    xs = np.arange(0.0, 8.0, res / 2)
    ys = np.arange(0.0, 4.0, res / 2)
    gx, gy = np.meshgrid(xs, ys)
    pts.append(np.c_[gx.ravel(), gy.ravel(), np.zeros(gx.size)])            # floor: seen space
    for z in (1.6, 1.9, 2.1):                                               # wall band
        for x in (0.0, 8.0):
            pts.append(np.c_[np.full(ys.size, x), ys, np.full(ys.size, z)])
        for y in (0.0, 4.0):
            pts.append(np.c_[xs, np.full(xs.size, y), np.full(xs.size, z)])
        door = (ys > 2.0 - gap_m / 2) & (ys < 2.0 + gap_m / 2)
        pts.append(np.c_[np.full((~door).sum(), 4.0), ys[~door], np.full((~door).sum(), z)])
    return np.concatenate(pts)


def test_two_rooms_split_at_the_door_and_ids_persist():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0))
    pts = _two_rooms()
    seg.add_points(pts, base_z_m=0.0)
    seg.segment()
    left, right = seg.room_at((2.0, 2.0)), seg.room_at((6.0, 2.0))
    assert left > 0 and right > 0 and left != right
    seg.add_points(pts, base_z_m=0.0)          # more of the same view: IDs must not change
    seg.segment()
    assert (seg.room_at((2.0, 2.0)), seg.room_at((6.0, 2.0))) == (left, right)
    s = seg.summary()
    assert s['revisions'] == 2 and s['segment_ms_median'] is not None


def test_incremental_growth_keeps_the_first_room_id():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0))
    pts = _two_rooms()
    seg.add_points(pts[pts[:, 0] < 4.2], base_z_m=0.0)        # only the left room seen so far
    seg.segment()
    first = seg.room_at((2.0, 2.0))
    assert first > 0
    seg.add_points(pts, base_z_m=0.0)
    seg.segment()
    assert seg.room_at((2.0, 2.0)) == first and seg.room_at((6.0, 2.0)) not in (0, first)


def test_other_level_points_are_ignored():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0))
    pts = _two_rooms()
    below = pts.copy()
    below[:, 2] -= 3.0                                           # a floor below: must not mark seen space
    seg.add_points(below, base_z_m=0.0)
    assert seg.full.sum() == 0 and seg.wall.sum() == 0


def test_empty_wall_map_gives_no_rooms():
    wall = np.zeros((40, 40), np.int32)
    full = np.zeros((40, 40), np.int32)
    assert segment_hovsg(wall, full, RoomSegConfig()).max() == 0


def test_voronoi_splits_two_rooms_at_the_door():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0, method='voronoi'))
    seg.add_points(_two_rooms(), base_z_m=0.0)
    seg.segment()
    left, right = seg.room_at((2.0, 2.0)), seg.room_at((6.0, 2.0))
    assert left > 0 and right > 0 and left != right


def test_voronoi_keeps_one_open_room_whole():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0, method='voronoi'))
    pts = _two_rooms(gap_m=4.0)          # the "door" spans the whole wall: one open space
    seg.add_points(pts, base_z_m=0.0)
    seg.segment()
    assert seg.room_at((2.0, 2.0)) == seg.room_at((6.0, 2.0)) > 0
