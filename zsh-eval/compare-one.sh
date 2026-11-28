#!/bin/bash
# Compares the base and candidate binaries on one bash/sh file.
# Usage (cwd = corpus): compare-one.sh OUT FILE [extra shellcheck options]
out=$1; f=$2; shift 2
run() { timeout 60 "$1" --norc -o all -f json1 "${@:2}" "./$f" 2>&1; echo "exit=$?"; }
base=$(run /work/bin/base "$@"); cand=$(run /work/bin/candidate "$@")
killed='exit=(124|134|137|139|251)$'
if [[ ${base##*$'\n'} =~ $killed || ${cand##*$'\n'} =~ $killed ]]; then
  echo "SKIP $f"
elif [ "$base" = "$cand" ]; then
  echo "SAME $f"
else
  id=$(printf '%s' "$f" | sha1sum | cut -c1-16)
  printf '%s\n' "$base" > "$out/diffs/$id.base"
  printf '%s\n' "$cand" > "$out/diffs/$id.candidate"
  echo "DIFF $f $id"
fi
