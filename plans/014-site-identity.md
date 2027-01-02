# Plan 014 (UX audit, finding UX-02): Site identity — favicon, meta description, social card

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**:
> `git diff --stat cb9a4af..HEAD -- ainews/pages.py tests/test_digest.py`
> If either file changed, compare the excerpts below against live code; on
> mismatch, STOP and report.
>
> **Base**: branch `advisor/user-ux-plans` (plans 013–017, stacked on PR #3's
> code at `cb9a4af`). Create `advisor/014-site-identity` from the branch tip
> of plan 013 (`advisor/013-homepage-news`) — or from merged `main` if 013
> already landed. Plan 015 builds on this plan's head changes.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW — head-template additions plus one static asset write; no
  pipeline or data change.
- **Depends on**: 013 (both edit `pages.py`; run after it to keep diffs clean)
- **Category**: direction (user experience)
- **Planned at**: commit `cb9a4af`, 2027-01-02

## Why this matters

Every generated page's `<head>` (pages.py `page()`, lines 63–70) carries only
charset, viewport, title and an inline `<style>`. There is no favicon — the
browser tab shows a blank generic icon — no meta description, and no Open
Graph / Twitter card. A link shared on social media renders as a bare URL
with no title and no description, and the site looks unfinished in every
tab. For a product whose pitch is "look what's new in AI", the site should
look finished when shared. One edit to `page()` fixes every page at once:
index, day pages, Story pages, `/search/` and `/health/` all render through
it (verified: `health.py:66` imports `page as layout`, `search.py:78` calls
`pages.page`).

## Current state

- `ainews/pages.py`:
  - `page(title, body, root, script="")` (63–70), complete:

    ```python
    def page(title, body, root, script=""):
        return f"""<!doctype html>
    <html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{escape(title)}</title><style>{STYLE}</style></head>
    <body><main>{body}
    <footer><p><a href="{root}">All Digests</a></p></footer></main>{script}</body></html>
    """
    ```

    `root` is the path back to the site root and is already passed by every
    caller: `"./"` (index, line 188), `"../../../"` (day page, line 180),
    `"../../../../"` (Story page, line 149), `"../"` (search, search.py:78).
  - `write(date)` (202–224) writes the day's pages, the index, then
    `.nojekyll` (line 222), then `feeds.write_all()` and
    `search.write(...)`. The favicon write goes next to the `.nojekyll`
    touch.
  - `STYLE` (18–60): `--accent:#9a4d12` light / `#f0a35e` dark (lines 19, 22)
    — the favicon uses the light accent; favicons have no dark mode.
  - All file writes in this repo pass `encoding="utf-8"` (hard-won
    convention — keep it).
- `tests/test_digest.py`: `TestSearch` (line 422+) shows the pattern for
  testing `pages.write` against a temp `config.SITE`
  (`test_write_lands_index_json_and_page`, line 459) — copy that monkeypatch
  pattern for the favicon test. `TestPages` (186–224) shows the Story-page
  fixture pattern (`saved_edition`, lines 36–38).
- Vocabulary (`CONTEXT.md`): Edition, Story, Tag, Source, Digest. Never
  "article" or "post".

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass; baseline at planning time: **82 passed** (85 if plan 013 already landed) |
| Lint | `ruff check .` | no errors (line length 100; imports sorted) |

No API calls; everything here is offline and fixture-tested. Do not `git
push` or open a PR.

## Steps

1. **Branch**: `git checkout -b advisor/014-site-identity` (from plan 013's
   branch tip, or merged `main`). Run the drift check above.

2. **Favicon.** Add to `pages.py` (next to `STYLE`):

   ```python
   FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#9a4d12"/><text x="32" y="45" font-family="sans-serif" font-size="30" font-weight="bold" text-anchor="middle" fill="#fff">AI</text></svg>"""
   ```

   (`#9a4d12` is the light-mode `--accent`; keep the two in sync by comment.)
   In `write()`, next to the `.nojekyll` touch (line 222), add:

   ```python
   (config.SITE / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
   ```

   In `page()`'s head, after the viewport meta line, add
   `<link rel="icon" type="image/svg+xml" href="{root}favicon.svg">`.
   `root` resolves every depth: `"./favicon.svg"` from the index,
   `"../../../../favicon.svg"` from a Story page.

