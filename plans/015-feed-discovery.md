# Plan 015 (UX audit, finding UX-03): Make the RSS feeds discoverable — head links, a feeds index, a nav link

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**:
> `git diff --stat cb9a4af..HEAD -- ainews/pages.py ainews/feeds.py tests/test_digest.py`
> If any changed, compare the excerpts below against live code; on mismatch,
> STOP and report.
>
> **Base**: branch `advisor/user-ux-plans` (plans 013–017). Create
> `advisor/015-feed-discovery` from the tip of plan 014
> (`advisor/014-site-identity`) — or from merged `main` if 013/014 already
> landed. The head edits anchor on 014's output lines; if 014 has not landed,
> anchor on the viewport-meta line instead and note the substitution.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW — additive links and one small generated page; no pipeline
  change.
- **Depends on**: 014 (head template), 013 (index header nav). Run after both.
- **Category**: direction (user experience)
- **Planned at**: commit `cb9a4af`, 2027-01-02

## Why this matters

Plan 010 built one RSS feed per Tag (`feeds.write_all()`, feeds.py:52–85,
called from `pages.write` at pages.py:223) — but nothing on the site links
to them. There is no `<link rel="alternate">` autodiscovery in any page
head and no visible "feeds" link, so a reader has no way to find the feeds
without knowing the URL pattern. Feed readers and browser extensions rely
on autodiscovery links; a human relies on a visible link. This plan makes
the feeds findable with three small additions. (The feeds themselves ship
with PR #3; the links are harmless before that merge and useful after.)

## Current state

- `ainews/pages.py`:
  - `page(title, body, root, script="")` (63–70) — the single head template
    (index, day pages, Story pages, `/search/`, `/health/` all use it;
    `health.py:66` imports it as `layout`, `search.py:78` calls it). After
    plan 014 the head carries icon + description + social meta; this plan
    inserts after those lines. `pages.py` imports `config` at top level
    (uses `config.settings()` at line 86, `config.SITE` at 212), and
    `config.tags()` yields the 11 Tag names (used at line 210).
  - `index_page(dates)` header (after plan 013, lines ~185–186):

    ```python
    body = (f"<header><h1>AI Digest</h1><p>What's new in AI, four Editions a day. "
            f'<a href="health/">Source health</a> · <a href="search/">Search</a></p></header>'
            ...)
    ```
- `ainews/feeds.py`:
  - `write_all()` (52–85): builds `per_tag` entries from every saved Edition
    (via a deferred `from ainews import pages`, line 60), then for each Tag
    writes `feeds/<tag>.xml` (lines 75–84) and prints a summary (line 85).
    `tags = sorted(set(config.tags()) | set(per_tag))` (line 77).
  - Feeds land under `config.SITE / "feeds"` (line 75).
- `tests/test_digest.py`: `TestFeeds` (line 370+) shows the tmp-`config.SITE`
  pattern for exercising `feeds.write_all()`; `TestPages` (186+) for page
  output. Vocabulary (`CONTEXT.md`): Tag, Story, Source, Digest.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass; baseline at planning time: **82 passed** (+2 per landed plan in the stack) |
| Lint | `ruff check .` | no errors (line length 100; imports sorted) |

No API calls. Do not `git push` or open a PR.

## Steps

1. **Branch**: `git checkout -b advisor/015-feed-discovery` (from plan 014's
   tip, or merged `main`). Run the drift check above.

2. **Autodiscovery links in every page head.** In `pages.py:page()`, build
   the links before the return and insert them into the head after the meta
   description block (plan 014's lines):

   ```python
   feed_links = "".join(
       f'<link rel="alternate" type="application/rss+xml" title="AI Digest — {t}" '
       f'href="{root}feeds/{t}.xml">'
       for t in config.tags())
   ```

   `root` resolves the depth from every page type (`"./"` from the index,
   `"../"` from search, etc.), matching how the footer's "All Digests" link
   already works. One `<link>` per Tag (11), in `config.tags()` order.

3. **A feeds index page.** In `feeds.py:write_all()`, after the per-Tag
   loop (line 84) and before the final `print` (line 85), write a styled
   index using the site's own layout (pages is already imported at line 60):

   ```python
   items = "".join(f'<li><a href="{t}.xml">ai-news — {t}</a></li>' for t in tags)
   body = ("<p>One RSS feed per Tag — a Story appears under every Tag it "
           "carries.</p>" f'<ul class="stories">{items}</ul>')
   (out / "index.html").write_text(pages.page("AI Digest feeds", body, root="../"),
                                   encoding="utf-8")
   ```

   (`pages.page` signature is `(title, body, root, script="")`; `root="../"`
   because the file lives one level below the site root, exactly like the
   search page.)

4. **Visible nav link.** In `pages.py:index_page`'s header, extend the nav
   paragraph: `<a href="search/">Search</a>` becomes
   `<a href="search/">Search</a> · <a href="feeds/index.html">Feeds</a>`.
   Keep the existing wording and separators.

5. **Tests** — add to `tests/test_digest.py`:
   - In `TestFeeds`: `test_write_all_emits_a_feed_index` — copy the
     existing TestFeeds setup (tmp `config.SITE` + saved Edition fixtures,
     lines 370+); after `feeds.write_all()`, assert `feeds/index.html`
     exists and contains one `<a href="…xml">` per Tag in `config.tags()`.
   - In `TestPages`: `test_page_head_advertises_tag_feeds` — reuse the
     Story-page fixture pattern (lines 218–224); assert the HTML contains
     `rel="alternate"`, `type="application/rss+xml"` and `feeds/models.xml`.

## Verify

- `pytest -q` → all pass. Expected **86 passed** from the 82 baseline (+2);
  add the count of any plans already landed in the stack (013: +3, 014: +2).
- `ruff check .` → no errors.
- Sanity: `python -c "from ainews import pages; print(pages.page('T', 'B', './'))"`
  → head contains 11 `rel="alternate"` links.

## Scope

- `ainews/pages.py`, `ainews/feeds.py`, `tests/test_digest.py`. Nothing
  else. Do not change feed content, ordering, or the `print` summary; do not
  touch `search.py`, `health.py`, `config/`.

## STOP conditions

- The drift check shows `page()`, `index_page` or `write_all` changed since
  `cb9a4af` in ways that move the quoted lines → STOP and report.
- `pages.page` is called with a `root` that does not point back to the site
  root (all current callers do) → STOP and report.
- `feeds.write_all()` cannot run against a temp `config.SITE` without
  network or API access → STOP and report.
- `pytest -q` fails for any reason not caused by this plan's changes → STOP.

## Done criteria

- Every generated page head contains one `<link rel="alternate"
  type="application/rss+xml">` per Tag, pointing at a root-relative
  `feeds/<tag>.xml`. `feeds/index.html` exists after any `write_all()` and
  lists every Tag feed with site styling. The index page header shows a
  "Feeds" link. All tests green, lint clean, no files outside scope touched,
  status row updated.

## Findings considered and rejected

- **Footer link instead of header nav**: rejected — the footer is shared by
  every page and would advertise feeds on Story pages too, where the header
  nav is the established pattern for site-level links (Source health, Search).
- **A per-day feeds link**: rejected — feeds are per-Tag and accumulate
  across days; one index page is the honest surface.
- **Generating the index with ElementTree like the feeds**: rejected —
  reusing `pages.page` gives the index the site's styling and escaping for
  free, and `pages` is already imported in `write_all`.