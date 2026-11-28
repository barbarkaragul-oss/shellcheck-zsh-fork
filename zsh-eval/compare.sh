#!/bin/bash
# Runs inside the container. Files whose full analysis is killed (memory or time)
# are compared again one at a time with --extended-analysis=false.
# Usage: compare.sh CORPUS_DIR LIST OUT
set -u
here=$(cd "$(dirname "$0")" && pwd); list=$2; out=$3
cd "$1" || exit 1
rm -rf "$out/diffs"; mkdir -p "$out/diffs"
tr '\n' '\0' < "$list" | xargs -0 -n1 -P3 bash -c '"$0/compare-one.sh" "$1" "$2"' "$here" "$out" > "$out/bash.first"
grep -v '^SKIP ' "$out/bash.first" > "$out/bash.results"
: > "$out/bash.reduced"
sed -n 's/^SKIP //p' "$out/bash.first" | while IFS= read -r f; do
  echo "$f" >> "$out/bash.reduced"
  "$here/compare-one.sh" "$out" "$f" --extended-analysis=false >> "$out/bash.results"
done
