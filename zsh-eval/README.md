# zsh evaluation

One command produces every number we quote about the zsh branch.

```sh
zsh-eval/run.sh                 # everything (needs Docker, git, python3, network)
zsh-eval/run.sh zsh report      # only some stages
python3 -I zsh-eval/report.py WORKDIR 123        # also write a random sample (seed 123)
zsh-eval/run.sh ztst            # compare with `zsh -n` (needs zsh here, and a built candidate)
```

| file | purpose |
|---|---|
| `corpus.lock` | base commit and every corpus repository, pinned to a commit |
| `fetch.sh`, `lists.py` | clone the corpora and build the file lists |
| `scan.sh` | zsh corpora, every file with `--norc -s zsh` |
| `compare.sh`, `compare-one.sh` | bash/sh corpus, candidate against base, `--norc -o all -f json1` |
| `known-findings.tsv` | real findings that must keep being reported |
| `report.py`, `baseline.json` | summary, compared with the recorded numbers |
| `ztst.py` | every code chunk of zsh's own tests, `zsh -n` against the candidate; writes `out/ztst.tsv` and `out/ztst.json` |

Results land in `$WORK/out/summary.md`. The exit status is 0 only when every
measure equals the baseline. Change `baseline.json` deliberately, together with
the change that moves a number. Run times are reported but not compared.

Not measured here: how often a warning is right. That is judged by hand on a
fresh random sample.
