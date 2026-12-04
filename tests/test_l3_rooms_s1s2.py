"""L3 S1 (high vertical surfaces / lintels as walls) and S2 (cuts at detected doors) in b4/rooms.py.
Synthetic two-room house: rooms A (x 0..4) and B (x 4..8), y 0..4, partition wall at x = 4 with an opening."""
import numpy as np

from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig

STEP = 0.05


def house(opening=(1.3, 2.7), lintel=True, ceiling=2.8, door_top=2.25):
    pts = []
    xs, ys = np.arange(0, 8 + 1e-9, STEP), np.arange(0, 4 + 1e-9, STEP)
    X, Y = np.meshgrid(xs, ys)
    pts.append(np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], 1))                   # floor
    pts.append(np.stack([X.ravel(), Y.ravel(), np.full(X.size, ceiling)], 1))          # flat ceiling
    zs = np.arange(0, ceiling, STEP)

    def wall(x0, y0, x1, y1, zlo=0.0):
        n = int(round(max(abs(x1 - x0), abs(y1 - y0)) / STEP)) + 1
        for t in np.linspace(0, 1, n):
            for z in zs[zs >= zlo]:
                pts.append(np.array([[x0 + t * (x1 - x0), y0 + t * (y1 - y0), z]]))
    wall(0, 0, 8, 0); wall(0, 4, 8, 4); wall(0, 0, 0, 4); wall(8, 0, 8, 4)
    wall(4, 0, 4, opening[0]); wall(4, opening[1], 4, 4)
    if lintel:
        wall(4, opening[0], 4, opening[1], zlo=door_top)   # above the V0 band (1.5-2.2 m)
    return np.concatenate(pts)


def rooms(pts, doors=(), **over):
    r = IncrementalRooms(RoomSegConfig(size_m=12.0, **over))
    r.add_points(pts, 0.0)
    r.doors = doors
    r.segment()
    return r


def two_sides(r):
    a, b = r.room_at((1.5, 2.0)), r.room_at((6.5, 2.0))
    return a, b


def test_defaults_are_v0():
    cfg = RoomSegConfig()
    assert cfg.high_min_bins == 0 and cfg.door_cut is False
    pts = house()
    r0 = rooms(pts)
    r1 = rooms(pts, doors=[(4.0, 2.0)])           # doors ignored while door_cut is off
    assert r0.high is None
    assert np.array_equal(r0.labels, r1.labels)


def test_s1_closes_a_doorway_under_a_lintel():
    pts = house(opening=(1.0, 3.0))               # 2 m opening: V0 sees one space
    v0 = rooms(pts)
    s1 = rooms(pts, high_min_bins=3)
    a, b = two_sides(s1)
    assert a > 0 and b > 0 and a != b
    a0, b0 = two_sides(v0)
    assert a0 == b0 > 0                            # the merge S1 is meant to remove
    # the opening is wall in S1 (label 0), the rooms' interiors are not (flat ceiling = one bin)
    assert s1.room_at((4.0, 2.0)) == 0
    assert s1.room_at((2.0, 1.0)) == a and s1.room_at((6.0, 3.0)) == b


def test_s1_does_not_close_an_opening_without_lintel():
    pts = house(opening=(1.0, 3.0), lintel=False)
    a, b = two_sides(rooms(pts, high_min_bins=3))
    assert a == b > 0


def test_s2_cuts_at_a_detected_door():
    pts = house(opening=(1.0, 3.0), lintel=False)     # 2 m opening, clearance 1.0 m
    cut = rooms(pts, doors=[(4.0, 2.0)], door_cut=True, door_max_clear_m=1.05)
    a, b = two_sides(cut)
    assert a > 0 and b > 0 and a != b
    # the narrow limit: a door clearance cap below the opening's half width leaves it open
    a2, b2 = two_sides(rooms(pts, doors=[(4.0, 2.0)], door_cut=True, door_max_clear_m=0.75))
    assert a2 == b2 > 0


def test_s2_ignores_a_door_far_from_any_passage():
    pts = house(opening=(1.0, 3.0), lintel=False)
    a, b = two_sides(rooms(pts, doors=[(1.5, 2.0)], door_cut=True, door_max_clear_m=1.05))
    assert a == b > 0
