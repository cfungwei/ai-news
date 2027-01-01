# Plan 005: The eval gate is executable — it warns instead of blocking every prompt PR until the Gold set is labelled, and a runbook exists to establish the baseline

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. The labelling session itself is an OWNER task (judgement work);
> your job is to make the machinery correct and documented. If anything in
> the "STOP conditions" section occurs, stop and report. When done, update
> the status row for this plan in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/eval.py .github/workflows/eval-gate.yml eval/README.md eval/LABELING.md`
> If any of those changed, compare excerpts against live code; on mismatch,
> STOP.

## Status

- **Priority**: P1
- **Effort**: M (executor work is S; the owner's labelling session is ~1 hour)
- **Risk**: LOW
- **Depends on**: none
- **Category**: direction (verification baseline)
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The repo advertises a quality gate for curation-prompt changes
(`docs/adr/0003`, `eval/README.md`), but it cannot run: `eval/gold.json`
holds 7 Editions, **none** marked `"reviewed": true`, and
`eval/baseline.json` does not exist. Today `cmd_gate` (ainews/eval.py:410-416)
**fails with exit 1** whenever CI has an API key and no baseline — so every
PR touching `routine/PROMPT.md`, `config/tags.yaml`, `ainews/curate.py`, or
`eval/gold.json` is blocked with no path to green until the owner labels the
Gold set. Until then the gate should warn and pass (nothing to regress
against yet), and the runbook for establishing the baseline must be written
down. This is the verification baseline every other curation improvement
iterates against.

## Current state

- `ainews/eval.py`:
  - `load_gold()` (lines 264-271): `if not gold: print("No reviewed Editions..."); sys.exit(1)`
  - `cmd_gate` (410-423): `if not BASELINE_FILE.exists() and os.environ.get("CI"): print(...); return 1`
  - `score_run` (181-186): exits 1 with "No reviewed Editions in eval/gold.json" when
    nothing is reviewed.
- `.github/workflows/eval-gate.yml`: runs on PRs touching the four curation
  files; if `ANTHROPIC_API_KEY` is unset it already warns and exits 0
  (lines 22-25); otherwise `python -m ainews.eval gate`.
- `eval/gold.json`: 7 Editions, all `"reviewed": false` (verified by
  counting; ~190 KB). `eval/baseline.json`: absent.
- `eval/README.md`: documents the loop — `sample` → owner labels →
  `score` → `judge` → `agreement`; TOLERANCE calibration advice ("run the
  `gate` twice on an unchanged prompt").
- Vocabulary (`CONTEXT.md`): "Gold set" — Editions the owner has corrected
  by hand; "Gate" — re-curating the Gold set and failing below the committed
  baseline. Use these terms.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Gold state | `python -c "import json; g=json.load(open('eval/gold.json',encoding='utf-8')); print(sum(1 for e in g['editions'] if e.get('reviewed')),'of',len(g['editions']),'reviewed')"` | `0 of 7 reviewed` |
| Score (pre-label) | `python -m ainews.eval score` | exit 1, message "No reviewed Editions in eval/gold.json" |
| Lint | `ruff check ainews/eval.py` | exit 0 (after plan 001 lands) |

## Scope

**In scope**:
- `ainews/eval.py` (gate's missing-baseline branch only)
- `.github/workflows/eval-gate.yml`
- `eval/LABELING.md` (create — the runbook)
- `eval/README.md` (one paragraph linking the runbook)
- `tests/test_eval.py` (one test for the new branch)

**Out of scope**:
- `eval/gold.json` content (owner-owned; labelling flips `"reviewed"`),
  `eval/baseline.json` (created by the owner's first gated run),
  scoring/judge logic, `TOLERANCE`, `ainews/curate.py`, `routine/PROMPT.md`.

## Git workflow

- Branch: `advisor/005-eval-gate-runnable`
- Commit style: imperative, e.g. "Warn instead of fail when the eval has no
  baseline yet, and add the labelling runbook".
- Do NOT push or open a PR.

## Steps

### Step 1: Gate warns instead of failing when the baseline is missing

In `ainews/eval.py`, replace the missing-baseline branch of `cmd_gate`
(lines 412-414):

```python
    if not BASELINE_FILE.exists():
        if os.environ.get("CI"):
            print("::warning::No eval/baseline.json yet — the Gate cannot run. "
                  "Label the Gold set (eval/LABELING.md), then run "
                  "`python -m ainews.eval gate --update-baseline` to establish it.")
        else:
            print("No eval/baseline.json yet. Establish it after labelling the "
                  "Gold set — see eval/LABELING.md.")
        return 0
