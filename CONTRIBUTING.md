# Contributing

Bug reports, fixes, performance work, documentation and new image properties
are welcome. For a new dataset in DODA, please use the "Dataset for DODA" issue
form.

## The ground rule

The toolbox is a research instrument, and people compare its numbers with
published ones. **A change must not alter any result unless that is its stated
purpose.** The test suite enforces this with a golden master
(`tests/README.md`). If a change of results is intended, say so in the pull
request and add it to `CHANGELOG.md` under "Changed results".

## Setup

```shell
git clone https://github.com/RBartho/Aesthetics-Toolbox.git
cd Aesthetics-Toolbox
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[app,dev]"
pre-commit install                   # optional: lint on every commit
```

To reproduce the reference values exactly, install the pinned environment
instead: `pip install -e ".[app,dev]" -c constraints.txt` (Python 3.13).

## Before you open a pull request

```shell
python -m pytest -q -n auto          # all tests, about one minute
ruff check .
ruff format --check .
```

## Where things go

| You want to | Look at |
|---|---|
| Fix or speed up a computation | `AT/*_qips.py`, then add an equivalence test against `tests/legacy/` |
| Add an image property | One function in `AT/*_qips.py`, one entry in `AT/registry.py`, documentation in `pages/3_*` and `pages/4_*` |
| Change the app | `pages/`, `AT/ui.py` |
| Change the command line | `AT/cli.py` |
| Change the CSV output | `AT/results.py` (it is an interface: discuss first) |

The numerical modules were written by the scientific authors and are
deliberately not auto-formatted. Keep diffs there as small as possible.

## Working with Claude Code

The repository is set up for [Claude Code](https://code.claude.com/docs):
`CLAUDE.md` holds the project rules, `.claude/agents/` the subagents and
`.claude/skills/` the commands `/verify-qips`, `/bench`, `/add-qip` and
`/release-check`. Its permission settings block edits to the golden reference,
the test images and the frozen original code.
