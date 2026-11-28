#!/bin/bash
# Runs inside the container. A file whose run is killed (memory or time) is
# compared again on its own, and only if that fails too, with
# --extended-analysis=false.
# Usage: compare.sh CORPUS_DIR LIST OUT
set -u
here=$(cd "$(dirname "$0")" && pwd); list=$2; out=$3
cd "$1" || exit 1
rm -rf "$out/diffs"; mkdir -p "$out/diffs"
tr '\n' '\0' < "$list" | xargs -0 -n1 -P3 bash -c '"$0/compare-one.sh" "$1" "$2"' "$here" "$out" > "$out/bash.first"
grep -v '^SKIP ' "$out/bash.first" > "$out/bash.results"
: > "$out/bash.reduced"
sed -n 's/^SKIP //p' "$out/bash.first" | while IFS= read -r f; do
  row=$("$here/compare-one.sh" "$out" "$f" < /dev/null)
  if [[ $row == SKIP* ]]; then
    echo "$f" >> "$out/bash.reduced"
    row=$("$here/compare-one.sh" "$out" "$f" --extended-analysis=false < /dev/null)
  fi
  echo "$row" >> "$out/bash.results"
done
