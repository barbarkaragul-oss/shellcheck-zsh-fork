#!/usr/bin/env bash
# One command for every number: fetch pinned corpora, build, test, measure, report.
# Usage: zsh-eval/run.sh [fetch lists build test zsh bash report]   (default: all)
#        zsh-eval/run.sh ztst   compare with `zsh -n` (needs zsh here, and a built candidate)
#        zsh-eval/run.sh candidate ...   rebuild only the candidate, reusing the base build
# Environment: WORK (output directory), CABAL_CACHE, MEM (4g), CPUS (3)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/.." && pwd)
WORK=${WORK:-$REPO/../zsh-eval-work}
mkdir -p "$WORK/bin" "$WORK/out"; WORK=$(cd "$WORK" && pwd)
CABAL=${CABAL_CACHE:-$WORK/cabal}; mkdir -p "$CABAL"
MEM=${MEM:-4g}; CPUS=${CPUS:-3}
IMAGE=haskell:9.6.6
BASE=$(awk '$1=="base"{print $4}' "$HERE/corpus.lock")

need_space() {
  local free_kb; free_kb=$(df -Pk "$WORK" | awk 'NR==2{print $4}')
  [ "$free_kb" -gt 2097152 ] || { echo "less than 2 GB free, stopping" >&2; exit 1; }
}
box() { # box CPUS [docker options] -- command
  local cpus=$1; shift
  local options=(); while [ "$1" != -- ]; do options+=("$1"); shift; done; shift
  docker run --rm --memory="$MEM" --memory-swap="$MEM" --cpus="$cpus" "${options[@]}" "$IMAGE" "$@"
}
build() { # build SOURCE_DIR NAME
  need_space
  # cabal update must not run in the read-only source directory
  box "$CPUS" -v "$1:/src:ro" -v "$CABAL:/root/.cabal" -v "$WORK:/work" -w /work -- bash -ec "
    cabal update > /work/out/cabal-update-$2.log 2>&1
    cd /src
    cabal build --builddir=/work/dist-$2 exe:shellcheck > /work/out/build-$2.log 2>&1
    cp \"\$(cabal list-bin --builddir=/work/dist-$2 exe:shellcheck)\" /work/bin/$2" || {
      echo "build of $2 failed:" >&2
      tail -n 20 "$WORK/out/build-$2.log" "$WORK/out/cabal-update-$2.log" >&2 || true
      exit 1
    }
}

stage_fetch() { "$HERE/fetch.sh" "$WORK"; }
stage_lists() { python3 -I "$HERE/lists.py" "$WORK"; }
stage_build() {
  build "$REPO" candidate
  rm -rf "$WORK/base-src"; mkdir -p "$WORK/base-src"
  git -C "$REPO" cat-file -e "$BASE^{commit}" 2>/dev/null ||
    git -C "$REPO" fetch -q https://github.com/koalaman/shellcheck "$BASE"
  git -C "$REPO" archive "$BASE" | tar -x -C "$WORK/base-src"
  build "$WORK/base-src" base
  git -C "$REPO" rev-parse HEAD > "$WORK/out/candidate.commit"
}
stage_candidate() {
  [ -x "$WORK/bin/base" ] || { echo "no base build yet, run the build stage" >&2; exit 1; }
  build "$REPO" candidate
  git -C "$REPO" rev-parse HEAD > "$WORK/out/candidate.commit"
}
stage_test() {
  need_space
  local status=0
  box "$CPUS" -v "$REPO:/src:ro" -v "$CABAL:/root/.cabal" -v "$WORK:/work" -w /src -- \
    bash -c 'cabal test --builddir=/work/dist-candidate > /work/out/test.log 2>&1' || status=$?
  echo "$status" > "$WORK/out/tests.status"
}
stage_zsh() {
  local name
  for name in zsh-main zsh-holdout; do
    box 2 --network none -v "$HERE:/eval:ro" -v "$WORK:/work" -- \
      bash /eval/scan.sh /work/bin/candidate "/work/$name" "/work/$name.list" "/work/out/$name"
  done
}
stage_bash() {
  box "$CPUS" --network none -v "$HERE:/eval:ro" -v "$WORK:/work" -- \
    bash /eval/compare.sh /work/bash /work/bash.list /work/out
}
stage_report() { python3 -I "$HERE/report.py" "$WORK"; }
stage_ztst() { python3 -I "$HERE/ztst.py" "$WORK"; }

stages=("$@"); [ ${#stages[@]} -gt 0 ] || stages=(fetch lists build test zsh bash report)
for stage in "${stages[@]}"; do
  echo "== $stage $(date -u +%H:%M:%S)"
  "stage_$stage"
done
