# Plan 011 (direction D3): The site gets search — a static index and a client-side search page, no build step

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/pages.py ainews/site.py build/`
> (`build/` is gitignored — the check is about pages/site.) If any changed,
> compare excerpts against live code; on mismatch, STOP.

## Status

- **Priority**: P3
- **Effort**: M
- **Risk**: LOW — additive static assets; nothing existing changes.
- **Depends on**: plans/004-story-link-position.md (search results link to
  Story pages; ids must be right first)
- **Category**: direction / feature
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The site is ~2,150 Stories across every Edition, browsable only by day and
Tag. There is no way to answer "what did the digest say about
quantization?" — the single most common reader request for a news archive.
The whole corpus is already static JSON under `build/site/data/`, so a
search index is a few hundred KB and client-side filtering needs no
server, no build step, and no new dependency — it fits the project's
"static pages on GitHub Pages, no infrastructure" architecture
(`docs/adr/0001`).

## Current state

- `ainews/pages.py`:
  - `write(date)` (194) / `write_all()` (211) render day pages, Story
    pages, and the index into `config.SITE`.
  - `index_page(dates)` (176) lists days; `day_page(date, editions,
    tag_order)` (167) lists Editions and Stories.
  - Saved Edition JSON: `config.SITE / "data" / f"{date}-*.json"` with
    `stories` (title, tags, summary, more, item urls).
- `ainews/site.py` publishes all of `build/site` to the `digests` branch —
  any file written there is served (confirmed in plan 010's recon; verify
  again with a read before relying on it).
- Scale check (run before building): measure the corpus —
  `C:\Users\User\miniconda3\envs\ai-news\python.exe -c "import json,glob; files=glob.glob('build/site/data/*.json'); print(len(files),'editions,',sum(len(json.load(open(f,encoding='utf-8'))['stories']) for f in files),'stories')"`
  (if `build/site` is absent locally, the cloud routine has it; fall back
  to `eval/gold.json`'s 7 Editions × ~30 Stories as the scale proxy and say
  so in the report).
- Tests: `TestPages` in `tests/test_digest.py`.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Scale check | the one-liner above | counts, or a note that build/site is empty locally |
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/search.py ainews/pages.py` | exit 0 |

## Scope

**In scope**:
- `ainews/search.py` (create — index builder + the search page HTML)
- `ainews/pages.py` (call the writer from `write_all()` only)
- `tests/test_digest.py` (new `TestSearch` class)

**Out of scope**:
- Server-side search, Pagefind or any npm/wasm toolchain (rejected: adds a
  build step to a no-build-step project), the vote worker, Telegram.

## Git workflow

- Branch: `advisor/011-site-search`
- Commit style: imperative, e.g. "Add a static search index and a
  client-side search page".
- Do NOT push or open a PR.

## Steps

### Step 1: Measure and design the index

Run the scale check. Expected result at current scale: a JSON index of
~2,150 records × (title ~80 + summary ~250 + tags + url ~60 chars) ≈
**700–900 KB** — acceptable as one static file loaded on the search page
only (not on every page). Record the measured numbers in your report; if
the index would exceed 3 MB, STOP and report (then the design needs
per-year index shards — owner decision).

Index record shape (one per Story):

```json
{"sid": "2026-06-30-1130-3", "date": "2026-06-30", "slot": "1130",
 "title": "...", "summary": "...", "tags": ["models"], "url": "/2026/06/30/1130-3/"}
```

### Step 2: Write ainews/search.py

- `def build_index(saved_files)` → list of records above, reading the same
  saved JSON the pages read (reuse `pages.py`'s load pattern at line 185;
  Story ids via `pages.story_id` — do not reimplement).
- `def search_page(records)` → HTML document: a search box, a results list
  (title, Tags, one-line summary, link to the Story page), and inline JS
  that filters records on input: case-insensitive substring match across
  title+summary+tags, ranked by (title matches first), capped at 50 shown,
  debounce ~150 ms. Vanilla JS, no libraries — match the site's existing
  no-framework style (the Story pages already embed a small `fetch`-based
  vote widget — see `pages.py:112` — model the page's look on the existing
  pages' CSS/head, reusing whatever `<head>`/style block `pages.py`
  already emits rather than inventing new CSS).
- `def write(records)` → writes `config.SITE / "search" / "index.html"`
  and `config.SITE / "search" / "index.json"`.

**Verify**: `ruff check ainews/search.py` → exit 0.

### Step 3: Wire into write_all and link it

- Call `search.write(build_index(...))` from `pages.write_all()` (the same
  single place that runs on every publish — confirm with the call graph, as
  in plan 010 step 3).
- Add a one-line link to `/search/` in `index_page` (and the day page's
  header if one exists — read `index_page` first; do not restructure the
  pages).

**Verify**: a local render into a tmp dir produces `search/index.html` +
`search/index.json`; open the HTML in a browser (or `browser_open` tool)
and confirm typing a query filters results live.

### Step 4: Tests

New `class TestSearch` in `tests/test_digest.py`:

1. `build_index` over fixture saved Editions → record count, shape, and
   that `sid`/`url` match `pages.story_id`/`story_url`.
2. A record with a title containing quotes/`&` survives JSON round-trip
   (json.dumps/loads) — the page's JS reads it via fetch, so validity is
   what matters.
3. `search_page` HTML contains the search input element and a script tag
   (structural smoke test, matching the file's existing light-touch page
   tests).

**Verify**: `pytest -q` → all pass.

### Step 5: Full check

**Verify**: `pytest -q` → exit 0; `ruff check .` → exit 0; `git diff
--stat` shows only in-scope files; index.json size recorded in the report.

## Done criteria

- [ ] `search/index.json` + `search/index.html` written on every
      `write_all()`; sizes recorded and under 3 MB
- [ ] Search filters title+summary+tags client-side, links to Story pages
- [ ] No new dependencies, no build step, no framework
- [ ] `pytest -q` exits 0; `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The measured index would exceed 3 MB (sharding is an owner decision).
- `site.py` would not serve a `/search/` subdirectory (verify it commits
  the whole `build/site` tree).
- The existing pages have no shared CSS/head helper to reuse — then ask the
  owner whether the search page should carry its own minimal styling.

## Maintenance notes

- Substring matching is deliberately naive; if readers report poor results
  (misspellings, synonyms), the upgrade path is a tiny fuzzy matcher or a
  generated index of stems — not a server.
- The index regenerates fully on every publish (~1s of JSON work); if it
  ever grows past a few seconds, shard by year.