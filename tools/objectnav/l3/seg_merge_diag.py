"""Segmentation diagnosis on P2b dev40 final snapshots (evaluator-only GT)."""
import sys, json, gzip, os, collections as C
from pathlib import Path
ROOT = Path(sys.argv[1]); RUN = ROOT / sys.argv[2]
sys.path.insert(0, str(ROOT / 'tools/objectnav/l3')); sys.path.insert(0, str(ROOT / 'src'))
import p2b_eval as PE
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
from neusymnav.objectnav.langmap_episodes import load_langmap_set
eps = {e.uid: e for e in load_langmap_set('langmap_room', 'dev', DEFAULT_HABITAT_DATA)}
GTD = ROOT / 'runs/objectnav/l3-p2b-gt'
SIG = 0.2   # an agent room "holds" a GT region if it contains >= 20% of the region's observed... of its cells
HALL = ('hall', 'hallway', 'corridor', 'entryway', 'foyer', 'stair')
st = C.Counter(); hall = []; tgt = C.Counter(); merges = C.Counter()
for line in open(RUN / 'trajectories.jsonl'):
    uid = json.loads(line)['uid']; ep = eps[uid]
    tag = ''.join(ch if ch.isalnum() or ch in '_.-' else '_' for ch in uid)
    rec = json.load(gzip.open(RUN / 'evidence' / (tag + '.p2b.json.gz'))); snap = rec['snapshots'][-1]
    sf = next(n[:-8] for n in os.listdir(GTD) if n.endswith(ep.scene_short + '.json.gz'))
    gt = json.load(gzip.open(GTD / (sf + '.json.gz')))
    z = snap['robot_z']
    G = {g: PE.cells_of(r['grid'])[1] for g, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z) < PE.LEVEL_DZ}
    A = PE.cells_of(snap['grid']); A.pop(0, None)
    seen = set().union(*A.values()) if A else set()
    O = {g for g, cs in G.items() if len(cs & seen) >= PE.COVER * len(cs)}
    lab = lambda g: gt['regions'][g]['label']
    # per agent room: which observed GT regions it holds (>= SIG of that region's cells, or >= SIG of the agent room)
    holds = {a: [g for g in O if len(A[a] & G[g]) >= SIG * min(len(G[g]), len(A[a]))] for a in A}
    for a, gs in holds.items():
        st['agent_rooms'] += 1
        if len(gs) >= 2:
            st['merged_agent_rooms'] += 1
            merges[' + '.join(sorted(lab(g) for g in gs))] += 1
        if not gs: st['agent_rooms_no_gt'] += 1
    for g in O:
        st['gt_observed'] += 1
        owners = [a for a in A if g in holds[a]]
        if not owners: st['gt_not_held'] += 1; kind = 'none'
        elif any(len(holds[a]) >= 2 for a in owners): st['gt_merged'] += 1; kind = 'merged'
        elif len(owners) >= 2: st['gt_split'] += 1; kind = 'split'
        else: st['gt_clean'] += 1; kind = 'clean'
        if any(h in lab(g).lower() for h in HALL):
            best = max(owners, key=lambda a: len(A[a] & G[g])) if owners else None
            sh = PE.cell_shape(A[best]) if best is not None else None
            hall.append((uid.split('/', 2)[2], lab(g), kind, round(gt['regions'][g]['elong'], 2), None if sh is None else round(sh['elong'], 2),
                         None if sh is None else round(sh['area'], 1), len(holds[best]) if best is not None else 0))
    ro = gt['region_of']
    T = {ro[o] for o in ep.target_object_ids if o in ro} & O
    for g in T:
        owners = [a for a in A if g in holds[a]]
        k = 'none' if not owners else 'merged' if any(len(holds[a]) >= 2 for a in owners) else 'split' if len(owners) >= 2 else 'clean'
        tgt[k] += 1
print('agent rooms %d: holding >=2 GT regions (merged) %d (%.0f%%), holding none %d' % (
    st['agent_rooms'], st['merged_agent_rooms'], 100 * st['merged_agent_rooms'] / st['agent_rooms'], st['agent_rooms_no_gt']))
n = st['gt_observed']
print('observed GT regions %d: clean %.0f%%  merged %.0f%%  split %.0f%%  not held %.0f%%' % (
    n, 100 * st['gt_clean'] / n, 100 * st['gt_merged'] / n, 100 * st['gt_split'] / n, 100 * st['gt_not_held'] / n))
print('target regions:', dict(tgt))
WALLED=("bathroom","bedroom","closet","office","toilet","laundry","utility")
w=sum(c for k,c in merges.items() if any(x in k.lower() for x in WALLED)); print("merged agent rooms containing a walled room type: %d / %d" % (w, sum(merges.values())))
print('hallway-like GT regions (uid, label, kind, GT elong, agent elong, agent area, #GT in agent room):')
[print('  ', h) for h in hall]
