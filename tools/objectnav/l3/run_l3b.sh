#!/usr/bin/env bash
# L3b run (docs/objectnav/L3b-inroom-design.md): find skill v2g + room scope (in_room, option (d)) on LangMap
# room-level episodes, then SR/SPL at LangMap's 0.25 m (and the paper 0.1 m for reference) and, when a baseline run A
# (find-p2b, same split) is given, the paired comparison. Resumable: rerun the same command.
#   bash tools/objectnav/l3/run_l3b.sh <name> <dev|test> [limit] [baseline run name]
#     e.g.  bash tools/objectnav/l3/run_l3b.sh l3-l3b-dev40 dev "" l3-p2b-dev40
# test is a pre-registered gate: run it ONCE, after the L3b registration and freeze recorded in the journal.
set -u
cd "$(dirname "$0")/../../.." || exit 1
NAME=${1:?run name}; SPLIT=${2:?dev|test}; LIMIT=${3:-}; BASE=${4:-}
OUT=runs/objectnav/$NAME; CFG=${L3B_CFG:-configs/objectnav/find-l3b-v1.json}; HAB="$HOME/miniconda3/envs/habitat/bin/python"
FILTER='^\[[0-9:]+\]|^(I|W)[0-9]{4} |GL_|mesa-|no-layout|^Using |^Renderer|^OpenGL'
if pgrep -f "python.*(run_episodes|run_paper_episodes).py" >/dev/null; then echo "another ObjectNav run is active; stop"; exit 1; fi
if [ "$SPLIT" = test ] && [ ! -f runs/objectnav/l3-l3b-freeze/FROZEN.sha256 ]; then echo "test needs the L3b freeze first"; exit 1; fi
if [ "$SPLIT" = test ] && ! sha256sum -c --quiet runs/objectnav/l3-l3b-freeze/FROZEN.sha256; then echo "frozen files changed; stop"; exit 1; fi
mkdir -p "$OUT/provenance"
score() {   # <run dir> <radius m>
  local p="$1/score-${2}m"
  [ -f "$p-summary.json" ] || PYTHONPATH=src "$HAB" tools/objectnav/score_trajectories.py "$1/trajectories.jsonl" \
      --set langmap_room --split "$SPLIT" --success-m "$2" --out-prefix "$p" 2>&1 | grep -vE "$FILTER" | head -6
}
{
  echo "== $(date -Is) L3b run $NAME: langmap_room $SPLIT ${LIMIT:+limit $LIMIT} policy find config $CFG @ $(git rev-parse --short HEAD)"
  if [ ! -f "$OUT/provenance/untracked.sha256" ]; then
    git status --short > "$OUT/provenance/status.txt"; git diff HEAD > "$OUT/provenance/tracked.diff"
    git ls-files --others --exclude-standard -- src configs/objectnav tools/objectnav tests docs/objectnav \
      | sort | xargs -r sha256sum > "$OUT/provenance/untracked.sha256"
  fi
  echo "== 1. tests"
  PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_l3b_in_room.py tests/test_objectnav_find_skill.py \
      tests/test_l3_rooms_flood.py tests/test_objectnav_paper.py tests/test_objectnav_paper_b0.py 2>&1 | tail -1
  echo "== 2. run ($(date -Is))"
  .venv/bin/python tools/objectnav/run_paper_episodes.py --set langmap_room --split "$SPLIT" ${LIMIT:+--limit $LIMIT} \
      --run-id "$NAME" --out-dir "$OUT" --policy find --policy-config "$CFG"
  RC=$?; echo "== run exit $RC ($(date -Is))"
  [ "$RC" -eq 0 ] || { echo "run did not finish; rerun to resume"; exit "$RC"; }
  echo "== 3. score (LangMap 0.25 m; paper 0.1 m for reference)"
  score "$OUT" 0.25; score "$OUT" 0.1
  if [ -n "$BASE" ]; then
    echo "== 4. paired comparison with $BASE"
    score "runs/objectnav/$BASE" 0.25; score "runs/objectnav/$BASE" 0.1
    PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/l3b_compare.py --a "runs/objectnav/$BASE" --b "$OUT" --split "$SPLIT"
  fi
} 2>&1 | grep -vE "$FILTER" | tee -a "$OUT/REPORT.txt"
