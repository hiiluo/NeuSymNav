import collections as C, gzip, json, glob, os, re, csv, sys
sys.path.insert(0,'tools/objectnav/l3'); from room_type_oracle import kb_types
pred={(r['scene'],r['region']):(r['pred_O1'],r['n_kb_objects']) for r in map(json.loads,open('runs/objectnav/l3-room-type-oracle/regions_O1.jsonl'))}
root=os.path.expanduser('~/dl/langmap'); excl=set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root+'/README.hf.md').read()))
V='/home/kiettran05/Desktop/test_Room_segmentation/Rebuild_3DScene_OccuSG/artifacts/habitat_data/versioned_data/hm3d-0.2/hm3d/val'
why=C.Counter(); byroom=C.Counter(); n_room=C.Counter()
for f in sorted(glob.glob(root+'/annotations/*.json.gz')):
    sf=os.path.basename(f)[:-8]; sc=sf.split('-')[1]; d=json.load(gzip.open(f))
    sem={}
    for line in open('%s/%s/%s.semantic.txt'%(V,sf,sc)).read().splitlines()[1:]:
        p=next(csv.reader([line])); sem[int(p[0])]=int(p[3])
    for e in d['episodes_by_room_level']:
        if '%s_room_%d'%(sf,e['episode_id']) in excl: continue
        ok=kb_types(e['room_name'])
        if not ok: continue
        n_room[e['room_name']]+=1
        regs=['region_%d'%sem[int(o.rsplit('_',1)[1])] for o in e['target_object_ids']]
        ps=[pred.get((sf,r),(None,0)) for r in regs]
        if any(p[0] in ok for p in ps): continue
        byroom[e['room_name']]+=1
        if all(p[1]==0 for p in ps): why['all target regions have no KB-object evidence']+=1
        else: why['wrong type: '+','.join(sorted({str(p[0]) for p in ps if p[1]}))]+=1
print('misses by reason:', why.most_common(12))
print('miss rate by room_name:', {k:'%d/%d'%(byroom[k],n_room[k]) for k in n_room})
