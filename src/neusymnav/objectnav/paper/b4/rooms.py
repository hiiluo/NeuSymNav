"""Incremental room segmentation for paper-mode ObjectNav (B4-nssearch, step S1).

Algorithm: HOV-SG room segmentation (Werby, Huang, Büchner, Valada, Burgard, "Hierarchical
Open-Vocabulary 3D Scene Graphs for Language-Grounded Robot Navigation", RSS 2024; code MIT License,
Copyright (c) 2023 the HOV-SG authors), as extracted in ../Room-Segmentation-kaggle/segmentation/
{graph,utils}.py. Re-implemented here with numpy/scipy instead of OpenCV/Open3D:

1. 2D histogram of the points in a wall band above the floor ("walls skeleton": normalise, blur,
   threshold at ``hist_threshold`` x max, closing with a cross);
2. 2D histogram of all points below the band top ("outside boundary": blur, > 0, closing, fill);
3. full map = walls | not inside; closing;
4. distance transform of the free part, 1-D blur along x (HOV-SG's (11, 1) kernel), Otsu threshold
   -> room seeds; seeds smaller than ``min_area_m``^2 are dropped;
5. watershed from the seeds over the full map (plus one background seed in the padded corner).

What this module adds (the incremental part):
* the two histograms are running counts, updated per frame in O(points); nothing is recomputed from
  scratch except steps 1-5, and only on the bounding box of what has been seen;
* ``segment()`` runs every k frames (the caller decides); room IDs persist across runs by greedy
  overlap matching (one owner: this class), so a room keeps its ID while the map grows;
* the room ID is geometric only; room-type labels live elsewhere (invariant: region ID is
  independent of the room label).

Frame: canonical_z_up_v1 (x, y on the floor, z up), as ``Observation.T_world_camera``; camera pixels
are back-projected with K as in ``paper/obstacle_map.py``. No semantic GT is used.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np
from scipy import ndimage

PAD = 10                                   # HOV-SG pads the maps by 10 cells
HOVSG_RES = 0.05                           # HOV-SG's kernels are in cells at 5 cm; scaled to metres here


def _odd(x: float) -> int:
    n = max(1, int(round(x)))
    return n if n % 2 else n + 1


@dataclass(frozen=True)
class RoomSegConfig:
    resolution_m: float = 0.05
    size_m: float = 60.0                   # square map centred on the first pose
    wall_band_m: Tuple[float, float] = (1.5, 2.2)   # above the base: HOV-SG above_floor 1.5, below_ceiling
    full_top_m: float = 2.3                # "below_ceiling_full": everything under it marks seen space
    floor_drop_m: float = 0.3              # points this far below the base belong to another level
    max_range_m: float = 5.0
    hist_threshold: float = 0.25
    min_area_m: float = 0.5                # HOV-SG: seeds need (min_area_m / res)^2 cells
    match_iou: float = 0.3                 # a new region keeps an old ID when they overlap this much
    # Adaptations for incremental use (deviations from HOV-SG, each one switchable):
    wall_rule: str = 'hits'                # 'hovsg': > hist_threshold * max (max grows with revisits);
                                           # 'hits': a cell with >= wall_min_hits wall-band points
    wall_min_hits: int = 2
    downsample: int = 2                    # segment on k x k summed cells (0.10 m at k = 2) for speed
    # Partition of the occupancy map (steps 1-3 shared): 'hovsg' (distance-transform seeds + watershed) or
    # 'voronoi' (Bormann et al. 2016 / ipa_room_segmentation: cut at critical points of the Voronoi graph).
    method: str = 'hovsg'
    # Step 5 flooding. 'geodesic' (L3 fix, 30/11): every seed grows one 4-neighbour ring per round over the free
    # cells, then over walls / outside for cells no seed reached; equivalent to HOV-SG's cv2.watershed on this
    # binary map. 'ift': scipy.ndimage.watershed_ift as in B4, which does not flood a flat plateau fairly (on a
    # 20-cell corridor with seeds at 2 and 17 one seed takes 19 cells), so rooms lose their wall-side cells.
    flood: str = 'geodesic'
    vor_min_clearance_m: float = 0.15       # Voronoi points closer to an obstacle are ignored
    vor_door_max_m: float = 0.75            # critical points: clearance <= this (doors <= 1.5 m wide)
    vor_local_m: float = 0.6                # ... and the minimum clearance of the Voronoi graph within this radius
    vor_narrow_ratio: float = 0.8           # ... and <= ratio x the widest clearance within vor_context_m
    vor_context_m: float = 1.5
    vor_min_room_m2: float = 1.0            # smaller segments are merged into their neighbours
    # L3 S1 (journal L3-sequential 01/12, "tường lanh tô"): high vertical surfaces. A cell is also a wall when its
    # points above the base fall into >= high_min_bins distinct high_bin_m bins of high_band_m (a lintel or a high
    # wall spans several heights; a flat ceiling only one or two). 0 = off (V0).
    high_band_m: Tuple[float, float] = (1.9, 3.5)
    high_bin_m: float = 0.1
    high_min_bins: int = 0
    # L3 S2 ("cắt theo cửa"): for each door centre given in ``IncrementalRooms.doors``, cut the free space at the
    # narrowest point of the Voronoi graph within door_radius_m whose clearance is <= door_max_clear_m.
    door_cut: bool = False
    door_radius_m: float = 1.0
    door_max_clear_m: float = 0.75


def _otsu(img: np.ndarray) -> int:
    hist = np.bincount(img.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 0
    omega = np.cumsum(hist) / total
    mu = np.cumsum(hist * np.arange(256)) / total
    mu_t = mu[-1]
    with np.errstate(divide='ignore', invalid='ignore'):
        sigma_b = (mu_t * omega - mu) ** 2 / (omega * (1 - omega))
    sigma_b = np.nan_to_num(sigma_b)
    return int(np.argmax(sigma_b))


def _gauss1d(size: int, sigma: float) -> np.ndarray:
    x = np.arange(size) - (size - 1) / 2
    k = np.exp(-x ** 2 / (2 * sigma ** 2))
    return k / k.sum()


def _close_square(mask: np.ndarray, size: int) -> np.ndarray:
    m = mask.astype(np.uint8)
    m = ndimage.maximum_filter(m, size=size, mode='constant', cval=0)
    return ndimage.minimum_filter(m, size=size, mode='nearest').astype(bool)


def _norm255(x: np.ndarray) -> np.ndarray:
    m = float(x.max())
    return np.zeros(x.shape, np.float64) if m <= 0 else x * (255.0 / m)


def occupancy_map(wall_hist: np.ndarray, full_hist: np.ndarray, cfg: RoomSegConfig,
                  extra_walls: Optional[np.ndarray] = None) -> np.ndarray:
    """HOV-SG steps 1-3: the padded "full map" (True = wall or outside the seen area). ``extra_walls`` (same shape
    as the histograms; L3 S1 high vertical surfaces) are added to the walls skeleton."""
    res = cfg.resolution_m * cfg.downsample
    # 1. walls skeleton
    if cfg.wall_rule == 'hovsg':
        h = np.round(_norm255(wall_hist.astype(np.float64)))
        h = ndimage.gaussian_filter(h, HOVSG_RES / res, truncate=2.0)
        walls = h > cfg.hist_threshold * h.max() if h.max() > 0 else np.zeros(h.shape, bool)
    else:
        walls = wall_hist >= cfg.wall_min_hits
    if extra_walls is not None:
        walls = walls | extra_walls
    walls = np.pad(walls, PAD)
    walls = ndimage.binary_closing(walls, structure=ndimage.generate_binary_structure(2, 1), iterations=1)
    # 2. outside boundary (filled external contour of the seen area)
    f = np.round(_norm255(full_hist.astype(np.float64)))
    f = ndimage.gaussian_filter(f, 2 * HOVSG_RES / res, truncate=5.0)
    inside = np.pad(np.round(f) > 0, PAD)
    inside = _close_square(inside, _odd(13 * HOVSG_RES / res))   # = 3 closings with a 5x5 square at 5 cm
    inside = ndimage.binary_fill_holes(inside)
    # 3. full map
    full = walls | ~inside
    full = _close_square(full, _odd(5 * HOVSG_RES / res))        # = 2 closings with a 3x3 square at 5 cm
    return full


_CROSS = ndimage.generate_binary_structure(2, 1)


def _flood_dilate(labels: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """Reference implementation of ``_flood`` (whole-grid dilation per round; slow on large maps, kept for tests)."""
    lab = labels.copy()
    while True:
        grown = ndimage.grey_dilation(lab, footprint=_CROSS, mode='constant', cval=0)
        new = (lab == 0) & allowed & (grown > 0)
        if not new.any():
            return lab
        lab[new] = grown[new]


def _flood(labels: np.ndarray, allowed: np.ndarray, targets: Optional[np.ndarray] = None) -> np.ndarray:
    """Grow every label one 4-neighbour ring per round into unlabelled ``allowed`` cells (geodesic Voronoi; on a
    simultaneous arrival the larger label wins, deterministically). Returns a new array.

    Frontier BFS: each round only touches the cells labelled in the previous round, so the cost is linear in the
    number of cells (the reference ``_flood_dilate`` rescans the whole grid every round). Same result: a cell still
    unlabelled at round k can only have neighbours labelled at round k - 1. With ``targets`` the flood stops once
    every target cell is labelled (cells outside the targets may then stay unlabelled)."""
    lab = np.ascontiguousarray(labels).copy()
    h, w = lab.shape
    flat, allow = lab.ravel(), np.ascontiguousarray(allowed, dtype=bool).ravel()
    front = np.flatnonzero(flat > 0)
    targ = None if targets is None else np.ascontiguousarray(targets, dtype=bool).ravel()
    left = None if targ is None else int((targ & (flat == 0)).sum())
    while front.size and (left is None or left > 0):
        r, c = np.divmod(front, w)
        cand, vals = [], []
        for ok, off in ((r > 0, -w), (r < h - 1, w), (c > 0, -1), (c < w - 1, 1)):
            src = front[ok]
            n = src + off
            keep = (flat[n] == 0) & allow[n]
            cand.append(n[keep])
            vals.append(flat[src[keep]])
        n, v = np.concatenate(cand), np.concatenate(vals)
        if not n.size:
            break
        uniq, inv = np.unique(n, return_inverse=True)
        best = np.zeros(len(uniq), flat.dtype)
        np.maximum.at(best, inv, v)
        flat[uniq] = best
        front = uniq
        if targ is not None:
            left -= int(targ[uniq].sum())
    return lab


def _voronoi_graph(free: np.ndarray, dist: np.ndarray, ir: np.ndarray, ic: np.ndarray, min_clear_cells: float):
    """Generalised Voronoi graph of ``free`` (as in ``segment_voronoi`` step 1)."""
    sep = np.zeros(free.shape, np.float64)
    for dr, dc in ((0, 1), (1, 0)):
        a_r, a_c = ir[:free.shape[0] - dr, :free.shape[1] - dc], ic[:free.shape[0] - dr, :free.shape[1] - dc]
        b_r, b_c = ir[dr:, dc:], ic[dr:, dc:]
        d = np.hypot(a_r - b_r, a_c - b_c)
        sep[:free.shape[0] - dr, :free.shape[1] - dc] = np.maximum(sep[:free.shape[0] - dr, :free.shape[1] - dc], d)
    return free & (sep >= np.maximum(2.0, dist)) & (dist >= min_clear_cells)


def _cut_through(full: np.ndarray, dist: np.ndarray, ir: np.ndarray, ic: np.ndarray, idx, cut: np.ndarray) -> bool:
    """Critical line through free cell ``idx``: to its nearest obstacle and to the nearest obstacle on the other side
    (as in ``segment_voronoi`` step 3). Returns False when no opposite obstacle is found."""
    p = np.array(idx)
    f1 = np.array((ir[idx], ic[idx]))
    v1 = f1 - p
    rad = int(np.ceil(1.6 * dist[idx])) + 1
    r0, r1 = max(0, p[0] - rad), min(full.shape[0], p[0] + rad + 1)
    c0, c1 = max(0, p[1] - rad), min(full.shape[1], p[1] + rad + 1)
    orr, occ = np.nonzero(full[r0:r1, c0:c1])
    if not len(orr):
        return False
    v = np.stack([orr + r0 - p[0], occ + c0 - p[1]], 1).astype(np.float64)
    cosang = (v @ v1) / (np.linalg.norm(v, axis=1) * max(np.linalg.norm(v1), 1e-9) + 1e-9)
    opp = cosang < -0.17
    if not opp.any():
        return False
    j = np.argmin(np.where(opp, np.hypot(v[:, 0], v[:, 1]), np.inf))
    _line(cut, p, f1)
    _line(cut, p, p + v[j])
    return True


def door_cuts(full: np.ndarray, doors, cfg: RoomSegConfig) -> np.ndarray:
    """L3 S2: cut mask (same shape as ``full``) at the narrowest Voronoi point near each door.
    ``doors``: iterable of (row, col) cells of ``full`` (padded frame), possibly fractional or outside."""
    res = cfg.resolution_m * cfg.downsample
    cut = np.zeros(full.shape, bool)
    doors = [d for d in doors if 0 <= d[0] < full.shape[0] and 0 <= d[1] < full.shape[1]]
    if not doors:
        return cut
    free = ~full
    dist, (ir, ic) = ndimage.distance_transform_edt(free, return_indices=True)
    vor = _voronoi_graph(free, dist, ir, ic, cfg.vor_min_clearance_m / res)
    rad = cfg.door_radius_m / res
    maxc = cfg.door_max_clear_m / res
    k = int(np.ceil(rad))
    for dr, dc in doors:
        r, c = int(round(dr)), int(round(dc))
        r0, r1 = max(0, r - k), min(full.shape[0], r + k + 1)
        c0, c1 = max(0, c - k), min(full.shape[1], c + k + 1)
        rr, cc = np.mgrid[r0:r1, c0:c1]
        win = vor[r0:r1, c0:c1] & ((rr - dr) ** 2 + (cc - dc) ** 2 <= rad * rad) & (dist[r0:r1, c0:c1] <= maxc)
        if not win.any():
            continue
        dw = np.where(win, dist[r0:r1, c0:c1], np.inf)
        i, j = np.unravel_index(int(np.argmin(dw)), dw.shape)
        _cut_through(full, dist, ir, ic, (r0 + i, c0 + j), cut)
    return cut & free


def segment_hovsg(wall_hist: np.ndarray, full_hist: np.ndarray, cfg: RoomSegConfig,
                  extra_walls: Optional[np.ndarray] = None, doors=None) -> np.ndarray:
    """HOV-SG steps 1-5 on one (cropped) pair of histograms. Returns int32 labels of the same shape:
    0 = no room (walls / outside / background), 1..n = rooms. L3 options: ``extra_walls`` (S1 high vertical
    surfaces, histogram frame) and ``doors`` ((row, col) door cells in the histogram frame; used when
    ``cfg.door_cut``)."""
    if cfg.method == 'voronoi':
        return segment_voronoi(wall_hist, full_hist, cfg)
    res = cfg.resolution_m * cfg.downsample
    full = occupancy_map(wall_hist, full_hist, cfg, extra_walls)
    if cfg.door_cut and doors:
        full = full | door_cuts(full, [(r + PAD, c + PAD) for r, c in doors], cfg)
    # 4. seeds
    dist = ndimage.distance_transform_edt(~full)
    d8 = np.round(_norm255(dist)).astype(np.uint8)
    blur = ndimage.convolve1d(d8.astype(np.float64), _gauss1d(_odd(11 * HOVSG_RES / res), 10.0 * HOVSG_RES / res),
                              axis=1, mode='reflect')
    blur = np.round(blur).astype(np.uint8)
    seeds = blur > _otsu(blur)
    lab, n = ndimage.label(seeds, structure=np.ones((3, 3), bool))
    min_cells = (cfg.min_area_m / res) ** 2
    if n:
        areas = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        keep = np.flatnonzero(areas > min_cells) + 1
    else:
        keep = np.array([], int)
    markers = np.zeros(full.shape, np.int16)
    for i, k in enumerate(keep, 1):
        markers[lab == k] = i
    bg = len(keep) + 1
    markers[2:5, 2:5] = bg                  # background seed in the padded corner (HOV-SG: circle at (3, 3))
    # 5. watershed over the full map (walls high, free low)
    if cfg.flood == 'ift':
        ws = ndimage.watershed_ift(np.where(full, 255, 0).astype(np.uint8), markers)
    else:
        ws = _flood(markers.astype(np.int32), ~full)
        orphan = ~full & (ws == 0)                 # free cells no seed reaches without crossing a wall
        if orphan.any():
            ws = _flood(ws, np.ones(full.shape, bool), targets=orphan)
    ws = np.where((ws == bg) | full, 0, ws).astype(np.int32)
    return ws[PAD:-PAD, PAD:-PAD]


def _line(mask: np.ndarray, a, b) -> None:
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
    rr = np.round(np.linspace(a[0], b[0], n)).astype(int)
    cc = np.round(np.linspace(a[1], b[1], n)).astype(int)
    ok = (rr >= 0) & (rr < mask.shape[0]) & (cc >= 0) & (cc < mask.shape[1])
    mask[rr[ok], cc[ok]] = True


def segment_voronoi(wall_hist: np.ndarray, full_hist: np.ndarray, cfg: RoomSegConfig) -> np.ndarray:
    """Voronoi room segmentation (Bormann, Jordan, Li, Hampp, Hägele, "Room segmentation: Survey,
    implementation, and analysis", ICRA 2016; method of ipa_room_segmentation), re-implemented with scipy on
    the same occupancy map as HOV-SG (steps 1-3):

    1. generalised Voronoi graph of the free space: free cells whose two nearest obstacle points (feature
       transform of 4-neighbours) are far apart (separation >= clearance, i.e. obstacles on both sides);
    2. critical points: Voronoi cells whose clearance is the local minimum of the graph within
       ``vor_local_m``, at most ``vor_door_max_m`` and clearly narrower than the widest graph point within
       ``vor_context_m`` (a passage between two wider spaces);
    3. critical lines: from each critical point to its nearest obstacle on each side;
    4. rooms: connected free components after cutting; segments under ``vor_min_room_m2`` are merged into
       their neighbours, and the cut cells are filled, by flooding from the kept segments."""
    res = cfg.resolution_m * cfg.downsample
    full = occupancy_map(wall_hist, full_hist, cfg)
    free = ~full
    dist, (ir, ic) = ndimage.distance_transform_edt(free, return_indices=True)
    # 1. Voronoi graph
    sep = np.zeros(free.shape, np.float64)
    for dr, dc in ((0, 1), (1, 0)):
        a_r, a_c = ir[:free.shape[0] - dr, :free.shape[1] - dc], ic[:free.shape[0] - dr, :free.shape[1] - dc]
        b_r, b_c = ir[dr:, dc:], ic[dr:, dc:]
        d = np.hypot(a_r - b_r, a_c - b_c)
        sep[:free.shape[0] - dr, :free.shape[1] - dc] = np.maximum(sep[:free.shape[0] - dr, :free.shape[1] - dc], d)
    vor = free & (sep >= np.maximum(2.0, dist)) & (dist * res >= cfg.vor_min_clearance_m)
    # 2. critical points
    big = 1e9
    dv = np.where(vor, dist, big)
    local = ndimage.minimum_filter(dv, size=_odd(2 * cfg.vor_local_m / res), mode='constant', cval=big)
    widest = ndimage.maximum_filter(np.where(vor, dist, 0.0), size=_odd(2 * cfg.vor_context_m / res),
                                    mode='constant', cval=0.0)
    crit = vor & (dv <= local) & (dist * res <= cfg.vor_door_max_m) & (dist <= cfg.vor_narrow_ratio * widest)
    lab, n = ndimage.label(crit, structure=np.ones((3, 3), bool))
    cut = np.zeros(free.shape, bool)
    if n:
        for idx in ndimage.minimum_position(dist, lab, index=np.arange(1, n + 1)):
            p = np.array(idx)
            f1 = np.array((ir[idx], ic[idx]))
            v1 = f1 - p
            # nearest obstacle on the other side: within 1.6 x clearance, direction > 100 deg from f1
            rad = int(np.ceil(1.6 * dist[idx])) + 1
            r0, r1 = max(0, p[0] - rad), min(free.shape[0], p[0] + rad + 1)
            c0, c1 = max(0, p[1] - rad), min(free.shape[1], p[1] + rad + 1)
            orr, occ = np.nonzero(full[r0:r1, c0:c1])
            if not len(orr):
                continue
            v = np.stack([orr + r0 - p[0], occ + c0 - p[1]], 1).astype(np.float64)
            cosang = (v @ v1) / (np.linalg.norm(v, axis=1) * max(np.linalg.norm(v1), 1e-9) + 1e-9)
            opp = cosang < -0.17
            if not opp.any():
                continue
            j = np.argmin(np.where(opp, np.hypot(v[:, 0], v[:, 1]), np.inf))
            f2 = p + v[j]
            _line(cut, p, f1)
            _line(cut, p, f2)
    # 3-4. segments
    seg, m = ndimage.label(free & ~cut, structure=ndimage.generate_binary_structure(2, 1))
    markers = np.zeros(free.shape, np.int32)
    if m:
        areas = ndimage.sum(np.ones_like(seg), seg, index=np.arange(1, m + 1)) * res * res
        keep = np.flatnonzero(areas >= cfg.vor_min_room_m2) + 1
        lut = np.zeros(m + 1, np.int32)
        lut[keep] = np.arange(1, len(keep) + 1)
        markers = lut[seg]
    bg = int(markers.max()) + 1
    markers[2:5, 2:5] = bg
    if cfg.flood == 'ift':
        ws = ndimage.watershed_ift(np.where(full, 255, 0).astype(np.uint8), markers.astype(np.int16))
    else:
        ws = _flood(markers.astype(np.int32), ~full)
        orphan = ~full & (ws == 0)
        if orphan.any():
            ws = _flood(ws, np.ones(full.shape, bool), targets=orphan)
    ws = np.where((ws == bg) | full, 0, ws).astype(np.int32)
    return ws[PAD:-PAD, PAD:-PAD]


_POPCOUNT16 = np.array([bin(i).count('1') for i in range(1 << 16)], np.uint8)


class IncrementalRooms:
    """Running wall/seen histograms + HOV-SG segmentation on demand + persistent room IDs."""

    def __init__(self, cfg: Optional[RoomSegConfig] = None):
        self.cfg = cfg or RoomSegConfig()
        self.origin = None                  # world (x, y) of cell (0, 0) corner
        n = int(round(self.cfg.size_m / self.cfg.resolution_m))
        self.shape = (n, n)
        self.wall = np.zeros(self.shape, np.int32)
        self.full = np.zeros(self.shape, np.int32)
        self.labels = np.zeros(self.shape, np.int32)      # persistent room IDs, 0 = none
        # L3 S1: bit b set when a point fell into high bin b of the cell (None when off)
        nb = int(round((self.cfg.high_band_m[1] - self.cfg.high_band_m[0]) / self.cfg.high_bin_m))
        if self.cfg.high_min_bins > 0 and nb > 16:
            raise ValueError('high band holds at most 16 bins')
        self.high = np.zeros(self.shape, np.uint16) if self.cfg.high_min_bins > 0 else None
        self._high_bins = nb
        self.doors = ()                     # L3 S2: world (x, y) door centres, set by the owner of the scene graph
        self._next_id = 1
        self.revision = 0
        self.timing = dict(add_s=0.0, segment_s=[], frames=0)
        self._bbox = None                   # seen cells: (rmin, rmax, cmin, cmax), inclusive
        self._seg_box = None

    # ---------------------------------------------------------------- input
    def add_points(self, world: np.ndarray, base_z_m: float) -> None:
        """World points (N x 3, z up) seen from a base at height ``base_z_m``."""
        t0 = time.perf_counter()
        cfg = self.cfg
        if self.origin is None:
            c = np.median(world[:, :2], axis=0) if len(world) else np.zeros(2)
            self.origin = c - cfg.size_m / 2
        rel = world[:, 2] - base_z_m
        r = np.floor((world[:, 1] - self.origin[1]) / cfg.resolution_m).astype(np.int64)
        c = np.floor((world[:, 0] - self.origin[0]) / cfg.resolution_m).astype(np.int64)
        ok = (r >= 0) & (r < self.shape[0]) & (c >= 0) & (c < self.shape[1])
        seen = ok & (rel < cfg.full_top_m) & (rel > -cfg.floor_drop_m)
        wall = seen & (rel >= cfg.wall_band_m[0]) & (rel < cfg.wall_band_m[1])
        np.add.at(self.full, (r[seen], c[seen]), 1)
        if seen.any():
            rs, cs = r[seen], c[seen]
            b = (int(rs.min()), int(rs.max()), int(cs.min()), int(cs.max()))
            self._bbox = b if self._bbox is None else (min(b[0], self._bbox[0]), max(b[1], self._bbox[1]),
                                                       min(b[2], self._bbox[2]), max(b[3], self._bbox[3]))
        np.add.at(self.wall, (r[wall], c[wall]), 1)
        if self.high is not None:
            hb = np.floor((rel - cfg.high_band_m[0]) / cfg.high_bin_m).astype(np.int64)
            hi = ok & (hb >= 0) & (hb < self._high_bins)
            np.bitwise_or.at(self.high, (r[hi], c[hi]), np.left_shift(1, hb[hi]).astype(np.uint16))
        self.timing['add_s'] += time.perf_counter() - t0
        self.timing['frames'] += 1

    def add_depth(self, depth_m: np.ndarray, valid: np.ndarray, K: np.ndarray, T_world_camera: np.ndarray,
                  base_z_m: float, stride: int = 1, row0: int = 0, col0: int = 0) -> np.ndarray:
        """Back-project a (possibly already subsampled) depth image; ``stride``/``row0``/``col0`` give the
        pixel coordinates of its samples in the full image."""
        d = np.asarray(depth_m, np.float64)
        v = np.asarray(valid, bool) & (d > 0) & (d <= self.cfg.max_range_m)
        h, w = d.shape
        rows, cols = np.mgrid[0:h, 0:w]
        rows, cols = rows * stride + row0, cols * stride + col0
        K = np.asarray(K, np.float64)
        T = np.asarray(T_world_camera, np.float64)
        dv = d[v]
        cam = np.stack(((cols[v] - K[0, 2]) * dv / K[0, 0], (rows[v] - K[1, 2]) * dv / K[1, 1], dv), -1)
        world = cam @ T[:3, :3].T + T[:3, 3]
        self.add_points(world, base_z_m)
        return world

    # ---------------------------------------------------------------- segmentation
    def segment(self) -> np.ndarray:
        """Run HOV-SG on the seen bounding box and update the persistent labels. Returns ``labels``."""
        t0 = time.perf_counter()
        if self._bbox is None:
            return self.labels
        k = self.cfg.downsample
        r0, r1, c0, c1 = self._bbox
        r0, c0 = max(0, r0 - PAD) // k * k, max(0, c0 - PAD) // k * k
        r1 = min(self.shape[0] // k * k, -(-(r1 + PAD + 1) // k) * k)
        c1 = min(self.shape[1] // k * k, -(-(c1 + PAD + 1) // k) * k)

        def pool(a):
            a = a[r0:r1, c0:c1]
            return a.reshape(a.shape[0] // k, k, a.shape[1] // k, k).sum(axis=(1, 3))
        extra = None
        if self.high is not None:
            a = self.high[r0:r1, c0:c1]
            a = np.bitwise_or.reduce(np.bitwise_or.reduce(a.reshape(a.shape[0] // k, k, a.shape[1] // k, k), axis=3),
                                     axis=1)
            extra = _POPCOUNT16[a] >= self.cfg.high_min_bins
        doors = None
        if self.cfg.door_cut and len(self.doors):
            res = self.cfg.resolution_m
            doors = [(((y - self.origin[1]) / res - r0) / k - 0.5, ((x - self.origin[0]) / res - c0) / k - 0.5)
                     for x, y in self.doors]
        new = segment_hovsg(pool(self.wall), pool(self.full), self.cfg, extra, doors)   # coarse cells
        old = self.labels[r0:r1:k, c0:c1:k]                                      # labels are constant per block
        out = np.zeros_like(new)
        # greedy matching by overlap (IoU) from a contingency table, largest overlaps first
        m = new > 0
        if m.any():
            nv, ov = new[m].astype(np.int64), old[m].astype(np.int64)
            n_size = np.bincount(nv)
            o_all = old[old > 0].astype(np.int64)
            o_size = np.bincount(o_all, minlength=int(ov.max()) + 1) if len(o_all) else np.zeros(int(ov.max()) + 1, int)
            base = int(ov.max()) + 1
            codes, cnt = np.unique(nv * base + ov, return_counts=True)
            pairs = np.stack([codes // base, codes % base], 1)
            sel = pairs[:, 1] > 0
            pairs, cnt = pairs[sel], cnt[sel]
            iou = cnt / (n_size[pairs[:, 0]] + o_size[pairs[:, 1]] - cnt)
            assign, used = {}, set()
            for j in np.argsort(-iou):
                ni, oi = int(pairs[j, 0]), int(pairs[j, 1])
                if iou[j] < self.cfg.match_iou or ni in assign or oi in used:
                    continue
                assign[ni] = oi
                used.add(oi)
            lut = np.zeros(int(nv.max()) + 1, np.int32)
            for ni in np.unique(nv):
                if ni not in assign:
                    assign[int(ni)] = self._next_id
                    self._next_id += 1
                lut[ni] = assign[int(ni)]
            out[m] = lut[new[m]]
        if self._seg_box is not None:
            q0, q1, p0, p1 = self._seg_box
            self.labels[q0:q1, p0:p1] = 0
        self.labels[r0:r1, c0:c1] = np.repeat(np.repeat(out, k, axis=0), k, axis=1) if k > 1 else out
        self._seg_box = (r0, r1, c0, c1)
        self.revision += 1
        self.timing['segment_s'].append(time.perf_counter() - t0)
        return self.labels

    # ---------------------------------------------------------------- queries
    def cell(self, xy) -> Tuple[int, int]:
        res = self.cfg.resolution_m
        return (int(np.floor((xy[1] - self.origin[1]) / res)), int(np.floor((xy[0] - self.origin[0]) / res)))

    def room_at(self, xy) -> int:
        if self.origin is None:
            return 0
        r, c = self.cell(xy)
        if 0 <= r < self.shape[0] and 0 <= c < self.shape[1]:
            return int(self.labels[r, c])
        return 0

    def summary(self) -> Dict:
        seg = self.timing['segment_s']
        return dict(rooms=int(len(np.unique(self.labels)) - (1 if (self.labels == 0).any() else 0)),
                    revisions=self.revision, frames=self.timing['frames'],
                    add_ms_mean=round(1000 * self.timing['add_s'] / max(1, self.timing['frames']), 3),
                    segment_ms_median=round(1000 * float(np.median(seg)), 2) if seg else None,
                    segment_ms_p95=round(1000 * float(np.percentile(seg, 95)), 2) if seg else None)