3. **Meta description + social card.** Add to `pages.py`:

   ```python
   DESCRIPTION = ("AI news digest published four Editions a day: Stories merged "
                  "from many Sources, grouped by Tag.")
   ```

   In `page()`'s head, after the `<title>` line, add (plain f-string lines,
   matching the file's style):

   ```python
   f'<meta name="description" content="{DESCRIPTION}">'
   f'<meta property="og:title" content="{escape(title)}">'
   f'<meta property="og:description" content="{DESCRIPTION}">'
   f'<meta property="og:type" content="website">'
   f'<meta name="twitter:card" content="summary">'
   f'<meta name="twitter:title" content="{escape(title)}">'
   f'<meta name="twitter:description" content="{DESCRIPTION}">'
   ```

   No `og:image` (see rejected findings) and no canonical link (same).

4. **Tests** — add to `tests/test_digest.py`:
   - In `TestPages`: `test_pages_carry_identity_meta` — reuse the fixture
     from `test_story_page_has_votes_then_the_story` (lines 218–224); assert
     the Story-page HTML contains `rel="icon"`, `name="description"`,
     `property="og:title"` and `twitter:card`.
   - New `class TestSiteIdentity` after `TestPages`:
     `test_write_emits_favicon` — copy `TestSearch`'s temp-`config.SITE`
     monkeypatch pattern (see `test_write_lands_index_json_and_page`,
     line 459): point `config.SITE` at `tmp_path`, create
     `tmp_path/data/2026-10-11-0630.json` with a `saved_edition` fixture
     dumped as JSON (the `saved_edition` helper, line 36, plus `json.dumps`),
     call `pages.write("2026-10-11")`, and assert `favicon.svg` exists under
     `tmp_path` and its text starts with `<svg`.

## Verify

- `pytest -q` → all pass. Expected **84 passed** from the 82 baseline
  (+2); if plan 013 already landed, **87** from its 85.
- `ruff check .` → no errors.
- Sanity: `python -c "from ainews import pages; print(pages.page('T', 'B', './'))"`
  prints a page whose head contains the icon link, description and og tags.

## Scope

- `ainews/pages.py`, `tests/test_digest.py`. Nothing else. Do not touch
  `render.py`, `search.py`, `feeds.py`, `health.py`, `config/`, or `STYLE`.

## STOP conditions

- The drift check shows `page()` or `write()` changed since `cb9a4af` →
  STOP and report.
- `page()` is called anywhere with positional arguments beyond `root`, or a
  caller builds its own `<head>` instead of using `page()` in a way this plan
  would break (grep `page(` across `ainews/` first; known callers: the three
  in `pages.py`, `search.py:78`, `health.py:66`) → STOP and report.
- `pages.write` cannot run against a temp `config.SITE` without network or
  API access (it should not — feeds/search are pure file writes) → STOP and
  report.
- `pytest -q` fails for any reason not caused by this plan's changes → STOP.

## Done criteria

- Every generated page's head contains: icon link (root-relative), meta
  description, og:title/og:description/og:type, twitter:card/title/
  description. `favicon.svg` exists at the site root after any `write()`.
  Title escaping is unchanged (a title with `<` still escapes). All tests
  green, lint clean, no files outside scope touched, status row updated.

## Findings considered and rejected

- **`og:image`**: rejected — the social platforms that matter do not render
  SVG images, and generating a PNG inside the publisher means committing
  binary-asset handling to this plan for little gain. Revisit with a real
  image asset if social sharing becomes a priority.
- **Canonical `<link rel="canonical">`**: rejected — `page()` does not know
  its own path; threading a URL through every caller is churn for a static
  site where canonical matters least. Revisit if SEO becomes a goal.
- **Emoji favicon via data URI**: rejected — emoji in data URIs have
  inconsistent encoding behaviour across browsers; a written `favicon.svg`
  file is deterministic and testable.
- **Per-page descriptions**: rejected for now — one constant keeps the change
  small; per-day or per-Story descriptions can be derived from the newest
  Story later without changing any callers.