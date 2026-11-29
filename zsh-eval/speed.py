#!/usr/bin/env python3
"""Side-by-side timing of two builds (criterion 7 of the plan).

Each file is checked in its own process, as in scan.sh, and the two builds alternate file by file
so that changes in the machine's load hit both. Absolute times move with that load; the ratio
between the builds is what this measures. Wall time uses a monotonic clock (the wall clock in WSL
can jump), CPU time and peak memory come from wait4. Needs Python 3.9 or newer.

  speed.py sample LIST OUT N
      the N paths of LIST with the smallest SHA-1, a fixed sample
  speed.py ab NAME BIN_A ARGS_A BIN_B ARGS_B CORPUS LIST
      runs BIN --norc ARGS -f gcc ./FILE with both builds on every file of LIST (relative to CORPUS);
      writes NAME.tsv (build, wall us, cpu us, peak KB, exit code, file) and NAME.json (totals)
"""
import hashlib
import json
import os
import signal
import sys
import threading
import time

LIMIT = 60  # seconds per run, as in scan.sh


def read_list(path):
    with open(path, encoding='utf-8', errors='surrogateescape') as f:
        return [line.rstrip('\n') for line in f if line.strip()]


def sample(listfile, out, n):
    paths = read_list(listfile)
    paths.sort(key=lambda p: hashlib.sha1(p.encode('utf-8', 'surrogateescape')).hexdigest())
    with open(out, 'w', encoding='utf-8', errors='surrogateescape') as o:
        o.writelines(p + '\n' for p in paths[:n])


def kill(pid):
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run(argv, actions):
    """Returns (wall_us, cpu_us, peak_kb, exit_code); the exit code is negative for a signal."""
    t0 = time.perf_counter_ns()
    pid = os.posix_spawn(argv[0], argv, os.environ, file_actions=actions)
    timer = threading.Timer(LIMIT, kill, (pid,))
    timer.start()
    _, status, usage = os.wait4(pid, 0)
    t1 = time.perf_counter_ns()
    timer.cancel()
    return ((t1 - t0) // 1000, int((usage.ru_utime + usage.ru_stime) * 1e6), usage.ru_maxrss,
            os.waitstatus_to_exitcode(status))


def ab(name, bin_a, args_a, bin_b, args_b, corpus, listfile):
    paths = read_list(listfile)
    null_r = os.open(os.devnull, os.O_RDONLY)
    null_w = os.open(os.devnull, os.O_WRONLY)
    actions = [(os.POSIX_SPAWN_DUP2, null_r, 0), (os.POSIX_SPAWN_DUP2, null_w, 1),
               (os.POSIX_SPAWN_DUP2, null_w, 2)]
    builds = (('A', os.path.abspath(bin_a), args_a.split()), ('B', os.path.abspath(bin_b), args_b.split()))
    tsv = os.path.abspath(name + '.tsv')
    out_json = os.path.abspath(name + '.json')
    rows = {}
    os.chdir(corpus)
    with open(tsv, 'w', encoding='utf-8', errors='surrogateescape') as o:
        for i, path in enumerate(paths):
            for build, binary, args in (builds if i % 2 == 0 else builds[::-1]):
                wall, cpu, peak, code = run([binary, '--norc', *args, '-f', 'gcc', './' + path], actions)
                o.write(f'{build}\t{wall}\t{cpu}\t{peak}\t{code}\t{path}\n')
                rows.setdefault(path, {})[build] = (wall, cpu, peak, code)
    ok = [r for r in rows.values() if all(r[b][3] in (0, 1) for b in 'AB')]
    if not ok:
        sys.exit(f'{name}: no file finished normally with both builds')
    total = {(b, k): sum(r[b][k] for r in ok) for b in 'AB' for k in (0, 1)}
    summary = {
        'a': bin_a, 'b': bin_b, 'args_a': args_a, 'args_b': args_b, 'list': listfile,
        'files': len(paths), 'files_compared': len(ok),
        'wall_seconds_a': round(total['A', 0] / 1e6, 1), 'wall_seconds_b': round(total['B', 0] / 1e6, 1),
        'wall_ratio': round(total['B', 0] / total['A', 0], 3),
        'cpu_seconds_a': round(total['A', 1] / 1e6, 1), 'cpu_seconds_b': round(total['B', 1] / 1e6, 1),
        'cpu_ratio': round(total['B', 1] / total['A', 1], 3),
        'peak_mb_a': round(max(r['A'][2] for r in ok) / 1024), 'peak_mb_b': round(max(r['B'][2] for r in ok) / 1024),
    }
    with open(out_json, 'w') as h:
        json.dump(summary, h, indent=2)
    os.close(null_r)
    os.close(null_w)
    print(f'{os.path.basename(name)}: wall {summary["wall_seconds_a"]} s -> {summary["wall_seconds_b"]} s '
          f'(B/A {summary["wall_ratio"]}), cpu B/A {summary["cpu_ratio"]}, '
          f'{summary["files_compared"]} of {summary["files"]} files compared')


def main():
    if len(sys.argv) == 5 and sys.argv[1] == 'sample':
        sample(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif len(sys.argv) == 9 and sys.argv[1] == 'ab':
        ab(*sys.argv[2:9])
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
