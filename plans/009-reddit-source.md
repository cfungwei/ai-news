# Plan 009 (direction D4): Stop losing r/LocalLLaMA to Reddit rate-limiting — probe the JSON endpoint, then switch or disable

> **Executor instructions**: Follow this plan step by step. This plan starts
> with a **read-only network probe**; do not change any config until the
> probe result is known. If anything in the "STOP conditions" section
> occurs, stop and report — the owner decides the fallback. When done,
> update the status row for this plan in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- config/sources.yaml ainews/fetch.py README.md`
> If any changed, compare excerpts against live code; on mismatch, STOP.

## Status

- **Priority**: P2
- **Effort**: M
- **Risk**: MED — the outcome depends on what Reddit serves; the plan has
  two branches and the "do nothing but disable" branch is a legitimate
  result.
- **Depends on**: plans/002-characterization-tests.md,
  plans/008-parallel-fetch.md (land 008 first: concurrency makes one
  rate-limited Source stop stalling the others, which alone lifts the
  56.8% fully-fetched statistic)
- **Category**: reliability
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

`README.md:47` records the pipeline's weakest number: **56.8% of Editions
have every Source fetched — "Every failure is Reddit rate-limiting
r/LocalLLaMA"** (line 48: every other Source runs 99.3–100%). The Source is
`config/sources.yaml:110-114`:

```yaml
  - id: localllama
    name: r/LocalLLaMA
    kind: feed
    url: https://www.reddit.com/r/LocalLLaMA/top/.rss?t=day
    limit: 5  # Top 5 posts of the day. Reddit rate-limits hard; watch it in Source health.
```

Reddit's `.rss` endpoint is the most aggressively rate-limited surface it
exposes. The public JSON API (`top.json`) is a different endpoint with
different (still strict) limits and supports `ETag` caching, which turns
most fetches into cheap 304s. This plan probes first, then commits to the
branch the evidence supports.

## Current state

- `ainews/fetch.py` — `FETCHERS` (line 151) maps `kind` → fetcher; today
  `feed` (feedparser over `fetch.get`) is what localllama uses. `fetch.get`
  retries with `time.sleep(2**attempt)` and has no ETag/If-None-Match
  handling. `USER_AGENT` (fetch.py, top of file) is a malformed URL —
  cosmetic, noted but not planned.
- Failure accounting: a failing Source lands in `sources_failed`, the
  Edition's `failed` list, and Source health (`ainews/health.py`).
- Tests: `tests/test_digest.py` has fetcher parsing tests; plan 002 adds
  window tests. A new fetcher kind needs a fixture-based parsing test.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Probe RSS | `C:\Users\User\miniconda3\envs\ai-news\python.exe -c "import httpx; r=httpx.get('https://www.reddit.com/r/LocalLLaMA/top/.rss?t=day', headers={'User-Agent':'ainews-digest/1.0 (+https://github.com/ai-news)'}); print(r.status_code)"` | today, expect 403/429 — record what you see |
| Probe JSON | same pattern with `https://www.reddit.com/r/LocalLLaMA/top.json?t=day&limit=5` | record status |
| Tests | `pytest -q` | all pass |
| Lint | `ruff check ainews/fetch.py config/sources.yaml` | exit 0 |

(Probes are read-only GETs, one request each, from the executor's machine —
not from CI. If the executor machine has no outbound network, skip the
probes, go to STOP branch C, and say so.)

## Scope

**In scope**:
- `ainews/fetch.py` (new `reddit` fetcher kind, only if branch A applies)
- `config/sources.yaml` (localllama entry only)
- `tests/test_digest.py` (fixture tests for the new fetcher)

**Out of scope**:
- Other Sources, retry policy changes, `run.py`, README (the owner updates
  the 56.8% statistic after real Runs accumulate — not this plan).

## Git workflow

- Branch: `advisor/009-reddit-source`
- Commit style: imperative, e.g. "Fetch r/LocalLLaMA through the JSON API
  with ETag caching" (branch A) or "Disable r/LocalLLaMA pending a working
  endpoint" (branch B).
