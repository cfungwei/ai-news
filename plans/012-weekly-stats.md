# Plan 012 (direction D2, scheduled part): The weekly health message also carries a compact stats digest

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/run.py ainews/stats.py ainews/telegram.py ainews/health.py`
> If any changed, compare excerpts against live code; on mismatch, STOP.
> Note: D2's other half — label the Gold set and commit the eval baseline —
> is plan 005; this plan is the scheduled-reporting half.

## Status

- **Priority**: P3
- **Effort**: S
- **Risk**: LOW — additive message text on an existing weekly path.
- **Depends on**: none
- **Category**: direction / feature
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The pipeline already computes everything a product owner wants to see —
Editions published vs scheduled, Sources' uptime, item counts, vote
totals (`ainews/stats.py:compute`, lines 45-93, rendered as Markdown
tables by `stats.py:report`, ~106-125, exposed via
`python -m ainews.stats`, line 141) — but the numbers only appear when
somebody runs that command. Meanwhile a weekly hook already exists:
`run.py:42-45` (`Edition.is_first_of_week`, driven by
`health_summary_day` in settings) sends the weekly Source-health message to
Telegram (`run.py:71-72`). Appending a compact stats digest to that
message closes the loop: the owner sees the product's health without
running anything.

## Current state

- `ainews/run.py`:
  - `send()` (60-72): on `edition.is_first_of_week()` also sends
    `telegram.health_message(health.write(state), health.url())`.
  - `is_first_of_week` (42-45): weekday == `config.settings()["health_summary_day"]`
    and it is the first Edition of that weekday.
- `ainews/stats.py`: `load_editions(since=None)` (21), `compute(editions,
  state, times, now)` (45) → dict with `editions_published`,
  `editions_fully_fetched`, per-Source `uptime` etc.; a Markdown report
  builder around lines 100-125; CLI at 141.
- `ainews/telegram.py`: `LIMIT = 4096`; `api()` handles 429 with
  `retry_after`; messages are plain text with some HTML-ish markup — read
  `health_message` (line 64) to match its format.
- Known minor (not planned, noted): `stats.py:72` reads a dead `feedback`
  state key. Do not fix it here; mention it in the report if touched.
- Vocabulary (`CONTEXT.md`): Edition, Source, Source health, Feedback.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Stats CLI (sanity) | `C:\Users\User\miniconda3\envs\ai-news\python.exe -m ainews.stats` | prints the Markdown report (or a clear "no data" message if build/site is empty locally) |
| Lint | `ruff check ainews/stats.py ainews/run.py` | exit 0 |

## Scope

**In scope**:
- `ainews/stats.py` (new small formatter function only)
- `ainews/run.py` (the weekly send path only)
- `tests/test_digest.py` (new tests)

**Out of scope**:
- The health message's own content, scheduling settings, `eval/`, the dead
  `feedback` key cleanup, Telegram send mechanics.

## Git workflow

- Branch: `advisor/012-weekly-stats`
- Commit style: imperative, e.g. "Carry a compact stats digest in the
  weekly health message".
- Do NOT push or open a PR.

## Steps

### Step 1: Read the weekly path and the report builder

Read `run.py:60-72`, `stats.py` in full (especially `compute`'s return
dict and the report builder), and `telegram.health_message`. Note in your
report: which fields of `compute`'s dict are most owner-relevant (suggest:
editions_published/scheduled over the week, editions_fully_fetched, the
worst-uptime Source, total items).

### Step 2: Add stats.weekly_text

In `ainews/stats.py`, add:

```python
def weekly_text(editions, state, times, now):
    """A few plain-text lines summarising the last week, for Telegram.
    Deliberately short: it rides along with the weekly health message."""
```

- Build on `compute(...)` with `since` = 7 days back (reuse `load_editions`
  with the right `since` — read its signature first).
- Emit at most ~8 short lines: Editions published/scheduled this week,
  % fully-fetched, total items, the Source with the lowest uptime (name +
  percentage), and vote totals if `state` has them (use the same keys
  `compute` reads — do not introduce new ones).
- If there are no Editions in the window, return a single honest line
  ("No Editions published in the last 7 days.").
- Plain text, no Markdown tables (Telegram renders them poorly — match
  `health_message`'s existing style).

**Verify**: `ruff check ainews/stats.py` → exit 0; a quick REPL check with
fixture data returns ≤ 8 lines.

### Step 3: Wire into the weekly send

In `run.py`'s `send()`, extend the `is_first_of_week` branch so the weekly
Telegram payload includes `stats.weekly_text(...)` after the health
message — either appended to the same message (if `health_message`'s output
plus the digest stays under `telegram.LIMIT`; check) or as one extra
`telegram.send(...)` call in the same batch. Prefer appending if it fits;
an extra message is acceptable and simpler — choose based on what you read
in `health_message` and note the choice in the commit message.

Load state/editions the same way the surrounding code already does
(`fetch.load_state()`, `stats.load_editions(...)`) — do not add new I/O
paths.

**Verify**: `pytest -q` → all pass.

### Step 4: Tests

In `tests/test_digest.py` (new `class TestWeeklyStats` or extend the
existing stats/telegram classes — follow the file's conventions):

1. `weekly_text` with fixture Editions spanning 7 days → contains the
   expected counts as substrings; ≤ 8 lines.
2. `weekly_text` with zero Editions in the window → the single honest
   line.
3. The wiring: monkeypatch `stats.load_editions`/`fetch.load_state` and
   `telegram.send`, drive `run.send` with an Edition whose
   `is_first_of_week()` is true, assert the weekly payload includes stats
   content (mirror how existing run-flow tests in plan 002's
   `tests/test_run.py` monkeypatch — coordinate with that file's helpers
   if it exists).

**Verify**: `pytest -q` → all pass; `ruff check .` → exit 0.

## Done criteria

- [ ] Weekly Telegram delivery includes a ≤ 8-line stats digest, or a
      second message carrying it (choice noted in commit message)
- [ ] Zero-data case degrades to one honest line
- [ ] `pytest -q` exits 0; only the three in-scope files changed
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- `health_summary_day` or the weekly hook was removed/changed since the
  excerpts (the attachment point no longer exists).
- `compute`'s dict shape differs from the description (re-read before
  writing `weekly_text`).
- The Telegram message with health + stats would routinely exceed
  `LIMIT` — then use the extra-message option without asking (it is within
  scope), but say so in the report.

## Maintenance notes

- This is the scheduled half of D2; the eval-baseline half is plan 005.
  Together they close the quality loop: label once, gate every prompt
  change, and see the numbers weekly.
- The dead `feedback` key at `stats.py:72` is a known trivial cleanup —
  fold it into whatever plan next touches `stats.py` seriously, not this
  one.