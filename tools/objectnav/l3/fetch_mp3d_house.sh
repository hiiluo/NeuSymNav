#!/usr/bin/env bash
# Download only MP3D house_segmentations.zip for every scan (user approved 29/11; Matterport ToS accepted by the user).
# Same URLs as the official download_mp.py (python2, not run). Resumable: finished zips (valid `unzip -tq`) are skipped.
#   setsid nohup bash tools/objectnav/l3/fetch_mp3d_house.sh ~/dl/mp3d/house_segmentations [order.txt] >> <log> 2>&1 < /dev/null &
# Optional order.txt: scan ids in download order (e.g. train first). Default: scans.txt order.
# Safe to kill / power off at any time: an unfinished .part is resumed with curl -C - on the next run.
set -u
OUT=${1:?output dir}
ORDER=${2:-}
BASE=https://kaldir.vc.cit.tum.de/matterport/v1
mkdir -p "$OUT"
curl -fsSL --retry 5 -o "$OUT/scans.txt" "$BASE/scans.txt" || { echo "scans.txt failed"; exit 1; }
n=0; fail=0
while read -r id; do
  [ -z "$id" ] && continue
  n=$((n+1)); f="$OUT/v1/scans/$id/house_segmentations.zip"; mkdir -p "$(dirname "$f")"
  if [ -s "$f" ] && unzip -tq "$f" > /dev/null 2>&1; then echo "[$n] $id ok (cached)"; continue; fi
  # server often closes mid-transfer (curl 18) and DNS flaps (curl 6): resume the .part up to 40 times
  ok=0
  for try in $(seq 1 40); do
    if curl -fsSL --retry 5 --retry-all-errors --retry-delay 10 -C - -o "$f.part" "$BASE/scans/$id/house_segmentations.zip"; then ok=1; break; fi
    rc=$?; [ $rc -eq 22 ] && break   # HTTP error (e.g. 416 when .part is complete or 404): stop retrying
    echo "  $id try $try rc=$rc, resume in 15 s"; sleep 15
  done
  [ $ok -eq 0 ] && [ -s "$f.part" ] && unzip -tq "$f.part" > /dev/null 2>&1 && ok=1
  if [ $ok -eq 1 ] && mv "$f.part" "$f" && unzip -tq "$f" > /dev/null 2>&1; then
    echo "[$n] $id ok $(stat -c %s "$f")"
  else
    echo "[$n] $id FAILED"; fail=$((fail+1))
  fi
done < "${ORDER:-$OUT/scans.txt}"
( cd "$OUT" && find v1 -name house_segmentations.zip | sort | xargs sha256sum > SHA256SUMS.txt )
echo "DONE scans=$n failed=$fail $(du -sh "$OUT" | cut -f1)"
