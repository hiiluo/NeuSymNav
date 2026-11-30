#!/usr/bin/env bash
# L2 final report run: the frozen L2 config v2g (configs/objectnav/find-iin-v2g.json) on all 1000 InstanceNav
# text episodes = dev160 (existing run iin-find-v2g-dev160-merged) + test840 (this script).
# RESUMABLE: power off at any time, then run the same command again; finished episodes are skipped
# (tools/objectnav/run_episodes.py), only the episode in progress is redone.
#
#   cd .runtime/worktrees/find-v5 && bash tools/objectnav/instance/l2_v2g_val1000.sh
#   NSNAV_WITH_NAIVE=1 bash tools/objectnav/instance/l2_v2g_val1000.sh   # + naive (v5, text ignored) on test840
#
# Steps (each skipped when already done):
#   0. freeze: sha256 of the code/configs/data the run depends on, written on the first start; every later
#      start must match, else stop (do not edit this worktree while the L2 report is unfinished)
#   1. equivalence gate: v2g on smoke12 from this worktree must reproduce the dev160 v2g trajectories
#      12/12 (tools/objectnav/skill/l1_gate.py); the dev160 part was run from older worktrees (find-attr, find-v3)
#   2. v2g on test840                     -> runs/objectnav/iin-find-v2g-test840
#   3. score dev160 + test840 = val1000   -> runs/objectnav/iin-find-v2g-val1000/REPORT.txt
#   4. (NSNAV_WITH_NAIVE=1) naive on test840 + val1000 score -> runs/objectnav/iin-naive-val1000/REPORT.txt
# Progress log: runs/objectnav/l2-v2g-val1000.log
set -u
cd "$(dirname "$0")/../../.." || exit 1
R=runs/objectnav; LOG=$R/l2-v2g-val1000.log; HAB="$HOME/miniconda3/envs/habitat/bin/python"
export NSNAV_SET=iin_text
say() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }
done_run() { grep -q '== run exit 0' "$R/$1/REPORT.txt" 2>/dev/null && grep -q '^DONE' "$R/$1/REPORT.txt"; }

# ---- 0. freeze
FREEZE=$R/l2-v2g-val1000.freeze.sha256
snapshot() {
  { git ls-files -co --exclude-standard -- src tools/objectnav/run_paper_episodes.py tools/objectnav/run_episodes.py \
        tools/objectnav/score_trajectories.py tools/objectnav/paper | grep -E '\.(py|sh)$'
    echo configs/objectnav/find-iin-v2g.json; echo configs/objectnav/paper-b3-v5.json
    echo configs/objectnav/splits/iin_text-val-test.json; echo configs/objectnav/splits/iin_text-val-smoke.json
    echo local-assets/models/b3/siglip2-base-patch16-224/instance_texts/iin_text-val.npz
  } | sort -u | xargs -r sha256sum
}
if [ ! -f "$FREEZE" ]; then
  snapshot > "$FREEZE"; say "freeze written: $(wc -l < "$FREEZE") files"
elif ! snapshot | cmp -s - "$FREEZE"; then
  say "STOP: code/config changed since the first start (diff below). Restore it or start a new report run."
  snapshot | diff "$FREEZE" - | head -20 | tee -a "$LOG"; exit 2
fi

run() {   # name config manifest
  mkdir -p "$R/$1"; cp -n "$3" "$R/$1/manifest.json"
  if ! done_run "$1"; then
    say "start/resume $1"
    bash tools/objectnav/paper/run_dev60.sh "$1" find "$2" >> "$LOG" 2>&1
    done_run "$1" || { say "$1 not finished (interrupted?) -> run this script again to resume"; exit 1; }
  fi
  say "done $1"
}

# ---- 1. equivalence gate
run iin-find-v2g-smoke12-check configs/objectnav/find-iin-v2g.json configs/objectnav/splits/iin_text-val-smoke.json
if ! python3 tools/objectnav/skill/l1_gate.py $R/iin-find-v2g-smoke12-check $R/iin-find-v2g-dev160-merged > $R/iin-find-v2g-smoke12-check/GATE.txt 2>&1; then
  say "STOP: v2g from this worktree does not reproduce dev160 v2g on smoke12 (see $R/iin-find-v2g-smoke12-check/GATE.txt)"; exit 3
