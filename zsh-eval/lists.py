#!/usr/bin/env python3
"""Builds the file lists of the three corpora. Usage: lists.py WORKDIR"""
import hashlib, os, re, sys
from fnmatch import fnmatchcase

WORK = os.path.abspath(sys.argv[1])


def files(root):
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x != '.git')
        for name in sorted(names):
            p = os.path.join(d, name)
            if os.path.isfile(p) and not os.path.islink(p):
                yield os.path.relpath(p, root).replace(os.sep, '/')


def read(path, limit):
    with open(path, 'rb') as h:
        return h.read(limit)


def first_line(data):
    return data.split(b'\n', 1)[0]


def foreign_shebang(line):
    return line.startswith(b'#!') and b'zsh' not in line


def zsh_main(root):
    def selected(p):
        top, name = p.split('/', 1)[0], p.rsplit('/', 1)[-1]
        if top == 'ohmyzsh':
            return (name.endswith(('.zsh', '.zsh-theme')) or fnmatchcase(p, '*completions/_*')
                    or (name.startswith('_') and 'plugins' in p))
        if top == 'zsh-completions':
            return p.startswith('zsh-completions/src/') and name.startswith('_')
        if top == 'zimfw':
            return name.endswith('.zsh')
        if top == 'prezto':
            return name.endswith('.zsh') or fnmatchcase(p, '*functions/*')
        if top == 'zsh-src':
            return ((p.startswith('zsh-src/Completion/') and name.startswith('_'))
                    or p.startswith('zsh-src/Functions/'))
        return False

    for p in files(root):
        if not selected(p) or p.endswith(('.distfiles', '.py', '.sh')):
            continue
        if foreign_shebang(first_line(read(os.path.join(root, p), 4096))):
            continue
        yield p


def zsh_holdout(root, main_root, main_list):
    seen = {hashlib.sha1(read(os.path.join(main_root, p), -1)).digest() for p in main_list}
    for p in files(root):
        if ' ' in p:
            continue
        data = read(os.path.join(root, p), 1_000_001)
        if not data or len(data) > 1_000_000 or b'\0' in data[:8000]:
            continue
        line = first_line(data)
        is_zsh = (p.endswith(('.zsh', '.zsh-theme', '.zshrc')) or (line.startswith(b'#!') and b'zsh' in line)
                  or line.startswith((b'#compdef', b'#autoload')))
        if not is_zsh or foreign_shebang(line):
            continue
        digest = hashlib.sha1(data).digest()
        if digest not in seen:
            seen.add(digest)
            yield p


def bash(root):
    shebang = re.compile(rb'^#!\s*(?:/usr/bin/env\s+(?:-S\s+)?|/\S*?/)'
                         rb'((?:ba|da|k|a)?sh|bash|busybox|openrc-run)(?:\s|$)')
    seen = set()
    repositories = {d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d, '.git'))}
    for p in files(root):
        if p.split('/', 1)[0] not in repositories:
            continue
        data = read(os.path.join(root, p), 2_000_001)
        if not data or len(data) > 2_000_000 or b'\0' in data[:8000]:
            continue
        line = first_line(data)
        if line.startswith(b'#!') and b'zsh' in line:
            continue
        if line.startswith(b'#!') and not shebang.match(line):
            continue
        if p.endswith(('.zsh', '.zsh-theme')):
            continue
        if not (p.endswith(('.sh', '.bash', '.bats', '.ksh', '.dash')) or shebang.match(line)
                or p.startswith('scop_bash-completion/completions')):
            continue
        digest = hashlib.sha1(data).digest()
        if digest not in seen:
            seen.add(digest)
            yield p


def write(name, paths):
    paths = sorted(paths)
    with open(os.path.join(WORK, name), 'w') as h:
        h.write(''.join(p + '\n' for p in paths))
    print(f'{name}: {len(paths)} files')
    return paths


main_root = os.path.join(WORK, 'zsh-main')
main = write('zsh-main.list', zsh_main(main_root))
write('zsh-holdout.list', zsh_holdout(os.path.join(WORK, 'zsh-holdout'), main_root, main))
write('bash.list', bash(os.path.join(WORK, 'bash')))
