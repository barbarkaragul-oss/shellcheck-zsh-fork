#!/usr/bin/env python3
"""Summarises a run and compares it with baseline.json. Usage: report.py WORKDIR"""
import json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.abspath(sys.argv[1])
OUT = os.path.join(WORK, 'out')
UNPARSED = {'SC1071', 'SC1072', 'SC1073', 'SC1077'}
DIAG = re.compile(r'^\./(.*?):(\d+):\d+: \w+: .*\[(SC\d+)\]$')


def lines(path):
    with open(path, errors='replace') as h:
        return h.read().splitlines()


def exists(name):
    return os.path.exists(os.path.join(OUT, name))


result, notes = {}, {}
for key, name in (('zsh_main', 'zsh-main'), ('zsh_holdout', 'zsh-holdout')):
    if not exists(name + '.seconds'):
        continue
    diags = [m.groups() for m in map(DIAG.match, lines(f'{OUT}/{name}.gcc')) if m]
    result[key + '_files'] = len(lines(f'{WORK}/{name}.list'))
    result[key + '_unparsed'] = len({f for f, _, c in diags if c in UNPARSED})
    result[key + '_diagnostics'] = len(diags)
    notes[key + '_seconds'] = int(lines(f'{OUT}/{name}.seconds')[0])
    notes[key + '_failed_runs'] = len(lines(f'{OUT}/{name}.timeouts'))
    notes[key + '_unparsed_files'] = sorted({f for f, _, c in diags if c in UNPARSED})
    if key == 'zsh_main':
        found = {(f, line, c) for f, line, c in diags}
        known = [l.split('\t') for l in lines(f'{HERE}/known-findings.tsv') if l]
        missing = [k for k in known if (k[0], k[1], k[2]) not in found]
        result['known_findings_flagged'] = len(known) - len(missing)
        notes['known_findings_missing'] = [' '.join(k[:3]) for k in missing]

if exists('bash.results'):
    rows = [l.split(' ') for l in lines(f'{OUT}/bash.results')]
    different = [r for r in rows if r[0] == 'DIFF']
    only_1008 = 0
    for r in different:
        sides = []
        for side in ('base', 'candidate'):
            text = open(f'{OUT}/diffs/{r[-1]}.{side}', errors='replace').read()
            body, status = text.rstrip('\n').rsplit('\n', 1)
            comments = json.loads(body)['comments']
            sides.append(([c for c in comments if c['code'] != 1008], status))
        only_1008 += sides[0] == sides[1]
    result['bash_files'] = len(lines(f'{WORK}/bash.list'))
    result['bash_identical'] = sum(r[0] == 'SAME' for r in rows)
    result['bash_different'] = len(different)
    result['bash_different_only_sc1008'] = only_1008
    notes['bash_not_compared'] = result['bash_files'] - len(rows) + sum(r[0] == 'SKIP' for r in rows)
    notes['bash_reduced_analysis'] = lines(f'{OUT}/bash.reduced')

if exists('tests.status'):
    result['tests'] = 'PASS' if lines(f'{OUT}/tests.status') == ['0'] else 'FAIL'

# Side-by-side timing (speed stage). Reported, not compared: only the ratios are meaningful.
if exists('speed.commits'):
    notes['speed_commits'] = lines(f'{OUT}/speed.commits')
for name in ('speed-zsh-main', 'speed-bash'):
    if exists(name + '.json'):
        with open(f'{OUT}/{name}.json') as h:
            speed = json.load(h)
        notes[name.replace('-', '_')] = {k: speed[k] for k in (
            'wall_seconds_a', 'wall_seconds_b', 'wall_ratio', 'cpu_ratio', 'peak_mb_a', 'peak_mb_b',
            'files_compared')}

with open(f'{HERE}/baseline.json') as h:
    baseline = json.load(h)
rows, ok = [], True
for key, expected in baseline.items():
    actual = result.get(key, 'not run')
    ok &= actual == expected
    rows.append(f'| {key} | {expected} | {actual} | {"ok" if actual == expected else "DIFFERS"} |')
text = '\n'.join(['| measure | baseline | this run | |', '|---|---|---|---|'] + rows)
text += '\n\n' + json.dumps(notes, indent=2) + '\n'
with open(f'{OUT}/summary.md', 'w') as h:
    h.write(text)
with open(f'{OUT}/summary.json', 'w') as h:
    json.dump({'result': result, 'notes': notes, 'matches_baseline': ok}, h, indent=2)
print(text)

# A fresh random sample for judging false alarms by hand: report.py WORKDIR SEED [SIZE]
if len(sys.argv) > 2 and exists('zsh-main.gcc'):
    seed, size = int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 100
    pool = sorted(l for l in lines(f'{OUT}/zsh-main.gcc')
                  if (m := DIAG.match(l)) and m[3] not in UNPARSED and 'README' not in m[1])
    sample = random.Random(seed).sample(pool, size)
    with open(f'{OUT}/sample-{seed}.txt', 'w') as h:
        h.write('\n'.join(sample) + '\n')
    print(f'sample written: out/sample-{seed}.txt ({size} of {len(pool)})')

sys.exit(0 if ok else 1)
