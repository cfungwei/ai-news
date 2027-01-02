# Plan 001: The repo has a lint gate in CI and an AGENTS.md that orients any agent

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ruff.toml AGENTS.md .github/workflows/tests.yml requirements-dev.txt`
> If any of those files changed since this plan was written, compare the
> "Current state" excerpts against the live code before proceeding; on a
> mismatch, treat it as a STOP condition.

## Status

- **Priority**: P1
- **Effort**: S
- **Risk**: LOW
- **Depends on**: none
- **Category**: dx
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The repo has exactly one automated check (`pytest`, 51 tests, ~3s). Nothing
catches unused imports, undefined names, or style drift, and there is no
`AGENTS.md`/`CLAUDE.md` to orient an AI agent that will execute the other
plans in `plans/`. Both gaps are cheap to close now and pay off for every
future change. This plan lands first so every later plan's diff is checked
by the new lint gate.

## Current state

- `.github/workflows/tests.yml` — the only CI workflow for code; runs
  `pip install -r requirements-dev.txt` then `pytest -q`. No lint step.
- `requirements-dev.txt` contains:
  ```
  -r requirements.txt
  -r requirements-api.txt
  pytest>=8
  ```
- No `ruff.toml`, `pyproject.toml`, `.flake8`, or `.pre-commit-config.yaml`
  exists anywhere. No `AGENTS.md` or `CLAUDE.md` exists.
- Repo conventions to match: modules open with a triple-quoted docstring
  naming the module and its commands (see `ainews/fetch.py:1-7`); code lines
  stay under ~100 characters; vocabulary is fixed by `CONTEXT.md` ("Source",
  "Item", "Story", "Edition", "Run", "Digest", "Tag", "Summary", "Feedback",
  "Source health", "Gold set", "Gate" — avoid the listed synonyms).
- Verification baseline: `pytest -q` → `51 passed`.

## Commands you will need

| Purpose        | Command                                        | Expected on success |
|----------------|------------------------------------------------|---------------------|
| Install dev    | `pip install -r requirements-dev.txt`          | exit 0              |
| Lint           | `ruff check .`                                 | exit 0, no findings |
| Tests          | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | `51 passed` |

## Scope

**In scope** (the only files you should modify):
- `ruff.toml` (create)
- `AGENTS.md` (create)
- `.github/workflows/tests.yml`
- `requirements-dev.txt`

**Out of scope**:
- Any source file under `ainews/`, `worker/`, `eval/`, `tests/` — if `ruff
  check` flags a real bug (rule F, e.g. undefined name), STOP and report;
  only style fixes (rule E/W, unused imports in the four in-scope files you
  may touch) are yours.
- `routine/PROMPT.md`, `docs/adr/` — owner-owned.

## Git workflow

- Branch: `advisor/001-lint-and-agent-doc`
- Commit messages: imperative, no prefix, matching `git log`, e.g.
  "Add a ruff lint gate to CI and an AGENTS.md for agents".
- Do NOT push or open a PR.

## Steps

### Step 1: Add ruff config

Create `ruff.toml`:

```toml
line-length = 100
target-version = "py312"

[lint]
select = ["E", "F", "W", "I"]
```

(`I` = isort import ordering; the repo's imports are already grouped
stdlib / third-party / local — see `ainews/fetch.py:9-19` — so this should
mostly pass as-is.)

**Verify**: `pip install ruff` then `ruff check .` → note every finding. If
all findings are in out-of-scope files, continue to step 3 anyway (the CI
step is added regardless) but list the findings in your report. Do not fix
out-of-scope files.

### Step 2: Add the lint step to CI

In `.github/workflows/tests.yml`, after the `pip install` step and before
`pytest -q`, add:

```yaml
      - run: pip install ruff
      - run: ruff check .
```

**Verify**: `ruff check .` exits 0, or the only failures are in out-of-scope
files reported in step 1 (then STOP and report before committing CI — CI
must be green on main).

### Step 3: Write AGENTS.md

Create `AGENTS.md` covering, in this order:

1. What the project is (2 sentences; source it from `README.md` lines 1-3).
2. Pointer to `CONTEXT.md` as the fixed vocabulary, quoted: the Avoid lists
   matter for names and comments.
3. Architecture in one short list: `ainews/` modules (config, fetch, curate,
   render, pages, telegram, health, votes, site, run, stats, eval) and what
   each does (one line each — take from each module's docstring), plus
   `routine/PROMPT.md` (the prompt the cloud routine follows), `worker/`
   (the votes Cloudflare Worker), `eval/` (gold set + gate).
4. Commands: `pip install -r requirements-dev.txt`, `pytest -q`,
   `ruff check .`, and the local run sequence from `README.md`
   ("Running it locally").
5. Hard rules for any agent: never write to `main` (runs push only the
   `digests` branch — `docs/adr/0001`); never print `TELEGRAM_BOT_TOKEN` or
   `TELEGRAM_CHAT_ID` (`routine/PROMPT.md:16`); prompt or Tag changes must
   pass `python -m ainews.eval gate` (`docs/adr/0003`); plans for future work
   live in `plans/`.

**Verify**: file exists; `ruff check .` still exits with the same result as
step 1.

### Step 4: Pin ruff in dev requirements

Append `ruff` (unpinned is fine, matching the repo's `>=` style — e.g.
`ruff>=0.8`) to `requirements-dev.txt` so local and CI agree.

**Verify**: `pytest -q` → `51 passed`; `git status` shows only the four
in-scope files.

## Test plan

No new pytest tests (this plan adds tooling, not logic). The gate is
`ruff check .` itself.

## Done criteria

- [ ] `ruff check .` exits 0 (or the report lists out-of-scope findings and you stopped)
- [ ] `pytest -q` exits 0 with `51 passed`
- [ ] `AGENTS.md` exists and mentions CONTEXT.md, the eval gate, the
      digests-branch rule, and the Telegram env-var rule
- [ ] `.github/workflows/tests.yml` contains a `ruff check .` step
- [ ] No files outside the in-scope list are modified (`git status`)
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back (do not improvise) if:

- `ruff check .` reports any rule-F finding (undefined name, redefinition,
  etc.) anywhere — that is a latent bug, not style; report it for its own
  plan.
- The tests workflow file differs from the excerpt in "Current state".
- You find the repo already has a lint config under a name not listed above.

## Maintenance notes

- If line-length or rule set changes later, re-run `ruff check .` on the
  whole repo before tightening.
- `AGENTS.md` duplicates some README facts; if the run sequence in README
  changes, update AGENTS.md in the same commit.