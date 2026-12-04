#!/usr/bin/env bash
# Freeze P2b (docs/objectnav/L3-plan.md §10.8, journal L3-sequential "Bản đăng ký trước P2b"): after the dev runs,
# before the single LangMap TEST run. Writes runs/objectnav/l3-p2b-freeze/FROZEN.sha256 (+ git HEAD, status, diff).
# run_p2b.sh <name> test refuses to start without this file or when any listed file changed.
# Refuses to overwrite an existing freeze (a new freeze = a new registration in the journal).
#   bash tools/objectnav/l3/freeze_p2b.sh
set -eu
cd "$(dirname "$0")/../../.."
OUT=runs/objectnav/l3-p2b-freeze
if [ -e "$OUT/FROZEN.sha256" ]; then echo "already frozen: $OUT/FROZEN.sha256 (delete only with a new registration)"; exit 1; fi
FILES=(
  # runtime: policy, recorder, room segmentation, episodes, runner
  src/neusymnav/objectnav/l3/p2b.py
  src/neusymnav/objectnav/langmap_episodes.py
  src/neusymnav/objectnav/episodes.py
  src/neusymnav/objectnav/paper/b0.py
  src/neusymnav/objectnav/paper/b3/policy.py
  src/neusymnav/objectnav/skill/find.py
  src/neusymnav/objectnav/skill/spec.py
  src/neusymnav/objectnav/skill/predicates.py
  src/neusymnav/objectnav/skill/scene_objects.py
  src/neusymnav/objectnav/paper/b4/rooms.py
  src/neusymnav/objectnav/paper/b4/scene_graph.py
  tools/objectnav/run_paper_episodes.py
  tools/objectnav/l3/run_p2b.sh
  configs/objectnav/find-iin-v2g.json
  configs/objectnav/paper-hm3d-v1.json
  configs/objectnav/goal-categories-v1.json
  configs/objectnav/splits/iin_text-val-dev.json
  # classifier v3 (frozen values of P2a'') and its inputs
  tools/objectnav/l3/room_type_v3_core.py
  tools/objectnav/l3/room_type_oracle_v3.py
  tools/objectnav/l3/room_type_oracle_v2.py
  tools/objectnav/l3/region_footprint.py
  configs/objectnav/kb/nssearch-kb-v2.json
  configs/taxonomy-v1.json
  configs/objectnav/l3/room-alias-v1.json
  # evaluator and its GT (evaluator-only)
  tools/objectnav/l3/p2b_eval.py
  tools/objectnav/l3/p2b_gt.py
  runs/objectnav/l3-room-type-oracle-v2/object_centres.json
)
for f in "${FILES[@]}"; do [ -f "$f" ] || { echo "missing $f"; exit 1; }; done
GT=$(ls runs/objectnav/l3-p2b-gt/*.json.gz | sort)
[ -n "$GT" ] || { echo "no P2b GT in runs/objectnav/l3-p2b-gt"; exit 1; }
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_l3_p2b.py tests/test_objectnav_b4_rooms.py \
    tests/test_l3_rooms_flood.py tests/test_l3b_in_room.py tests/test_objectnav_find_skill.py \
    tests/test_objectnav_paper.py tests/test_objectnav_paper_b0.py | tail -1
mkdir -p "$OUT"
sha256sum "${FILES[@]}" $GT > "$OUT/FROZEN.sha256"
git rev-parse HEAD > "$OUT/head.txt"; git status --short > "$OUT/status.txt"; git diff HEAD > "$OUT/tracked.diff"
echo "frozen $(wc -l < "$OUT/FROZEN.sha256") files at $(date -Is) -> $OUT/FROZEN.sha256"
