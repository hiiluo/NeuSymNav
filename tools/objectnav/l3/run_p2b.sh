#!/usr/bin/env bash
# L3 P2b run (docs/objectnav/L3-plan.md §10.8): find skill v2g + passive room/object recorder on LangMap room-level
# episodes, then the offline evaluator. Resumable: rerun the same command (finished episodes are skipped).
#   bash tools/objectnav/l3/run_p2b.sh <name> <dev|test> [limit]
#     e.g.  bash tools/objectnav/l3/run_p2b.sh l3-p2b-smoke3 dev 3
#           bash tools/objectnav/l3/run_p2b.sh l3-p2b-dev40 dev
# test is the pre-registered gate: run it ONCE, only after the freeze (FROZEN.sha256) recorded in the journal.
# Writes runs/objectnav/<name>/REPORT.txt and P2B_REPORT_<split>.txt.
set -u
cd "$(dirname "$0")/../../.." || exit 1
NAME=${1:?run name}; SPLIT=${2:?dev|test}; LIMIT=${3:-}
OUT=runs/objectnav/$NAME; CFG=configs/objectnav/find-iin-v2g.json
FILTER='^\[[0-9:]+\]|^(I|W)[0-9]{4} |GL_|mesa-|no-layout|^Using |^Renderer|^OpenGL'
if pgrep -f "python.*(run_episodes|run_paper_episodes).py" >/dev/null; then echo "another ObjectNav run is active; stop"; exit 1; fi
if [ "$SPLIT" = test ] && [ ! -f runs/objectnav/l3-p2b-freeze/FROZEN.sha256 ]; then echo "test needs the freeze first"; exit 1; fi
if [ "$SPLIT" = test ] && ! sha256sum -c --quiet runs/objectnav/l3-p2b-freeze/FROZEN.sha256; then echo "frozen files changed; stop"; exit 1; fi
mkdir -p "$OUT/provenance"
{
  echo "== $(date -Is) P2b run $NAME: langmap_room $SPLIT ${LIMIT:+limit $LIMIT} policy find-p2b config $CFG @ $(git rev-parse --short HEAD)"
  if [ ! -f "$OUT/provenance/untracked.sha256" ]; then
    git status --short > "$OUT/provenance/status.txt"; git diff HEAD > "$OUT/provenance/tracked.diff"
    git ls-files --others --exclude-standard -- src configs/objectnav tools/objectnav tests docs/objectnav \
      | sort | xargs -r sha256sum > "$OUT/provenance/untracked.sha256"
  fi
  echo "== 1. tests"
  PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_l3_p2b.py tests/test_objectnav_b4_rooms.py tests/test_l3_rooms_flood.py \
      tests/test_objectnav_paper.py tests/test_objectnav_paper_b0.py 2>&1 | tail -1
  echo "== 2. run ($(date -Is))"
  .venv/bin/python tools/objectnav/run_paper_episodes.py --set langmap_room --split "$SPLIT" ${LIMIT:+--limit $LIMIT} \
      --run-id "$NAME" --out-dir "$OUT" --policy find-p2b --policy-config "$CFG"
  RC=$?; echo "== run exit $RC ($(date -Is))"
  [ "$RC" -eq 0 ] || { echo "run did not finish; rerun to resume"; exit "$RC"; }
  echo "== 3. P2b evaluation (offline, evaluator-only GT)"
  [ -d runs/objectnav/l3-p2b-gt ] || .venv/bin/python -I tools/objectnav/l3/p2b_gt.py --langmap ~/dl/langmap \
      --hm3d-val "$HOME/Desktop/test_Room_segmentation/Rebuild_3DScene_OccuSG/artifacts/habitat_data/versioned_data/hm3d-0.2/hm3d/val" \
      --centres runs/objectnav/l3-room-type-oracle-v2/object_centres.json --out runs/objectnav/l3-p2b-gt
  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/p2b_eval.py --run "$OUT" --split "$SPLIT" --gt runs/objectnav/l3-p2b-gt \
      --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json --alias configs/objectnav/l3/room-alias-v1.json
  echo "== eval exit $? ($(date -Is))"
} 2>&1 | grep -vE "$FILTER" | tee -a "$OUT/REPORT.txt"
