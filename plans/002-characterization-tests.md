# Plan 002: The fetch window logic, Run orchestration, and stats computation have characterization tests

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/fetch.py ainews/run.py ainews/stats.py tests/`
> If any of those files changed since this plan was written, compare the
> "Current state" excerpts against the live code before proceeding; on a
> mismatch, treat it as a STOP condition.

## Status

- **Priority**: P1
- **Effort**: M
- **Risk**: LOW
- **Depends on**: none (land before 003, 004, 007 — those change code these
  tests pin down)
- **Category**: tests
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The trickiest logic in the repo is untested: which Items count as "new"
(the `last_digest` / `source_ok` window in `fetch.main`), the prepare →
curate → publish state machine in `run.py` (including `record()`, which is
the only place seen Items are persisted), and `stats.compute`. Plans 003,
004 and 007 change code that sits on top of these paths; without tests
first, a regression here silently re-publishes old news or loses seen state
in a way the owner only notices weeks later. These are characterization
tests: they pin today's behavior, they do not demand improvements.

## Current state

- `ainews/fetch.py` — `main()` (lines 160-194) computes `default_since`
  from `state["last_digest"]` (or a 24h lookback on first run), widens it
  per Source to the Source's `source_ok` timestamp when older, filters out
  already-seen Item ids, and writes `build/items.json`. Fetchers live in
  the `FETCHERS` dict (line 151).
- `ainews/run.py` — `prepare()` (87-109), `publish()` (112-139),
  `record()` (142-152, the seen/source_ok/last_digest writer), `send()`
  (60-72). `Edition` (27-46) derives date/time from the clock.
- `ainews/stats.py` — `compute()` (45-93) turns saved Editions + state into
  the numbers report.
- All config paths are module attributes read at call time
  (`config.ITEMS_FILE`, `config.STORIES_FILE`, `config.SITE`,
  `config.DIGESTS`, `config.SEEN_FILE`, defined in `ainews/config.py:9-20`),
  so tests can redirect them with `monkeypatch.setattr`.
- Test conventions: plain pytest, no fixtures file; helpers `item()` and
  `story()` in `tests/test_digest.py:12-20` build Items and Stories — model
  your new tests on that file's style (classes grouping related tests,
  e.g. `class TestValidate`).
- Verification baseline: `pytest -q` → `51 passed`.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Tests, one file | `pytest tests/test_fetch.py -q` | all pass |

## Scope

**In scope**:
- `tests/test_fetch.py` (create)
- `tests/test_run.py` (create)
- `tests/test_stats.py` (create)

**Out of scope**:
- `ainews/` — do NOT change source behavior in this plan. If a test reveals
  what looks like a real bug, write the test asserting *current* behavior
  and report the bug; do not fix it here.
- `tests/test_digest.py`, `tests/test_eval.py` — leave untouched.
- `config/settings.yaml` — tests read the real settings (fine: values are
  stable and checked in).

## Git workflow

- Branch: `advisor/002-characterization-tests`
- Commit per file, imperative style, e.g. "Pin the fetch window, Run state
  and stats behaviour with characterization tests".
- Do NOT push or open a PR.

## Steps

### Step 1: tests/test_fetch.py — window logic in `fetch.main`

Monkeypatch `fetch.FETCHERS` with fake fetcher functions of signature
`(client, source, since, state)` returning lists of Items (build them with
a local copy of the `item()` helper pattern from `tests/test_digest.py`).
Point `config.SEEN_FILE`, `config.ITEMS_FILE`, `config.STATE`, `config.BUILD`
at `tmp_path` via monkeypatch, and clear `config.STATE`/`SEEN_FILE` between
tests. `fetch.main` constructs a real `httpx.Client` but never uses it when
fetchers are fake — no network.

Write these tests:

1. `test_first_run_uses_the_lookback_window` — empty state; one fake Source
   in `config.sources()` is not possible (sources come from the real
   `config/sources.yaml`), so instead monkeypatch `config.sources` to return
   one fake Source `{"id": "x", "name": "X", "kind": "feed", "url":
   "https://example.invalid"}`. Assert `items.json["since"]` equals
   `fetched_at` minus `first_run_lookback_hours` (24, from
   `config/settings.yaml`) — compare with tolerance of 0 seconds is wrong
   (two `datetime.now` calls); instead assert the `since` string is between
   two bounds captured around the call.
2. `test_seen_items_are_dropped` — pre-write `seen.json` with one id the
   fake fetcher yields; assert that id is absent from `items.json["items"]`.
3. `test_a_failed_source_keeps_its_window_open` — `source_ok["x"]` set to an
   older ISO timestamp than `last_digest`; capture the `since` the fake
   fetcher received; assert it equals the `source_ok` value, not
   `last_digest`.
4. `test_a_failing_source_is_recorded_not_fatal` — fake fetcher raises
   `ValueError("boom")`; assert `items.json["sources_failed"]` contains the
   source with the error string, and `items.json["items"]` still exists.
5. `test_items_json_shape` — assert keys `fetched_at`, `since`,
   `sources_failed`, `items` and that `items` entries carry `id`, `source`,
   `source_name`, `title`, `url`, `published`, `excerpt`.

**Verify**: `pytest tests/test_fetch.py -q` → all pass.

### Step 2: tests/test_run.py — record() and the prepare/publish flow

1. `TestRecord`: build a fake `fetched` dict (items from two sources, one
   failed source), point `config.SEEN_FILE` at `tmp_path`, call
   `run.record(fetched)`; assert `seen` lists grew for both successful
   sources, `source_ok` has timestamps only for non-failed sources, and
   `last_digest == fetched["fetched_at"]`.
2. `TestPublishFlow`: monkeypatch `run.send` (record calls),
   `site.publish` (record calls), point `config.ITEMS_FILE`,
   `config.STORIES_FILE`, `config.DIGESTS`, `config.SITE` at `tmp_path`
   (create the dirs). Write an items file with two Items and a stories file
   with one valid Story covering both (use the `story()` helper pattern;
   tags `["models"]`; `tagged_by: "agent"`; summary/more within limits —
   `render.validate` runs for real). Call `run.publish` with a namespace
   `args.local = False` — but `site.publish` is monkeypatched so no git.
   Assert: the Edition markdown and data files exist under the redirected
   paths, `send` was called once, and `site.publish` was called (twice —
   that is today's behavior: once before Telegram, once after; pin it).
   Note: `run.publish` builds `Edition()` from the real clock; that is
   fine — assert on `config.DIGESTS` contents by glob, not exact key.
3. `TestPrepareAlreadySent`: redirect paths, pre-create the Edition's data
   and markdown files for the *current* edition (compute via
   `config.current_edition(config.now())`), pre-write state with
   `telegram_sent` equal to the edition key, monkeypatch `fetch.main` and
   `site.publish`; call `run.prepare` with empty args namespace; assert it
   returns `run.DONE` (10) and `fetch.main` was never called.

**Verify**: `pytest tests/test_run.py -q` → all pass.

### Step 3: tests/test_stats.py — compute()

Build two fake saved Editions (dates/times/stories in the shape
`stats.load_editions` produces: dict with `date`, `edition`, `failed`,
`stories`, plus `key`), plus a fake `state` with `votes` and `feedback`.
Call `stats.compute(editions, state, ["06:30","11:30","16:30","21:30"], now)`
with a fixed `now`. Assert: `editions_published`, `items`, `stories`,
`items_per_story`, and that a Source failing in one Edition shows
`failed_editions == 1` and `uptime < 1`.

**Verify**: `pytest tests/test_stats.py -q` → all pass.

### Step 4: Full suite

**Verify**: `pytest -q` → `51 + (number of new tests) passed`, exit 0.

## Test plan

Covered by the steps above: first-run lookback, seen-item filtering,
failed-source window widening, failure recording, items.json shape,
`record()` state transitions, publish call order (including the deliberate
double `site.publish`), prepare's already-sent short-circuit, and stats
computation. Structural pattern: `tests/test_digest.py` (helpers at top,
classes grouping tests, plain asserts, no fixtures).

## Done criteria

- [ ] `pytest -q` exits 0; new tests exist in the three new files and pass
- [ ] No file under `ainews/`, `tests/test_digest.py`, `tests/test_eval.py`
      is modified (`git status`)
- [ ] Each of the five fetch-window tests, three run-flow tests, and at
      least two stats assertions listed above exists
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- A test you wrote cannot pass without changing `ainews/` source — that
  means the current behavior is bugged or the plan's assumption about
  call-time path resolution is wrong; report which.
- `config.sources()` or `config/settings.yaml` differs from what the
  excerpts describe (e.g. `first_run_lookback_hours` changed).
- `fetch.main` or `run.publish` signatures differ from the excerpts.

## Maintenance notes

- These tests pin behavior, including two deliberate quirks: the double
  `site.publish` in `publish()` (crash recovery: site is pushed before
  Telegram so a Telegram failure still leaves the Edition published) and
  `prepare` returning `DONE` without re-fetching. If either is intentionally
  changed later, update the test in the same commit.
- If `FETCHERS` gains a kind, these tests are unaffected (they monkeypatch
  the whole dict), but consider adding a fixture-based test for the new
  fetcher's parsing at that time.