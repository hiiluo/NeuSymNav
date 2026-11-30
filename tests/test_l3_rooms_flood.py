"""L3 fix (30/11): HOV-SG step 5 must flood a flat (binary) map fairly, as HOV-SG's cv2.watershed does."""
import numpy as np

from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig, _flood

RES = 0.05


def test_flood_splits_a_corridor_halfway():
    markers = np.zeros((3, 20), np.int32)
    markers[1, 2], markers[1, 17] = 1, 2
    lab = _flood(markers, np.ones(markers.shape, bool))[1]
    assert (lab[:10] == 1).all() and (lab[10:] == 2).all()


def test_flood_does_not_cross_a_wall_while_free_cells_remain():
    allowed = np.ones((5, 9), bool)
    allowed[:, 4] = False                    # wall column
    markers = np.zeros(allowed.shape, np.int32)
    markers[2, 0], markers[2, 8] = 1, 2
    lab = _flood(markers, allowed)
    assert (lab[:, :4] == 1).all() and (lab[:, 5:] == 2).all() and (lab[:, 4] == 0).all()


def _flat():
    """Bedroom 0-4 x 0-4, living room 4-10 x 0-4, hall 0-10 x 4-5.5; 1 m doors; walls in the 1.5-2.2 m band."""
    pts = []
    xs, ys = np.arange(0, 10, RES / 2), np.arange(0, 5.5, RES / 2)
    gx, gy = np.meshgrid(xs, ys)
    pts.append(np.c_[gx.ravel(), gy.ravel(), np.zeros(gx.size)])
    for z in (1.6, 1.9, 2.1):
        for x in (0.0, 10.0):
            pts.append(np.c_[np.full(ys.size, x), ys, np.full(ys.size, z)])
        for y in (0.0, 5.5):
            pts.append(np.c_[xs, np.full(xs.size, y), np.full(xs.size, z)])
        y4 = ys[ys < 4.0]
        door = (y4 > 1.5) & (y4 < 2.5)
        pts.append(np.c_[np.full((~door).sum(), 4.0), y4[~door], np.full((~door).sum(), z)])
        dh = ((xs > 1.5) & (xs < 2.5)) | ((xs > 7.0) & (xs < 8.0))
        pts.append(np.c_[xs[~dh], np.full((~dh).sum(), 4.0), np.full((~dh).sum(), z)])
    return np.concatenate(pts)


def test_three_room_flat_rooms_keep_their_wall_side_cells():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0))
    seg.add_points(_flat(), base_z_m=0.0)
    seg.segment()
    bed, living, hall = seg.room_at((2.0, 2.0)), seg.room_at((7.0, 2.0)), seg.room_at((5.0, 4.8))
    assert len({bed, living, hall}) == 3 and min(bed, living, hall) > 0
    for xy in ((0.3, 2.0), (2.0, 0.3), (3.7, 1.0), (3.7, 3.7)):
        assert seg.room_at(xy) == bed
    for xy in ((9.7, 2.0), (7.0, 0.3), (4.3, 3.0)):
        assert seg.room_at(xy) == living
    # true areas 16 / 24 / 15 m2; HOV-SG step 2 (blurred, closed "inside" mask) adds a ~0.3 m band beyond the
    # outer walls, so the rooms touching them are a little larger (the B4 'ift' flooding gave the bedroom 8.4 m2)
    area = lambda rid: (seg.labels == rid).sum() * RES * RES
    assert 15.0 < area(bed) <= 18.5 and 23.0 < area(living) <= 27.0 and 13.0 < area(hall) <= 17.0


def test_ift_option_reproduces_the_b4_behaviour():
    seg = IncrementalRooms(RoomSegConfig(size_m=20.0, flood='ift'))
    seg.add_points(_flat(), base_z_m=0.0)
    seg.segment()
    assert seg.room_at((0.3, 2.0)) != seg.room_at((2.0, 2.0))      # the wall-side cells leak (B4, kept for replay)


def test_frontier_flood_matches_the_reference_dilation():
    from neusymnav.objectnav.paper.b4.rooms import _flood_dilate
    rng = np.random.default_rng(0)
    for _ in range(200):
        h, w = rng.integers(3, 50, 2)
        allowed = rng.random((h, w)) > rng.uniform(0, 0.5)
        m = np.zeros((h, w), np.int32)
        k = int(rng.integers(1, 6))
        m.ravel()[rng.choice(h * w, k, replace=False)] = rng.permutation(np.arange(1, k + 1)) * int(rng.integers(1, 4))
        ref = _flood_dilate(m, allowed)
        assert np.array_equal(_flood(m, allowed), ref)
        orphan = allowed & (ref == 0)
        full = _flood_dilate(ref, np.ones((h, w), bool))
        early = _flood(ref, np.ones((h, w), bool), targets=orphan)
        assert np.array_equal(early[orphan], full[orphan])
