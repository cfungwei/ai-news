# Plan 008: Sources are fetched concurrently, cutting the prepare phase's wall time without changing any output

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/fetch.py ainews/run.py tests/`
> If any changed, compare excerpts against live code; on mismatch, STOP.
> This plan depends on plan 002's characterization tests existing.

## Status

- **Priority**: P2
- **Effort**: M
- **Risk**: MEDIUM — concurrency touches shared state (`fetch_page`
  mutates `state`); the characterization tests are the safety net.
- **Depends on**: plans/002-characterization-tests.md (fetch.main window
  tests), plans/001-lint-and-agent-doc.md (lint gate)
- **Category**: performance / reliability
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

`fetch.main` walks the ~20 Sources **sequentially**, each doing blocking
HTTP with retries (`fetch.get` sleeps `2**attempt` seconds between
retries — fetch.py). One slow or rate-limited Source (r/LocalLLaMA is the
known offender; README records 56.8% of Editions as fully-fetched, i.e.
with zero failed Sources) stalls the whole phase and pushes its retry
sleeps into the Run's deadline. Fetching concurrently keeps every Source's
latency independent; total wall time becomes roughly the slowest Source
instead of the sum.

## Current state

- `ainews/fetch.py` — `main()` (lines 160-194):
  ```python
  for source in config.sources():
      try:
          fetcher = FETCHERS[source["kind"]]
          items = fetcher(client, source, since, state)
          fetched["items"].extend(items)
      except Exception as exc:
          ...
          fetched["sources_failed"].append(...)
  ```
  `fetch.get(client, url, ...)` retries with `time.sleep(2**attempt)`.
  `fetch_feed` (RSS/Atom via feedparser), `fetch_hf_papers`,
  `fetch_hf_trending` are pure w.r.t. `state`. **`fetch_page` is not**: it
  mutates `state["seen"]` / `state["baselined"]` while yielding Items
  (the baseline mechanism — first-seen URLs get recorded so future Runs
  only take newer ones).
- `FETCHERS` maps Source `kind` → fetcher fn with signature
  `(client, source, since, state) -> list[Items]` (fetch.py:151).
- Tests: `tests/test_digest.py` covers `fetch_page` parsing only; plan 002
  adds `tests/test_fetch.py` covering `main()`'s window logic with faked
  `FETCHERS`.
- The cloud routine runs `prepare` on a schedule (4×/day); no other caller
  of `fetch.main` exists (`ainews/run.py:prepare` is the only one — grep
  `fetch.main` to confirm).

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/fetch.py` | exit 0 |
| Concurrency smoke (no network) | `C:\Users\User\miniconda3\envs\ai-news\python.exe -c "from ainews import fetch; print(fetch.FETCHERS.keys())"` | lists the fetcher kinds |

## Scope

**In scope**:
- `ainews/fetch.py` (`main()` loop and `fetch_page`'s state writes only)
- `tests/test_fetch.py` (from plan 002) and/or `tests/test_digest.py`
  (concurrency tests)

**Out of scope**:
- Source configs, retry counts/backoff policy, per-Source timeouts,
  `FETCHERS` signatures, anything in `run.py`.

## Git workflow

- Branch: `advisor/008-parallel-fetch`
- Commit style: imperative, e.g. "Fetch Sources concurrently, one thread
  per Source, results in Source order".
- Do NOT push or open a PR.

## Steps

### Step 1: Confirm the safety net exists

Run `pytest tests/test_fetch.py -q` → all pass (plan 002's tests). If that
file does not exist, STOP and land plan 002 first.

### Step 2: Parallelize the loop, keep order and state safe

Replace the sequential loop in `fetch.main` with a thread pool, preserving
exactly today's output ordering and error handling:

```python
from concurrent.futures import ThreadPoolExecutor

MAX_FETCH_WORKERS = 6  # one slow Source must not stall the Run; 6 keeps
                       # request bursts polite to any single host

def _fetch_one(client, source, since, state):
    fetcher = FETCHERS[source["kind"]]
    return source, fetcher(client, source, since, state)

# in main():
with ThreadPoolExecutor(max_workers=min(MAX_FETCH_WORKERS, len(sources))) as pool:
    results = list(pool.map(_fetch_one, ...))  # map preserves input order
```

Key requirements:

1. **Order**: items must extend `fetched["items"]` in Source order
   (thread-pool `map` does this; a `submit`/`as_completed` loop does not —
   do not use it).
2. **Errors**: a raising fetcher must land in `sources_failed` exactly as
   today, without cancelling the other Sources' futures. With `map`, wrap
   the call inside `_fetch_one` in try/except and return a
   `(source, items, error)` tuple so `map` never raises.
3. **Shared state**: `fetch_page` mutates `state` (seen/baselined) from its
   worker thread. Guard those mutations with a module-level
   `threading.Lock()` — a small `_STATE_LOCK` used inside `fetch_page`
   around every `state[...]` read-modify-write. Do not restructure
   `fetch_page`'s baseline logic itself.
4. **httpx.Client is thread-safe** for concurrent requests (documented by
   httpx); no per-thread clients needed. Do not change `fetch.get`.

**Verify**: `pytest tests/test_fetch.py tests/test_digest.py -q` → all
pass. Add one new test in `tests/test_fetch.py`: fake fetchers that each
`time.sleep(0.2)`; run `fetch.main` with 6 faked Sources; assert total
elapsed < 1.5s (sequential would be ≥ 1.2s) and all 6 Sources' items
present in Source order. Mark it `@pytest.mark.slow`-free — it is fast
enough to keep in the default run.

### Step 3: Confirm no caller depends on sequential side effects

Grep for `fetch.main(` and `FETCHERS` across the repo. The only production
caller is `run.py:prepare`. Confirm nothing iterates `fetched["items"]`
before `prepare` returns in a way that assumed insertion order across
Sources (ordering is preserved anyway, but check).

**Verify**: report the grep results; no surprises.

### Step 4: Full check

**Verify**: `pytest -q` → all pass (51 baseline + plan 002's + the new
timing test). `ruff check ainews/fetch.py` → exit 0. `git diff --stat`
shows only in-scope files.

## Done criteria

- [ ] `fetch.main` fetches Sources concurrently with ≤ 6 workers, items in
      Source order, per-Source errors recorded identically
- [ ] `fetch_page`'s `state` mutations are lock-guarded
- [ ] The timing test passes and the whole suite exits 0
- [ ] No changes to `FETCHERS` signatures, retry policy, or configs
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- Plan 002's tests are not present (safety net missing).
- `fetch_page`'s baseline logic differs from the description (e.g. it
  already defers state writes) — the lock placement would be wrong.
- Any caller outside `run.py:prepare` invokes `fetch.main` or `FETCHERS`
  directly.
- The timing test cannot be made reliable on this machine (flaky under
  load) — report and drop to a non-timing concurrency assertion instead.

## Maintenance notes

- `MAX_FETCH_WORKERS` is deliberately low: the routine runs 4×/day and
  hammering hosts is how the Reddit failures started. Raise only with a
  reason.
- If a future Source needs per-host connection pooling beyond what one
  shared `httpx.Client` gives, that is a new plan — not this one.