- Do NOT push or open a PR.

## Steps

### Step 1: Probe both endpoints

Run the two probe commands above (plus one repeat of the JSON probe
immediately after, to observe rate-limit headers: print
`r.headers.get("x-ratelimit-remaining")` and
`r.headers.get("retry-after")` if present). Record: status codes, whether
`ETag` is present, and the rate-limit headers.

### Step 2: Branch A — JSON endpoint works (200 with items, ETag present)

1. Add `fetch_reddit(client, source, since, state)` to `ainews/fetch.py`:
   GET the Source's `url` with a descriptive User-Agent
   (`ainews-digest/1.0 (+<repo URL>)` — fix `USER_AGENT`'s malformed value
   at the same time, it is the same constant); honour a cached ETag via
   `If-None-Match` (store it in `state["etag"][source_id]`; on 304, return
   the previously parsed items from `state` — keep the cached copy small:
   only the fields Items need); map JSON posts to Items (`id` = source id +
   post id base36, `title`, `url` = `permalink`, `published` from
   `created_utc`, `excerpt` from `selftext` truncated to ~200 chars,
   skip `stickied`/`spoiler` posts); apply `source["limit"]` like the feed
   path does; on 429, honour `Retry-After` if present else the existing
   backoff, and record the failure like any other Source.
2. Register `"reddit"` in `FETCHERS`.
3. Change `config/sources.yaml:112` `kind: feed` → `kind: reddit` (URL
   becomes the `top.json?t=day&limit=N` form matching `limit: 5`).
4. Fixture tests in `tests/test_digest.py`: a canned JSON response →
   expected Items (ordering, limit, stickied skipped); a 304 path → cached
   items returned, no network parse; a 429 → failure recorded, not raised.

**Verify**: `pytest -q` → all pass; `ruff check ainews/fetch.py` → exit 0.

### Step 3: Branch B — JSON also blocked (403/429 persistently)

Set `enabled: false` on the localllama entry (matching how venturebeat is
disabled in the same file — copy that entry's exact style) and report to
the owner: the Source is retired until an endpoint exists; Source health
and the README statistic should be updated by the owner. Do **not** leave a
half-migrated fetcher.

### Step 4: Branch C — no network to probe from

Report that the probe could not run and recommend the owner run the two
probe commands from a machine with outbound access before choosing A or B.
Change nothing.

### Step 5: Full check (branches A/B only)

**Verify**: `pytest -q` → exit 0; `git diff --stat` shows only in-scope
files; for branch A, one local `prepare` dry-check is NOT required (it
needs the full environment) — the fixture tests are the gate.

## Done criteria

- [ ] Probe results recorded in the report (statuses, ETag, rate-limit
      headers)
- [ ] Branch A: `reddit` fetcher with ETag caching + fixture tests,
      localllama switched, all tests green — or Branch B: Source disabled
      in the venturebeat style — or Branch C: nothing changed, owner told
      what to run
- [ ] `USER_AGENT` no longer a malformed URL (branch A only)
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The probe shows the JSON endpoint working but the RSS one *also* works
  now (then the failures may be transient — report; no config change may
  be needed after plan 008 lands).
- Branch A's ETag caching conflicts with how `state` is persisted
  (`fetch.load_state`/`save_state` round-trip — check before storing
  cached items; if state is not a free-form dict, store only the ETag and
  re-fetch instead of caching bodies).
- You cannot write fixture tests in the existing style.

## Maintenance notes

- Reddit's public JSON is a courtesy endpoint, not a supported API; keep
  `limit` small (5) and the request rate at one per Run. If Reddit starts
  billing/blocking, disabling is the correct endgame — that is a owner
  decision.
- The ETag cache lives in `state`, which is per-environment; the cloud
  routine and local runs will each maintain their own. Fine — Items are
  deduped downstream by seen-ids anyway.