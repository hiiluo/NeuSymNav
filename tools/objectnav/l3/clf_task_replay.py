import sys, json, gzip, os, math, collections as C
from pathlib import Path
L3=Path('.').resolve(); sys.path.insert(0,str(L3/'tools/objectnav/l3')); sys.path.insert(0,str(L3/'src'))
import clf_replay as R, room_type_oracle_v2 as V2
from p2b_eval import LEVEL_DZ, cell_shape, cells_of, locate
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
from neusymnav.objectnav.langmap_episodes import load_langmap_set
eps={e.uid:e for e in load_langmap_set('langmap_room','dev',DEFAULT_HABITAT_DATA)}
LAB={'chair':'chair','bed':'bed','sofa':'sofa','toilet':'toilet','tv_monitor':'television','plant':'plant'}
clfs={k:RoomTypeV3.load('configs/objectnav/kb/nssearch-kb-v2.json','configs/taxonomy-v1.json','configs/objectnav/l3/room-alias-v1.json',**v) for k,v in (('V0',{}),('EV3',dict(ev_min_views=3)))}
run=Path('runs/objectnav/l3-p2b-dev40'); gts={}; ORD='RDA'
res={k:[] for k in clfs}
for line in open(run/'trajectories.jsonl'):
    uid=json.loads(line)['uid']; ep=eps[uid]; ok=V2.kb_types(ep.room_name)
    tag=''.join(ch if ch.isalnum() or ch in '_.-' else '_' for ch in uid)
    snap=json.load(gzip.open(run/'evidence'/(tag+'.p2b.json.gz')))['snapshots'][-1]
    sf=next(n for n in os.listdir('runs/objectnav/l3-p2b-gt') if n.endswith(ep.scene_short+'.json.gz'))
    gt=gts.setdefault(sf,json.load(gzip.open('runs/objectnav/l3-p2b-gt/'+sf)))
    z=snap['robot_z']; ro=gt['region_of']
    T={ro[o] for o in ep.target_object_ids if o in ro}
    G={rid:cells_of(r['grid'])[1] for rid,r in gt['regions'].items() if r.get('grid') and abs(r['floor_z']-z)<LEVEL_DZ}
    A=cells_of(snap['grid']); A.pop(0,None)
    ao={c:a for a,cs in A.items() for c in cs}; go={c:g for g,cs in G.items() for c in cs}
    objs=[dict(name=o[0],center=(o[1],o[2]),views=int(o[4])) for o in snap['objects'] if abs(o[3]-z)<LEVEL_DZ]
    room=[locate(o['center'],ao,0.5) for o in objs]
    for k,clf in clfs.items():
        good=[];bad=[]
        for i,c in enumerate(objs):
            if c['name']!=LAB.get(ep.langmap_category): continue
            a=locate(c['center'],ao,1.0)
            if a is None: continue
            ev=[dict(o,keep=(j==i)) for j,o in enumerate(objs) if j==i or (room[j]==a and math.dist(o['center'],c['center'])<=2.5)]
            d=max((clf.score(ev,cell_shape(A[a]))['decision'][t] for t in ok),key=ORD.index)
            g=locate(c['center'],go,0.0)
            (good if g in T else bad).append(d)
        res[k].append((uid.split('dev/')[1],good,bad))
for k in clfs:
    r=res[k]; n=len(r)
    tg=[x for x in r if x[1]]
    print(k,'tasks',n,'| có ứng viên đúng phòng:',len(tg),
      ' -> có A đúng %d, chỉ D %d, toàn R %d'%(sum('A' in g for _,g,_ in tg),sum('A' not in g and 'D' in g for _,g,_ in tg),sum(set(g)=={'R'} for _,g,_ in tg)),
      '| tác vụ có ứng viên sai phòng được A: %d / %d'%(sum('A' in b for _,_,b in r),sum(bool(b) for _,_,b in r)),
      '| ứng viên sai phòng A %d R %d D %d'%tuple(sum(b.count(x) for _,_,b in r) for x in 'ARD'))
for (u,g0,b0),(_,g1,b1) in zip(res['V0'],res['EV3']):
    if (g0,b0)!=(g1,b1): print('  ',u,'đúng',''.join(g0),'->',''.join(g1),' sai',''.join(b0),'->',''.join(b1))