fi
say "equivalence gate passed: $(tail -1 $R/iin-find-v2g-smoke12-check/GATE.txt)"

# ---- 2/3. v2g test840 and the val1000 report
score1000() {   # out dev_run test_run
  local OUT=$R/$1; mkdir -p "$OUT"
  cat "$R/$2/trajectories.jsonl" "$R/$3/trajectories.jsonl" > "$OUT/trajectories.jsonl"
  {
    echo "== $(date -Is) L2 val1000: dev run $2 + test run $3"
    for M in 0.1 0.25 1.0; do
      PYTHONPATH=src "$HAB" tools/objectnav/score_trajectories.py "$OUT/trajectories.jsonl" --set iin_text --split val \
        --success-m $M --out-prefix "$OUT/trajectories-$M" > /dev/null 2>&1 || echo "score $M failed"
    done
    cp "$OUT/trajectories-0.1-outcomes.jsonl" "$OUT/trajectories-outcomes.jsonl"      # names l2_compare.py reads
    cp "$OUT/trajectories-1.0-outcomes.jsonl" "$OUT/trajectories-1m-outcomes.jsonl"
    python3 - "$OUT" "$R/$2" "$R/$3" <<'EOF'
import json, sys
out, dev, test = sys.argv[1:]
ids = lambda p: {json.loads(l)['uid'] for l in open(p + '/trajectories.jsonl')}
dev_u, test_u = ids(dev), ids(test)
print('episodes: dev %d, test %d, overlap %d, total %d' % (len(dev_u), len(test_u), len(dev_u & test_u), len(dev_u | test_u)))
for m in ('0.1', '0.25', '1.0'):
    rows = [json.loads(l) for l in open('%s/trajectories-%s-outcomes.jsonl' % (out, m))]
    for name, us in (('dev160', dev_u), ('test840', test_u), ('val1000', dev_u | test_u)):
        rs = [r for r in rows if r['uid'] in us]
        n = len(rs)
        print('success %-4s m  %-8s n=%4d  SR %.3f  SPL %.3f  (500-step budget, no STOP: %d)' % (
            m, name, n, sum(r['success'] for r in rs) / n, sum(r['spl'] for r in rs) / n,
            sum(1 for r in rs if not r['called_stop'] and r['steps'] >= 500)))
print('Budget 500 steps. The 1 m standard of UniGoal/Context-Nav allows 1000 steps: only the budget-hit episodes')
print('above could change with 1000 steps (deterministic policy up to step 500).')
EOF
    echo "DONE ($(date -Is))"
  } 2>&1 | tee "$OUT/REPORT.txt"
}
run iin-find-v2g-test840 configs/objectnav/find-iin-v2g.json configs/objectnav/splits/iin_text-val-test.json
score1000 iin-find-v2g-val1000 iin-find-v2g-dev160-merged iin-find-v2g-test840
say "v2g val1000 report: $R/iin-find-v2g-val1000/REPORT.txt"

# ---- 4. optional naive baseline (NS off) on test840
if [ "${NSNAV_WITH_NAIVE:-0}" = 1 ]; then
  run iin-naive-test840 configs/objectnav/paper-b3-v5.json configs/objectnav/splits/iin_text-val-test.json
  score1000 iin-naive-val1000 iin-naive-dev160 iin-naive-test840
  PYTHONPATH=src .venv/bin/python tools/objectnav/instance/l2_compare.py $R/iin-find-v2g-val1000 --ref $R/iin-naive-val1000 \
    --out $R/iin-find-v2g-val1000/l2-compare-vs-naive.json > $R/iin-find-v2g-val1000/l2-compare-vs-naive.txt 2>&1
  say "naive val1000 + paired compare: $R/iin-find-v2g-val1000/l2-compare-vs-naive.txt"
fi
say "all done"
