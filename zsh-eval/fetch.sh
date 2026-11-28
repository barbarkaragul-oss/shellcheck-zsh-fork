#!/usr/bin/env bash
# Clones every corpus repository at the commit pinned in corpus.lock.
# Usage: fetch.sh WORKDIR
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1
grep -v '^#' "$HERE/corpus.lock" | while read -r group dir url sha; do
  [ "$group" = base ] && continue
  dest="$WORK/$group/$dir"
  if [ -d "$dest/.git" ] && [ "$(git -C "$dest" rev-parse HEAD)" = "$sha" ]; then continue; fi
  free_kb=$(df -Pk "$WORK" | awk 'NR==2{print $4}')
  [ "$free_kb" -gt 2097152 ] || { echo "fetch: less than 2 GB free, stopping" >&2; exit 1; }
  rm -rf "$dest"
  git init -q "$dest"
  git -C "$dest" remote add origin "$url"
  git -C "$dest" fetch -q --depth 1 origin "$sha" < /dev/null
  git -C "$dest" -c advice.detachedHead=false checkout -q FETCH_HEAD
  [ "$(git -C "$dest" rev-parse HEAD)" = "$sha" ] || { echo "fetch: wrong commit in $dir" >&2; exit 1; }
  echo "fetched $group/$dir"
done
