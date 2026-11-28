#!/usr/bin/env python3
"""Compares the checker with `zsh -n` on every code chunk of zsh's own tests.

Usage: ztst.py WORKDIR   (needs zsh on the host; as root, zsh runs as nobody)

`zsh -n` still evaluates parts of some expansions, so a rejection is not always
a syntax error, and the tests may be newer than the installed zsh. Read the
differences before quoting a percentage.
"""
import collections, json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

WORK = os.path.abspath(sys.argv[1])
TESTS = os.path.join(WORK, 'zsh-main', 'zsh-src', 'Test')
OUT = os.path.join(WORK, 'out')
BINARY = os.path.join(WORK, 'bin', 'candidate')
UNPARSED = {1071, 1072, 1073, 1077}
CODE = re.compile(rb'[ \t]+[^ \t]')
DROP = (['setpriv', '--reuid=65534', '--regid=65534', '--clear-groups']
        if os.geteuid() == 0 else [])


def chunks(path):
    """Code chunks as Test/ztst.zsh reads them: runs of indented lines in %prep,
    %test and %clean. Lines starting with '#' are ignored everywhere."""
    with open(path, 'rb') as handle:
        lines = handle.read().split(b'\n')
    section, block, start = None, [], 0
    for number, line in enumerate(lines, 1):
        if line.startswith(b'#'):
            continue
        if section in (b'prep', b'test', b'clean') and CODE.match(line):
            start = start if block else number
            block.append(line)
            continue
        if block:
            yield start, block
            block = []
        header = re.match(rb'%(\w+)', line)
        if header:
            section = header[1]
    if block:
        yield start, block


def zsh_check(folder, name):
    done = subprocess.run(DROP + ['timeout', '10', 'zsh', '-f', '-n', './' + name],
                          cwd=folder, stdin=subprocess.DEVNULL, capture_output=True)
    return done.returncode, done.stderr.decode(errors='replace').strip()


def examine(job):
    folder, test, start, block = job
    name = f'{test}__{start:05d}.zsh'
    status, message = zsh_check(folder, name)
    done = subprocess.run(['timeout', '60', BINARY, '--norc', '-s', 'zsh', '-f', 'json1', './' + name],
                          cwd=folder, stdin=subprocess.DEVNULL, capture_output=True)
    row = {'test': test, 'line': start, 'zsh': 'accept' if status == 0 else 'reject',
           'zsh_message': message.split('\n')[0], 'codes': '', 'text': '', 'checker': 'failed'}
    if done.returncode > 1:
        return row
    # A crash exits with 1 too, with no JSON on stdout
    try:
        comments = json.loads(done.stdout.decode(errors='replace'))['comments']
    except (json.JSONDecodeError, KeyError):
        return row
    syntax = [c for c in comments
              if c['code'] in UNPARSED or (1000 <= c['code'] < 2000 and c['level'] == 'error')]
    if any(c['code'] in UNPARSED for c in syntax):
        row['checker'] = 'unreadable'
    else:
        row['checker'] = 'syntax-error' if syntax else 'ok'
    if syntax:
        row['codes'] = ' | '.join(f"{start + c['line'] - 1}:SC{c['code']} {c['message']}" for c in syntax)
        # the line the most specific message points at (SC1073 only names the construct)
        pick = next((c for c in syntax if c['code'] != 1073), syntax[0])
        if pick['line'] <= len(block):
            row['text'] = block[pick['line'] - 1].decode(errors='replace').strip()
    return row


folder = tempfile.mkdtemp(prefix='ztst-')
os.chmod(folder, 0o755)
for name, body, expected in (('good.zsh', b'if true; then :; fi\n', True),
                             ('bad.zsh', b'if true; then\n', False)):
    with open(os.path.join(folder, name), 'wb') as handle:
        handle.write(body)
    os.chmod(os.path.join(folder, name), 0o644)
    if (zsh_check(folder, name)[0] == 0) != expected:
        sys.exit(f'zsh -n gives an unexpected answer for {name}: {zsh_check(folder, name)}')

jobs, tests = [], sorted(f for f in os.listdir(TESTS) if f.endswith('.ztst'))
for test in tests:
    for start, block in chunks(os.path.join(TESTS, test)):
        path = os.path.join(folder, f'{test[:-5]}__{start:05d}.zsh')
        with open(path, 'wb') as handle:
            handle.write(b'\n'.join(block) + b'\n')
        os.chmod(path, 0o644)
        jobs.append((folder, test[:-5], start, block))

with ThreadPoolExecutor(max_workers=4) as pool:
    rows = list(pool.map(examine, jobs))

kept = os.path.join(OUT, 'ztst-chunks')
shutil.rmtree(kept, ignore_errors=True)
shutil.copytree(folder, kept)
shutil.rmtree(folder)

count = collections.Counter((r['zsh'], r['checker']) for r in rows)
accepted = sum(v for (z, _), v in count.items() if z == 'accept')
rejected = len(rows) - accepted
agree = count['accept', 'ok'] + count['reject', 'unreadable'] + count['reject', 'syntax-error']
version = subprocess.run(['zsh', '--version'], capture_output=True, text=True).stdout.strip()
summary = {
    'zsh_version': version,
    'test_files': len(tests),
    'chunks': len(rows),
    'zsh_accepts': accepted,
    'accepted_ok': count['accept', 'ok'],
    'accepted_syntax_error': count['accept', 'syntax-error'],
    'accepted_unreadable': count['accept', 'unreadable'],
    'zsh_rejects': rejected,
    'rejected_unreadable': count['reject', 'unreadable'],
    'rejected_syntax_error': count['reject', 'syntax-error'],
    'rejected_missed': count['reject', 'ok'],
    'checker_failed': count['accept', 'failed'] + count['reject', 'failed'],
    'agreement_percent': round(100 * agree / len(rows), 2),
    'zsh_accepts_with_messages': sum(r['zsh'] == 'accept' and bool(r['zsh_message']) for r in rows),
}
keys = ['test', 'line', 'zsh', 'checker', 'zsh_message', 'text', 'codes']
with open(os.path.join(OUT, 'ztst.tsv'), 'w', encoding='utf-8') as handle:
    handle.write('\t'.join(keys) + '\n')
    for r in rows:
        handle.write('\t'.join(str(r[k]).replace('\t', ' ').replace('\n', ' ') for k in keys) + '\n')
with open(os.path.join(OUT, 'ztst.json'), 'w') as handle:
    json.dump(summary, handle, indent=2)
    handle.write('\n')
print(json.dumps(summary, indent=2))
