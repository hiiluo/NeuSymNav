#!/usr/bin/env python3
"""HM3D semantic instances -> world-frame boxes (EVALUATOR-ONLY: semantic ground truth).

Habitat leaves ``semantic_scene.objects[i].aabb`` empty for HM3D, so boxes come from the annotated
mesh itself: ``<scene>.semantic.glb`` colours every vertex with its instance colour and
``<scene>.semantic.txt`` maps colour -> (id, raw name, region). The glb stores the colour linear
(ushort); the annotation hex is its sRGB encoding (checked 26/11/2026: 508/509 colours of 4ok3usBNeis
match exactly, the last is background). The glb vertices are z-up (no node transforms in HM3D v0.2);
Habitat loads the scene rotated so that habitat (x, y, z) = glb (x, z, -y). Boxes are returned in the
Habitat world frame of the episodes (y up). Fixed 29/11/2026: until then boxes were returned in the
glb frame, read as y-up; check: 1000/1000 IIN goal positions inside their converted box vs 12/1000
before (journal L2, 29/11). Needs numpy only.

    python3 tools/objectnav/instance/hm3d_instances.py <scene>.semantic.glb [--id 8]

Used by offline studies (anchor_study.py); never imported by runtime code.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

_DTYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
_NORM = {5121: 255.0, 5123: 65535.0}


def _read_glb(path: Path):
    data = Path(path).read_bytes()
    magic, _, _ = struct.unpack('<III', data[:12])
    if magic != 0x46546C67:
        raise ValueError('%s is not a glb file' % path)
    chunks, off = {}, 12
    while off < len(data):
        n, kind = struct.unpack('<II', data[off:off + 8])
        chunks[kind] = data[off + 8:off + 8 + n]
        off += 8 + n
    return json.loads(chunks[0x4E4F534A]), chunks.get(0x004E4942, b'')


def _accessor(gltf, binary, idx):
    acc = gltf['accessors'][idx]
    view = gltf['bufferViews'][acc['bufferView']]
    dtype, width = _DTYPES[acc['componentType']], _WIDTH[acc['type']]
    start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = view.get('byteStride') or width * np.dtype(dtype).itemsize
    if stride != width * np.dtype(dtype).itemsize:
        raise ValueError('interleaved buffer views are not supported')
    arr = np.frombuffer(binary, dtype=dtype, count=acc['count'] * width, offset=start).reshape(-1, width)
    if acc.get('normalized'):
        arr = arr.astype(np.float64) / _NORM[acc['componentType']]
    return arr


def _srgb8(linear):
    x = np.clip(linear, 0.0, 1.0)
    return np.rint(np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055) * 255).astype(np.int64)


def read_annotations(txt: Path) -> dict:
    """hex colour (upper case) -> dict(id, name, region)."""
    out = {}
    for line in Path(txt).read_text().splitlines()[1:]:
        if not line.strip():
            continue
        oid, colour, rest = line.split(',', 2)
        name, region = rest.rsplit(',', 1)
        out[colour.strip().upper()] = dict(id=int(oid), name=name.strip().strip('"'), region=int(region))
    return out


def instance_boxes(semantic_glb: Path) -> dict:
    """semantic id -> dict(name, region, min[3], max[3], n_vertices), Habitat world frame."""
    glb = Path(semantic_glb)
    ann = read_annotations(glb.with_suffix('.txt'))
    gltf, binary = _read_glb(glb)
    if any(k in nd for nd in gltf['nodes'] for k in ('matrix', 'rotation', 'translation', 'scale')):
        raise ValueError('%s has node transforms; not handled' % glb)
    acc = {}
    for mesh in gltf['meshes']:
        for prim in mesh['primitives']:
            pos = _accessor(gltf, binary, prim['attributes']['POSITION']).astype(np.float64)
            col = _srgb8(_accessor(gltf, binary, prim['attributes']['COLOR_0'])[:, :3])
            key = (col[:, 0] << 16) | (col[:, 1] << 8) | col[:, 2]
            for k in np.unique(key):
                sel = pos[key == k]
                lo, hi, n = acc.get(int(k), (None, None, 0))
                lo = sel.min(0) if lo is None else np.minimum(lo, sel.min(0))
                hi = sel.max(0) if hi is None else np.maximum(hi, sel.max(0))
                acc[int(k)] = (lo, hi, n + len(sel))
    out = {}
    for k, (lo, hi, n) in acc.items():
        a = ann.get('%06X' % k)
        if a is None:
            continue                       # unannotated colour (background)
        hlo = np.array([lo[0], lo[2], -hi[1]])          # glb z-up -> habitat y-up: (x, z, -y)
        hhi = np.array([hi[0], hi[2], -lo[1]])
        out[a['id']] = dict(name=a['name'], region=a['region'], min=hlo.round(4).tolist(), max=hhi.round(4).tolist(),
                            n_vertices=int(n), frame='habitat_y_up')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('semantic_glb', type=Path)
    ap.add_argument('--id', type=int)
    a = ap.parse_args(argv)
    boxes = instance_boxes(a.semantic_glb)
    print('%d instances' % len(boxes))
    if a.id is not None:
        print(json.dumps(boxes[a.id]))


if __name__ == '__main__':
    sys.exit(main())
