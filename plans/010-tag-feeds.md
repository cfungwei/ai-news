# Plan 010 (direction D1): Publish one RSS feed per Tag so readers can subscribe to models, tooling, research, …

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/pages.py ainews/render.py config/tags.yaml ainews/site.py`
> If any changed, compare excerpts against live code; on mismatch, STOP.

## Status

- **Priority**: P3
- **Effort**: M
- **Risk**: LOW — additive; nothing existing changes behaviour.
- **Depends on**: plans/004-story-link-position.md (Story ids/links must be
  correct before feeds advertise them)
- **Category**: direction / feature
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

The Digest is published to GitHub Pages as static HTML plus per-day/per-
Story pages, and Telegram as messages — but there is no subscription path
for readers who live in feed readers. The Edition data is already fully
structured (`build/site/data/<date>-<slot>.json`: stories with tags,
summaries, source links, Story ids), and GitHub Pages serves whatever is
committed to the `digests` branch — so writing
`build/site/feeds/<tag>.xml` on each publish makes
`https://<pages-host>/feeds/<tag>.xml` real with no infrastructure. One
feed per Tag is the natural granularity: `config/tags.yaml` defines the 11
Tags, and a Story's first Tag is its primary grouping (the same grouping
the day page and Telegram already use).

## Current state

- `ainews/pages.py`:
  - `write(date)` (line 194) renders the day's pages from saved Edition
    JSON under `config.SITE / "data"`; `write_all()` (211) does every date.
  - `story_url(sid)` (line 85) builds Story page paths; `story_id(saved,
    index)` is `{key}-{index+1}`.
  - `edition_section` (151) groups Stories by Tag via
    `render.groups(stories, tag_order)` — the same grouping feeds should
    use.
- `config/tags.yaml` — the Tag list and order (`config.tag_order()` or
  equivalent — check `ainews/config.py` for the accessor the pages use).
- `ainews/site.py` — publishes `build/site` to the `digests` branch
  (worktree at `build/site`); any file written under `build/site` is served.
- Edition data shape (from `pages.py:185` and `render.py`): saved JSON has
  `date`, `edition`, `failed`, `stories`, each Story with `title`, `tags`
  (list, first = primary), `tagged_by`, `summary`, `more`, `item_ids`,
  `items` (with `source_name`, `url`, `published`).