```

Rationale to keep in the commit message: a gate that cannot run must not
block every prompt PR indefinitely; the warning is visible in CI logs and
the runbook gives the owner the path to make it real.

**Verify**: `python -m ainews.eval score` still exits 1 with the
"no reviewed" message (unchanged path). `python -m ainews.eval gate` prints
the local warning and exits 0 (it will not reach the API — no baseline, and
the check happens before `curate_gold`).

### Step 2: Test the new branch

In `tests/test_eval.py` add (model on `class TestGate`):

```python
def test_gate_without_a_baseline_warns_and_passes(self, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(eval_mod, "BASELINE_FILE", tmp_path / "baseline.json")
    monkeypatch.setenv("CI", "1")
    assert eval_mod.cmd_gate(argparse.Namespace(model=None, judge_model=None,
                                                update_baseline=False)) == 0
    assert "warning" in capsys.readouterr().out
```

(Adapt to how `tests/test_eval.py` imports eval — check the file's existing
imports first; monkeypatch module attributes, not the file on disk.)

**Verify**: `pytest tests/test_eval.py -q` → all pass.

### Step 3: Write eval/LABELING.md — the runbook

Create `eval/LABELING.md` covering, in order:

1. **What the Gold set is** — quote CONTEXT.md's Gold set and Gate
   definitions.
2. **Label** — `python -m ainews.eval label`: for each unreviewed Edition,
   accept / re-tag / split / merge Stories; the file is rewritten with
   `"reviewed": true` per Edition. Budget: ~10 min per Edition, 7 Editions
   ≈ 1 hour. (If more Editions were sampled since, adjust.)

   The runbook must explain the interaction model precisely, because it is
   easy to misread (this confused the owner during the first session):
   - The loop is **per Edition, not per Story**. One Edition's Stories are
     printed as `[1]..[N]` (Tags + source Items + excerpts), then a single
     `>` prompt covers the whole Edition.
   - **Enter (empty line)** = "this Edition is fine as published" → marks
     that Edition `reviewed: true` and advances to the next Edition. It
     does not approve the whole gold set at once.
   - Per-Story fixes are typed consecutively at that one prompt:
     `t N tags` (re-tag, 1-3 from config/tags.yaml), `m N M` (merge M into
     N), `s N K` (split Item K out of Story N). `skip` leaves the Edition
     unreviewed; `q` saves and quits (re-running `label` resumes; reviewed
     Editions are skipped).
   - Warn that `m` renumbers later Stories (merge removes one) while `s`
     appends at the end, and the list only reprints after Enter — so read
     the list afresh after each fix.
   - State the intent (from eval.py:254-255): judge each Story on its own;
     the shown output is the published result, not the answer. Accepting
     every Edition unexamined makes the baseline measure nothing.
3. **Establish the baseline** —
   `python -m ainews.eval gate --update-baseline` (needs
   `ANTHROPIC_API_KEY`; costs ~$1-2 per run per `docs/adr/0003`). Commit
   `eval/baseline.json`.

   Credentials caveat for the runbook: `eval/README.md:46` and
   `curate.py:11` also mention an `ant auth login` profile. That CLI is
   internal, not published, and not installable from this repo (verified:
   not on PATH, not in `requirements-api.txt`) — the owner confirmed it
   does not work for them. The runbook must state `ANTHROPIC_API_KEY`
   (set via `setx` or `$env:` on Windows) as the only credential path,
   and never repeat the `ant` suggestion. A key requires an Anthropic
   account with billing enabled; a missing key fails fast with an auth
   error and costs nothing.
4. **Calibrate TOLERANCE** — per `docs/adr/0003`: run `gate` twice on an
   unchanged prompt, compare the two runs' scores, set `TOLERANCE` in
   `ainews/eval.py:42` just above the observed noise. Note the model
   mismatch caveat: the gate defaults to `claude-opus-5-5` while production
   curation is the routine agent — to measure the prompt as production runs
   it, pass `--model claude-sonnet-5` (eval/README.md says this).
5. **Keep it healthy** — `python -m ainews.eval sample` monthly; label;
   re-baseline only when curation genuinely improves, and commit the new
   baseline with the prompt change that caused it.

**Verify**: file exists; every command in it is one that exists in
`ainews/eval.py`'s argparse (check `sample`, `label`, `score`, `judge`,
`curate`, `gate`, `agreement` at eval.py:479-522).

### Step 4: Link the runbook from eval/README.md

Add one line near the top of `eval/README.md`: "Labelling the Gold set is
the owner's step; the runbook is `eval/LABELING.md`." Match the file's
existing tone (plain, short paragraphs).

**Verify**: `git diff` shows only the four in-scope paths plus the test.

### Step 5: Full check

**Verify**: `pytest -q` → all pass. `python -m ainews.eval gate` → warning,
exit 0.

## Test plan

One new test (step 2) for the warn-and-pass branch. The existing
`TestGate` tests (tolerance logic, undefined-baseline skip) must keep
passing unchanged.

## Done criteria

- [ ] `python -m ainews.eval gate` exits 0 with a warning when
      `eval/baseline.json` is absent (locally and in the CI branch of the
      code)
- [ ] `pytest -q` exits 0 with the new test passing
- [ ] `eval/LABELING.md` exists and every command in it matches a real
      subcommand of `python -m ainews.eval`
- [ ] `eval/gold.json` and `eval/baseline.json` are NOT modified/created by
      the executor
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- `cmd_gate` or the workflow file differs from the excerpts (e.g. someone
  already fixed the branch).
- `eval/gold.json` already contains reviewed Editions (then the runbook's
  step 2 is already done — report and skip to baseline guidance).
- The API key is present in the environment and you are tempted to run
  `gate` for real: do not spend API credit without the owner's go-ahead.

## Maintenance notes

- Once `eval/baseline.json` exists, the warning branch stops firing; keep
  it as a safety net for a fresh checkout.
- If `sample` adds Editions, the runbook's time estimate scales linearly
  (~10 min per Edition).