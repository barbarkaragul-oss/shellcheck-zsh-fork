#!/bin/bash
# Runs inside the container: analyses every listed file as zsh, one process per file.
# Usage: scan.sh BINARY CORPUS_DIR LIST OUT_PREFIX
set -u
bin=$1; list=$3; out=$4
cd "$2" || exit 1
: > "$out.gcc"; : > "$out.timeouts"
start=$(date +%s)
while IFS= read -r f; do
  timeout 60 "$bin" --norc -s zsh -f gcc "./$f" >> "$out.gcc" 2>&1
  status=$?
  [ "$status" -le 1 ] || echo "$status $f" >> "$out.timeouts"
done < "$list"
echo $(( $(date +%s) - start )) > "$out.seconds"
