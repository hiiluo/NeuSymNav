#!/usr/bin/env python3
"""Export a YOLOE-26 checkpoint to an end-to-end OpenVINO IR with the runtime taxonomy prompts baked in, exactly like the
26m runtime IR (.runtime/hydra_ws/artifacts/hydra-cpu-resolution-ab-00805-20261104/export_static_yoloe_openvino_e2e.py:
imgsz 640, batch 1, nms False, same exporter workaround), then write a detector profile copy that points at the new IR
with sha256 pins (journal L3-sequential 03/12, detector track D: larger YOLOE-26 models on replayed frames). CPU only.

  .runtime/detector26/bin/python tools/objectnav/l3/export_yoloe_ov.py --checkpoint local-assets/models/yoloe26-lx/yoloe-26l-seg.pt \
      --out .runtime/hydra_ws/artifacts/l3-yoloe26lx-20261203/26l --profile-out runs/objectnav/l1-detreplay/profile-26l.json
"""
import argparse, hashlib, json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
PROFILE = ROOT / 'configs/demo-00806.hydra-tour-slm.experimental.local.json'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--checkpoint', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--profile-out', required=True, type=Path)
    a = ap.parse_args()
    from neusymnav.contracts.observations import Taxonomy
    from neusymnav.perception.yoloe import YOLOEDetector
    from ultralytics.nn.tasks import BaseModel
    prof = json.loads(PROFILE.read_text())
    d = prof['detector']
    encoder, taxonomy = Path(d['encoder']['path']), Path(d['taxonomy']['path'])
    assert sha(encoder) == d['encoder']['sha256'] and sha(taxonomy) == d['taxonomy']['sha256']
    a.out.mkdir(parents=True, exist_ok=True)
    ckpt = a.out / a.checkpoint.name                       # the exporter writes the IR next to the checkpoint
    shutil.copy2(a.checkpoint, ckpt)
    det = YOLOEDetector(ckpt, encoder, Taxonomy.load(taxonomy), checkpoint_license='AGPL-3.0', imgsz=640,
                        max_detections=int(d['max_detections']), confidence_threshold=0.25, device='cpu')
    det._load()
    print('loaded', a.checkpoint.name, 'classes', len(det._model.names), flush=True)
    original_fuse = BaseModel.fuse

    def fuse_preserving_prompt_heads(self, verbose=True):
        targets = [m for m in self.modules() if getattr(m, 'end2end', False) and hasattr(m, 'fuse')]
        states = [m.end2end for m in targets]
        for m in targets:
            m.end2end = False
        try:
            return original_fuse(self, verbose=verbose)
        finally:
            for m, s in zip(targets, states):
                m.end2end = s
    BaseModel.fuse = fuse_preserving_prompt_heads
    try:
        t = time.perf_counter()
        result = Path(det._model.export(format='openvino', imgsz=640, batch=1, device='cpu', nms=False))
        print('exported', result, round(time.perf_counter() - t, 1), 's', flush=True)
    finally:
        BaseModel.fuse = original_fuse
    if result.is_file():
        result = result.parent
    xml = next(result.glob('*.xml')); binf = next(result.glob('*.bin'))
    meta = dict(checkpoint_sha256=sha(a.checkpoint), encoder_sha256=sha(encoder), taxonomy_sha256=sha(taxonomy),
                prompt_count=len(det._model.names), imgsz=640, export_format='OpenVINO IR', end2end_preserved=True,
                source=str(a.checkpoint), exporter_workaround='same as the 26m runtime IR')
    mp = a.out / 'end2end-metadata.json'; mp.write_text(json.dumps(meta, indent=2, sort_keys=True) + '\n')
    d = dict(d)
    d['checkpoint'] = dict(path=str(a.checkpoint.resolve()), sha256=sha(a.checkpoint))
    d['openvino_model'] = dict(path=str(xml.resolve()), sha256=sha(xml))
    d['openvino_bin'] = dict(path=str(binf.resolve()), sha256=sha(binf))
    d['openvino_metadata'] = dict(path=str(mp.resolve()), sha256=sha(mp))
    prof['detector'] = d
    a.profile_out.parent.mkdir(parents=True, exist_ok=True)
    a.profile_out.write_text(json.dumps(prof, indent=2) + '\n')
    print('profile ->', a.profile_out)


if __name__ == '__main__':
    main()
