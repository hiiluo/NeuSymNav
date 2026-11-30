import collections as C, glob, gzip, json, os, re, sys, math
ROOT=os.path.expanduser('~/dl/langmap'); tax=json.load(open(sys.argv[1])); cats=set(tax['categories']); alias=tax['aliases']
excl=set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(ROOT+'/README.hf.md').read()))
def strict(c): c=c.lower(); return c in cats or alias.get(c) in cats
def head(c):
    c=c.lower()
    if strict(c): return True
    w=c.split()[-1]; return w in cats or alias.get(w) in cats
cnt=C.Counter(); near=C.Counter()
for f in sorted(glob.glob(ROOT+'/annotations/*.json.gz')):
    sf=os.path.basename(f)[:-8]; d=json.load(gzip.open(f)); goals={g['object_id']:g for g in d['goals']}
    objlvl={}
    for e in d['episodes_by_object_level']: objlvl.setdefault(e['object_category'],set()).update(e['target_object_ids'])
    for lvl in ('object','room','region','instance'):
        for e in d['episodes_by_%s_level'%lvl]:
            if '%s_%s_%d'%(sf,lvl,e['episode_id']) in excl: continue
            c=e.get('object_category') or goals[e['target_object_ids'][0]]['object_category']
            cnt[(lvl,'n')]+=1; cnt[(lvl,'head')]+=head(c)
            if lvl in ('room','region','instance'):
                T=set(e['target_object_ids']); A=(objlvl.get(c,set())|T)
                D=A-T
                if not D: continue
                s=e['start_position']
                def dist(i):
                    vps=goals[i]['view_points'] if i in goals else []
                    pts=[vp['agent_state']['position'] for vp in vps] or ([goals[i]['position']] if i in goals else [])
                    pts=[p for p in pts if abs(p[1]-s[1])<1.0] or pts
                    return min(math.dist(p,s) for p in pts) if pts else 1e9
                dt=min(dist(i) for i in T); dd=min(dist(i) for i in D)
                near[(lvl,'n')]+=1; near[(lvl,'distractor_nearer')]+=dd<dt
for lvl in ('object','room','region','instance'):
    print('%-8s head-noun coverage %d/%d (%.1f%%)'%(lvl,cnt[(lvl,'head')],cnt[(lvl,'n')],100*cnt[(lvl,'head')]/cnt[(lvl,'n')]))
for lvl in ('room','region','instance'):
    n=near[(lvl,'n')]; print('%-8s tasks with distractor %d; nearest instance (euclid, same floor) is a distractor: %d (%.1f%%)'%(lvl,n,near[(lvl,'distractor_nearer')],100*near[(lvl,'distractor_nearer')]/n))