- Vocabulary (`CONTEXT.md`): Tag, Story, Edition, Digest.
- Tests: `tests/test_digest.py` has `TestPages` patterns to model on.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/feeds.py ainews/pages.py` | exit 0 |
| XML sanity | `C:\Users\User\miniconda3\envs\ai-news\python.exe -c "import xml.etree.ElementTree as ET; ET.parse('build/site/feeds/models.xml')"` | no exception (after a local render; if `build/site` is empty, use a fixture instead) |

## Scope

**In scope**:
- `ainews/feeds.py` (create)
- `ainews/pages.py` (call the feed writer from `write()`/`write_all()`
  only)
- `tests/test_digest.py` (new `TestFeeds` class)

**Out of scope**:
- Telegram, the worker, `run.py`, the Tags list itself, hosting config.
  Wiring feeds into the *publish* commit is already covered by `site.py`
  committing all of `build/site` — confirm, do not change `site.py`.

## Git workflow

- Branch: `advisor/010-tag-feeds`
- Commit style: imperative, e.g. "Write one RSS feed per Tag on every
  page render".
- Do NOT push or open a PR.

## Steps

### Step 1: Confirm the grouping and id helpers

Read `render.groups`, `pages.story_url`, `story_id`, and the Tag-order
accessor in `config.py`. Note the exact call signatures in your report —
the feed writer must reuse them, not reimplement them.

### Step 2: Write ainews/feeds.py

Create the module (docstring header per repo convention):

- `def tag_feeds(editions_by_tag_order, stories_by_day)` — or whichever
  shape falls out of step 1; the essential contract: for each Tag in
  `config` order, produce an RSS 2.0 document whose items are that Tag's
  Stories, newest first.
- Feed structure per Tag:
  - `<channel><title>ai-news — {Tag}</title><link>` = the site root
    `<description>` = one sentence ("AI news, tagged {tag}, published 4×
    daily") `<language>en</language>` and `<lastBuildDate>` = newest item.
  - Per Story item: `<title>` = Story title; `<link>` = absolute Story URL
    (reuse `story_url` + the site base URL the pages already use — find how
    `pages.py` builds absolute links, e.g. the Telegram/site base in
    `config/settings.yaml`); `<pubDate>` = RFC 822 format of the Story's
    newest item's `published`; `<guid isPermaLink="true">` = the Story URL
    (Story ids are stable per Edition — `{key}-{n}`); `<description>` =
    escaped `summary` + primary source links.
- **Escaping**: escape `&`, `<`, `>` in every text node (an LLM-written
  summary will contain them). Use `xml.sax.saxutils.escape` or ElementTree
  to build — prefer ElementTree so escaping is automatic; write with
  `ET.indent` for readability.
- Skip Stories with an empty `tags` list (defensive; validate should prevent
  them) and log-count them.

**Verify**: `ruff check ainews/feeds.py` → exit 0.

### Step 3: Wire into page rendering

In `pages.write(date)` (and `write_all()` if it renders per-date
differently — read both first), after the day's pages are written, call
the feed writer for that date's Edition(s): each Tag's feed accumulates
items across days, so either (a) rewrite all feeds from all saved data on
every `write_all()` (simple, O(total), fine at this scale — 2,151 Stories
≈ a few hundred KB per feed set), or (b) append per day. **Choose (a)**:
`feeds.write_all(saved_by_date)` called from `pages.write_all()` only —
`write(date)` stays per-day and feed-less, avoiding partial-feed windows.
Confirm with a grep that `write(date)` is not called from anywhere that
would then miss feeds (it is the daily publish path — if so, feeds must be
refreshed there too; prefer (a) called from `site.py`'s publish path or
`run.py:publish` right after `pages` writes — read the call graph first
and pick the one place that runs on every publish).

**Verify**: a local render (`pytest` fixture run or a small script writing
to a tmp dir) produces `feeds/<tag>.xml` for every Tag in
`config/tags.yaml`; `ET.parse` succeeds on each.

### Step 4: Tests

New `class TestFeeds` in `tests/test_digest.py`:

1. Fixture with two Stories tagged `["models", "research"]` and one tagged
   `["safety"]` → `models.xml` and `research.xml` both contain both
   Stories; `safety.xml` contains one.
2. A Story whose summary contains `&` and `<` → the XML parses with
   ElementTree and the text round-trips correctly.
3. Item ordering: newest `published` first.
4. Every Tag in `config/tags.yaml` gets a feed file, even with zero items
   (empty channel, valid `lastBuildDate`).

**Verify**: `pytest -q` → all pass.

### Step 5: Full check

**Verify**: `pytest -q` → exit 0; `ruff check .` → exit 0; `git diff
--stat` shows only in-scope files.

## Done criteria

- [ ] Every Tag in `config/tags.yaml` yields a parseable RSS 2.0 feed at
      `build/site/feeds/<tag>.xml` after a publish
- [ ] Feed items link to real Story pages via the existing `story_url`
      scheme; guides are stable
- [ ] All escaping handled (ElementTree or equivalent); tests prove it
- [ ] Feeds refresh on every publish (single call site confirmed by the
      call-graph read in step 3)
- [ ] `pytest -q` exits 0; `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The site's absolute base URL is not available to `pages.py`/`feeds.py`
  (feeds need absolute `<link>`s) — report where the base lives and let the
  owner decide.
- `site.py` does not commit arbitrary new files under `build/site` (then
  feeds would never publish — report).
- `render.groups` or the Tag-order accessor was refactored since the
  excerpts (re-read before writing feeds.py).

## Maintenance notes

- Open questions deferred to the owner (do not decide these in code):
  Atom vs RSS (RSS chosen for maximum reader compatibility), whether a
  combined "all Tags" feed is wanted, and whether `other`/uncategorised
  Stories should appear anywhere.
- Feed size grows with history; if a feed ever passes ~5 MB, cap items to
  the most recent N (e.g. 200) — a follow-up plan, not this one.