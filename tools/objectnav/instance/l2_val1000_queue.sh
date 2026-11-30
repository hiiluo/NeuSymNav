#!/usr/bin/env bash
# L2 report run on all 1000 InstanceNav text episodes (dev160 + test840). Resumable: rerun the same command.
#   bash tools/objectnav/instance/l2_val1000_queue.sh
# 1. wait for the anchor_explore queue (iin-find-v2ga-dev160) if it still runs; finish it if it was interrupted
# 2. keep/drop rule written before the result (journal L2, 29/11): keep v2ga when, vs v2g on dev160,
#    net SR@0.1 m >= +3 and net SR@1 m >= 0; else the L2 config stays v2g
# 3. run the kept config on test840 (configs/objectnav/splits/iin_text-val-test.json)
# 4. score dev160 + test840 = val1000 at 0.1 m, 0.25 m and 1 m (500-step budget) -> runs/objectnav/<name>/REPORT.txt
set -u
cd "$(dirname "$0")/../../.." || exit 1
R=runs/objectnav; LOG=$R/l2-val1000-queue.log; HAB="$HOME/miniconda3/envs/habitat/bin/python"
export NSNAV_SET=iin_text
say() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }

while pgrep -f l2_anchor_queue.sh >/dev/null; do sleep 300; done
if ! grep -q '== run exit 0' $R/iin-find-v2ga-dev160/REPORT.txt 2>/dev/null; then
  say "resume iin-find-v2ga-dev160"
  bash tools/objectnav/paper/run_dev60.sh iin-find-v2ga-dev160 find configs/objectnav/find-iin-v2ga.json >> "$LOG" 2>&1
  grep -q '== run exit 0' $R/iin-find-v2ga-dev160/REPORT.txt || { say "iin-find-v2ga-dev160 did not finish; rerun"; exit 1; }
fi
CMP=$R/iin-find-v2ga-dev160/l2-compare-vs-v2g.json
if [ ! -f "$CMP" ]; then
  PYTHONPATH=src .venv/bin/python tools/objectnav/instance/l2_compare.py $R/iin-find-v2ga-dev160 \
    --ref $R/iin-find-v2g-dev160-merged --out "$CMP" > "${CMP%.json}.txt" 2>&1 || { say "compare failed"; exit 1; }
fi
read -r N01 N1 < <(python3 -c "import json; d=json.load(open('$CMP')); print(d['paired_0.1m']['net'], d['paired_1m']['net'])")
if [ "$N01" -ge 3 ] && [ "$N1" -ge 0 ]; then V=v2ga; DEV=iin-find-v2ga-dev160; else V=v2g; DEV=iin-find-v2g-dev160-merged; fi
say "gate: v2ga vs v2g net SR@0.1m $N01, SR@1m $N1 -> L2 config $V (dev run $DEV)"

TEST=iin-find-$V-test840
mkdir -p $R/$TEST
cp -n configs/objectnav/splits/iin_text-val-test.json $R/$TEST/manifest.json
if ! grep -q '== run exit 0' $R/$TEST/REPORT.txt 2>/dev/null || ! grep -q '^DONE' $R/$TEST/REPORT.txt; then
  say "start/resume $TEST"
  bash tools/objectnav/paper/run_dev60.sh $TEST find configs/objectnav/find-iin-$V.json >> "$LOG" 2>&1
  grep -q '== run exit 0' $R/$TEST/REPORT.txt || { say "$TEST did not finish; rerun this script to resume"; exit 1; }
fi
say "done $TEST"

OUT=$R/iin-find-$V-val1000; mkdir -p $OUT
cat $R/$DEV/trajectories.jsonl $R/$TEST/trajectories.jsonl > $OUT/trajectories.jsonl
{
  echo "== $(date -Is) L2 val1000: config $V; dev run $DEV + test run $TEST"
  echo "gate: v2ga vs v2g net SR@0.1m $N01, SR@1m $N1"
  for M in 0.1 0.25 1.0; do
    PYTHONPATH=src "$HAB" tools/objectnav/score_trajectories.py $OUT/trajectories.jsonl --set iin_text --split val \
      --success-m $M --out-prefix $OUT/trajectories-$M > /dev/null || echo "score $M failed"
  done
  python3 - "$OUT" "$R/$DEV" "$R/$TEST" <<'EOF'
import json, sys
out, dev, test = sys.argv[1:]
dev_u = {json.loads(l)['uid'] for l in open(dev + '/trajectories.jsonl')}
test_u = {json.loads(l)['uid'] for l in open(test + '/trajectories.jsonl')}
print('episodes: dev %d, test %d, overlap %d' % (len(dev_u), len(test_u), len(dev_u & test_u)))
for m in ('0.1', '0.25', '1.0'):
    rows = [json.loads(l) for l in open('%s/trajectories-%s-outcomes.jsonl' % (out, m))]
    for name, us in (('dev160', dev_u), ('test840', test_u), ('val1000', dev_u | test_u)):
        rs = [r for r in rows if r['uid'] in us]
        n = len(rs)
        sr = sum(r['success'] for r in rs) / n
        spl = sum(r['spl'] for r in rs) / n
        budget = sum(1 for r in rs if not r['called_stop'] and r['steps'] >= 500)
        print('success %-4s m  %-8s n=%4d  SR %.3f  SPL %.3f  (500-step budget hit, no STOP: %d)' % (m, name, n, sr, spl, budget))
print('Note: the 1 m standard of UniGoal/Context-Nav allows 1000 steps; the budget-hit episodes are the only ones')
print('a 1000-step run could change (the policy is deterministic up to step 500).')
EOF
  echo "DONE ($(date -Is))"
} 2>&1 | tee $OUT/REPORT.txt
say "queue done -> $OUT/REPORT.txt"
