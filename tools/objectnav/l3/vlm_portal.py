#!/usr/bin/env python3
"""H3: ask Qwen3-VL-2B "which room is beyond this opening?" for every through-portal crop (REPLAY / EVALUATOR side,
offline, CPU; journal L3-sequential 03/12 night pre-registration). No semantic GT is read here.

Model: Qwen3-VL-2B-Instruct Q4_K_M + mmproj F16 (local-assets/models/qwen3-vl/gguf-52d6c8f, rev 52d6c8f, SHA-256 checked),
llama.cpp llama-server (CPU build of .runtime/room-slm), temperature 0, fixed prompt. Resumable.

  .venv/bin/python -I tools/objectnav/l3/vlm_portal.py --images runs/objectnav/l3-layout/peek/vlm_crops \
      --out runs/objectnav/l3-layout/H3_VLM_ANSWERS.jsonl
"""
import argparse, base64, hashlib, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

REPO = Path('/home/kiettran05/Desktop/test_Room_segmentation/NeuSymNav')
MODEL = REPO / 'local-assets/models/qwen3-vl/gguf-52d6c8f/Qwen3VL-2B-Instruct-Q4_K_M.gguf'
MMPROJ = REPO / 'local-assets/models/qwen3-vl/gguf-52d6c8f/mmproj-Qwen3VL-2B-Instruct-F16.gguf'
SHA = {MODEL: '089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae',
       MMPROJ: 'c3d5afbef5287953acd57b4043d2269456e5761a4eaccb3b71b062996970aea5'}
SERVER = REPO / '.runtime/room-slm/llama.cpp/build/bin/llama-server'
PROMPT = ('This image shows a view through a doorway or opening. Which type of room is beyond it? Answer with exactly one of: '
          'bedroom, bathroom, kitchen, living room, dining room, office, hallway, laundry room, unknown.')
LABELS = {'bedroom': 'bedroom', 'bathroom': 'bathroom', 'kitchen': 'kitchen', 'living room': 'living_room',
          'dining room': 'dining_room', 'office': 'office', 'hallway': 'hallway', 'laundry room': 'utility', 'unknown': None}


def parse(text):
    t = text.strip().lower()
    hits = [(t.find(k), k) for k in LABELS if k in t]
    return LABELS[min(hits)[1]] if hits else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--images', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threads', type=int, default=8); ap.add_argument('--port', type=int, default=9951)
    a = ap.parse_args()
    for p, h in SHA.items():
        assert hashlib.sha256(p.read_bytes()).hexdigest() == h, 'SHA mismatch %s' % p
    done = {json.loads(l)['key'] for l in open(a.out)} if os.path.exists(a.out) else set()
    imgs = sorted(p for p in Path(a.images).glob('*.jpg') if p.stem not in done)
    print('images to ask: %d (done %d)' % (len(imgs), len(done)), flush=True)
    if not imgs:
        return
    srv = subprocess.Popen(['nice', '-n', '10', str(SERVER), '-m', str(MODEL), '--mmproj', str(MMPROJ), '-t', str(a.threads),
                            '-c', '4096', '--host', '127.0.0.1', '--port', str(a.port), '--reasoning-budget', '0'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = 'http://127.0.0.1:%d' % a.port
    try:
        for _ in range(120):
            try:
                if json.loads(urllib.request.urlopen(url + '/health', timeout=2).read()).get('status') == 'ok': break
            except Exception:
                pass
            time.sleep(1)
        else:
            raise SystemExit('llama-server did not start')
        with open(a.out, 'a') as fo:
            t0 = time.time()
            for i, p in enumerate(imgs):
                b64 = base64.b64encode(p.read_bytes()).decode()
                body = dict(messages=[dict(role='user', content=[
                    dict(type='image_url', image_url=dict(url='data:image/jpeg;base64,' + b64)),
                    dict(type='text', text=PROMPT)])], temperature=0, max_tokens=8, seed=0)
                req = urllib.request.Request(url + '/v1/chat/completions', data=json.dumps(body).encode(),
                                             headers={'Content-Type': 'application/json'})
                ts = time.time()
                txt = json.loads(urllib.request.urlopen(req, timeout=300).read())['choices'][0]['message']['content']
                fo.write(json.dumps(dict(key=p.stem, answer=txt, label=parse(txt), s=round(time.time() - ts, 2))) + '\n'); fo.flush()
                if i % 25 == 0:
                    print('%d/%d %.1f s/img last=%r' % (i + 1, len(imgs), (time.time() - t0) / (i + 1), txt), flush=True)
    finally:
        srv.terminate(); srv.wait(timeout=30)


if __name__ == '__main__':
    main()
