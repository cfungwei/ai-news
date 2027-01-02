# Plan 007: Dependencies are pinned so CI and the daily routine install the same versions they were tested against

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- requirements.txt requirements-dev.txt requirements-api.txt .github/workflows/`
> If any changed, compare excerpts against live code; on mismatch, STOP.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW (mechanical), but the pin values must come from the *tested*
  environment — see step 1.
- **Depends on**: plans/001-lint-and-agent-doc.md (CI must be green before
  and after)
- **Category**: dx / migration
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

All dependency files use open lower bounds only (`feedparser>=6.0`,
`httpx>=0.27`, `PyYAML>=6.0`, `anthropic>=2.14`, `pydantic>=2`). CI
(`.github/workflows/tests.yml`) and the cloud routine therefore install
whatever is newest at run time — a release that changes behavior can break
the daily digest with zero code changes, and there is no recorded "known
good" set. Pinning exact versions makes the 51-passing-test baseline
reproducible everywhere.

## Current state

- `requirements.txt`:
  ```
  feedparser>=6.0
  httpx>=0.27
  PyYAML>=6.0
  ```
- `requirements-api.txt` (eval/curation path, used by CI gate and local API
  runs):
  ```
  -r requirements.txt
  anthropic>=2.14
  pydantic>=2
  ```
- `requirements-dev.txt`:
  ```
  -r requirements.txt
  -r requirements-api.txt
  pytest>=8
  ```
- CI installs with plain `pip install -r requirements-dev.txt`; no lockfile
  or hash mode anywhere.
- The working environment is the conda env `ai-news` (Python 3.12) at
  `C:\Users\User\miniconda3\envs\ai-news`; its interpreter is
  `C:\Users\User\miniconda3\envs\ai-news\python.exe` (activate with
  `conda activate ai-news` when convenient).
- Verification baseline: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q` →
  `51 passed in 3.27s`.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Versions in the tested env | `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pip list --format=freeze` | a list of `name==version` lines |
| Dry-run resolve | `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pip install --dry-run -r requirements.txt` | "Would install ..." with the pinned versions |
| Tests | `pytest -q` (or `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | `51 passed` |
| Lint | `ruff check .` | exit 0 |

## Scope

**In scope**:
- `requirements.txt`
- `requirements-api.txt`
- `requirements-dev.txt`
- `AGENTS.md` (one line documenting the pin policy — only if plan 001 has
  landed; if not, skip this edit and note it in the report)

**Out of scope**:
- `ainews/`, `eval/`, `worker/`, `tests/` — no code changes.
- Upgrading any package. This plan pins what exists; upgrades are a separate
  deliberate change.

## Git workflow

- Branch: `advisor/007-pin-dependencies`
- Commit style: imperative, e.g. "Pin dependencies to the versions the test
  suite passed against".
- Do NOT push or open a PR.

## Steps

### Step 1: Read the versions the suite actually passed against

Run `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pip list --format=freeze` and record the
versions of the five direct dependencies: `feedparser`, `httpx`, `PyYAML`,
`anthropic`, `pydantic` (plus `pytest`, and note `sgmllib3k` — feedparser's
only transitive dep — and whatever `anthropic`/`pydantic` pull in, e.g.
`pydantic-core`, `anyio`, `distro`, `jiter`, `sniffio`, `httpcore`).

If the `ai-news` conda env is missing or its test run fails, STOP — there
is no verified environment to pin from.

### Step 2: Pin the direct dependencies

Edit the three requirements files so every direct dependency is
`name==<exact version from step 1>`, keeping the `-r` indirections and the
file split (base / api / dev) exactly as-is. Add a one-line comment at the
top of `requirements.txt`:

```
# Pinned to the versions the test suite passes against; bump deliberately.
```

Do **not** pin transitive dependencies in these files (they follow from the
direct pins); instead record them in the commit message body as the observed
set, so a reviewer can spot surprises.

**Verify**:
- `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pip install --dry-run -r requirements.txt`
  reports the pinned versions with no conflicts (in the existing `ai-news`
  env this should say "Requirement already satisfied" for all — that is
  the success signal; a conflict means a typo).
- `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q` → `51 passed`.

### Step 3: Document the policy

Append to `AGENTS.md` (if it exists) under the commands section:

> Dependencies are pinned to exact versions in `requirements*.txt`. Bump a
> version only in its own commit, with `pytest -q` green before and after;
> never let CI float to newest.

**Verify**: file diff shows only this addition.

### Step 4: Full check

**Verify**: `pytest -q` → exit 0; `ruff check .` → exit 0; `git diff --stat`
shows only the in-scope files.

## Done criteria

- [ ] All five direct deps pinned with `==` to the versions in the tested
      `ai-news` conda env
- [ ] `pip install --dry-run` resolves without conflicts; `pytest -q` still
      `51 passed`
- [ ] Transitive set recorded in the commit message body
- [ ] No code files changed
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The `ai-news` conda env is absent, broken, or its pytest run does not
  pass (no verified baseline to pin).
- `pip install --dry-run` reports a resolver conflict among the pinned
  versions (means the recorded versions were never actually installed
  together — report the conflict graph).
- A dependency file differs from the excerpts (someone already pinned).

## Maintenance notes

- Bumping a dep is a standalone commit: change the pin, run `pytest -q`,
  note in the message what changed upstream. The cloud routine and CI pick
  the new version up on their next install.
- If the project later moves to `uv` or a lockfile (`uv lock`), the
  requirements files can be generated from it — do not mix both schemes.