# Plan 017 (UX audit, findings UX-05/06/07): Story prev/next links, one day-level warning, a labelled search box

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**:
> `git diff --stat cb9a4af..HEAD -- ainews/pages.py ainews/search.py tests/test_digest.py`
> If any changed, compare the excerpts below against live code; on mismatch,
> STOP and report.
>
> **Base**: branch `advisor/user-ux-plans` (plans 013–017). Create
> `advisor/017-story-nav` from the tip of plan 016
> (`advisor/016-tag-chips`) — or from merged `main` if the earlier plans
> already landed.

## Status

- **Priority**: P3
- **Effort**: S
- **Risk**: LOW — additive navigation, one relocated warning, one attribute;
  no data or pipeline change.
- **Depends on**: 016 (stack order; this plan edits `story_page` and
  `write()`, which 016 also touches).
- **Category**: direction (user experience) + accessibility
- **Planned at**: commit `cb9a4af`, 2027-01-02

## Why this matters

Three small user-facing gaps, found by using the site as a reader:

1. **Story pages are dead ends.** A Story page offers only "← AI Digest ·
   date" (pages.py:134–135). Reading a day means opening a Story, bouncing
   back to the day page, and clicking the next one — four extra clicks per
   Story. Prev/next links within the day make reading a continuous flow.
2. **Day pages repeat the same warning.** `edition_section` (pages.py:162–163)
   emits the "⚠️ Unavailable this Edition: …" note once per Edition; on a day
   with three Editions where the same Source failed, the reader sees the same
   sentence three times (verified on the live site, 2027-01-02). One
   day-level warning listing the unavailable Sources says it once.
3. **The search box has no accessible name.** search.py:74 gives the input a
   placeholder but no `<label>` and no `aria-label` — a known accessibility
   gap (placeholders are not accessible names; some screen readers announce
   nothing or the placeholder unreliably). One attribute fixes it.

## Current state

- `ainews/pages.py`:
  - `story_page(story, sid, saved)` (127–149); nav line 134–135:

    ```python
    nav = (f'<nav><a href="../">← AI Digest · {saved["date"]}</a>'
           f' · {saved["edition"]} Edition</nav>')
    ```

    Callers: `write()` (line 220) and tests (`TestPages` line 221,
    `TestTagMarker` lines 243–244) — all positional, three arguments.
  - `edition_section(saved, tag_order)` (154–171); the per-Edition warning at
    lines 162–163:

    ```python
    if saved["failed"]:
        parts.append(f'<p class="warning">⚠️ {escape(unavailable_note(saved["failed"]))}</p>')
    ```

    `unavailable_note` (render.py:100–102) joins `f["name"]` values; saved
    `failed` entries look like `{"source": "x", "name": "x"}`
    (fixture: tests/test_digest.py:37).
  - `day_page(date, editions, tag_order)` (174–180); body is
    `head + "\n".join(edition_section(e, tag_order) for e in editions)`
    (line 179).
  - `write(date)` (202–224); the Story loop (215–220):

    ```python
    for saved in editions:
        for index, story in enumerate(saved["stories"]):
            sid = story_id(saved, index)
            out = config.SITE / story_path(sid)
            out.mkdir(parents=True, exist_ok=True)
            (out / "index.html").write_text(story_page(story, sid, saved), encoding="utf-8")
    ```

    `editions = day_editions(date)` (line 211) is newest Edition first; the
    day page renders Editions in that same order, so display order == this
    iteration order.
  - Sibling Story links on the day page use `href="{sid[11:]}/"` (line 168) —
    from `/YYYY/MM/DD/HHMM-N/` that resolves to the sibling directory. Same
    pattern works from a Story page to its siblings.
- `ainews/search.py`: the search page body (72–76):

  ```python
  body = """<h1>Search</h1>
  <p class="meta">Filters the whole archive in your browser — nothing is sent anywhere.</p>
  <input id="q" type="search" placeholder="What did the digest say about…"
         autocomplete="off" style="font:inherit; padding:8px; width:100%">
  <ul class="stories" id="results"></ul>"""
  ```
- `tests/test_digest.py`: `TestPages` (186–224), `TestSearch` (422+, pattern
  at 451 for page output). Vocabulary (`CONTEXT.md`): Story, Edition, Tag,
  Source, Digest.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass; baseline at planning time: **82 passed** (+ the counts of plans already landed in the stack) |
| Lint | `ruff check .` | no errors (line length 100; imports sorted) |

No API calls. Do not `git push` or open a PR.

## Steps

1. **Branch**: `git checkout -b advisor/017-story-nav` (from plan 016's tip,
   or merged `main`). Run the drift check above.

2. **Prev/next in `write()` and `story_page`.** In `write()`, replace the
   Story loop (215–220) with:

   ```python
   ordered = [(saved, index, story) for saved in editions
              for index, story in enumerate(saved["stories"])]
   sids = [story_id(saved, index) for saved, index, _ in ordered]
   for n, (saved, index, story) in enumerate(ordered):
       sid = sids[n]
       prev_sid = sids[n - 1] if n else None
       next_sid = sids[n + 1] if n + 1 < len(sids) else None
       out = config.SITE / story_path(sid)
       out.mkdir(parents=True, exist_ok=True)
       (out / "index.html").write_text(
           story_page(story, sid, saved, prev_sid=prev_sid, next_sid=next_sid),
           encoding="utf-8")
   ```

   Semantics (do not flip): `editions` is newest-first, matching the day
   page's display order, so `prev_sid` is the Story shown *above* this one on
   the day page (newer) and `next_sid` the one *below* (older).

   In `story_page`, change the signature to
   `def story_page(story, sid, saved, prev_sid=None, next_sid=None):` (the
   defaults keep every existing caller and test working), and extend the nav:

   ```python
   steps = []
   if prev_sid:
       steps.append(f'<a href="../{prev_sid[11:]}/">← Previous Story</a>')
   if next_sid:
       steps.append(f'<a href="../{next_sid[11:]}/">Next Story →</a>')
   nav = (f'<nav><a href="../">← AI Digest · {saved["date"]}</a>'
          f' · {saved["edition"]} Edition'
          + (f' · {" · ".join(steps)}' if steps else "") + "</nav>")
   ```

3. **One warning per day page.** Delete lines 162–163 from `edition_section`
   (the per-Edition `if saved["failed"]:` block). In `day_page`, after
   `head` (line 178) and before the sections, add:

   ```python
   seen = []
   for e in editions:
       for f in e["failed"]:
           if f["name"] not in seen:
               seen.append(f["name"])
   warning = (f'<p class="warning">⚠️ Unavailable today: {escape(", ".join(seen))}. '
              f'Their news will appear in a later Edition.</p>') if seen else ""
   body = head + (("\n" + warning) if warning else "") + "\n".join(
       edition_section(e, tag_order) for e in editions)
   ```

   `render.unavailable_note` stays as-is — the Markdown Digest and Telegram
   messages keep their per-Edition wording (they are different surfaces;
   do not touch render.py or telegram.py).

4. **Labelled search box.** In `search.py` (lines 74–75), add the attribute:

   ```python
   <input id="q" type="search" placeholder="What did the digest say about…"
          autocomplete="off" aria-label="Search the digest" style="font:inherit; padding:8px; width:100%">
   ```

5. **Tests** — add to `tests/test_digest.py`:
   - In `TestPages`: `test_story_page_links_prev_and_next` — two Editions of
     one day (`saved_edition("2026-10-11", [story("A", ["models"], ["a1"]),
     story("B", ["agents"], ["b1"])])` and the same day at edition `"11:30"`
     with two Stories), four Stories total. Call `pages.story_page` for the
     middle Stories with the `prev_sid`/`next_sid` values `write()` would
     pass (sequence: 11:30-1, 11:30-2, 06:30-1, 06:30-2, newest first):
     assert the first Story's page has no "Previous Story" link, the last
     has no "Next Story" link, and a middle Story links to both siblings
     with `href="../0630-1/"`-style relative paths.
   - In `TestPages`: `test_day_page_warns_once_per_day` — two Editions of one
     day, both with `failed=("verge",)`; assert the day-page HTML contains
     "Unavailable today" exactly once (`html.count("Unavailable") == 1`) and
     names `verge` exactly once.
   - In `TestSearch`: `test_search_input_has_accessible_label` — follow the
     page-output pattern of `test_search_page_has_an_input_and_the_inline_filter`
     (line 451); assert the page HTML contains
     `aria-label="Search the digest"`.

## Verify

- `pytest -q` → all pass. Expected **85 passed** from the 82 baseline (+3);
  add the counts of plans already landed in the stack (013: +3, 014: +2,
  015: +2, 016: +2 → 94 if all four landed).
- `ruff check .` → no errors.
- Sanity: `python -c "from ainews import pages; s={'date':'2026-10-11','edition':'06:30','failed':[],'stories':[]}; print(pages.story_page.__doc__ or pages.story_page('T', '2026-10-11-0630-1', s))"`
  runs offline and prints a Story page without prev/next links.

## Scope

- `ainews/pages.py`, `ainews/search.py`, `tests/test_digest.py`. Nothing
  else. Do not touch `render.py`, `telegram.py`, `feeds.py`, `config/`, or
  the Markdown Digest wording.

## STOP conditions

- The drift check shows `story_page`, `edition_section`, `day_page`, `write`
  or the search body changed since `cb9a4af` → STOP and report.
- `story_page` has callers outside `pages.py` and `tests/` (grep
  `story_page(` across the repo) → STOP and report.
- `write()`'s iteration order and the day page's display order disagree
  (both must be newest-Edition-first; verify against lines 211 and 179) →
  STOP and report.
- `pytest -q` fails for any reason not caused by this plan's changes → STOP.

## Done criteria

- Every Story page except the first of its day links to the previous Story,
  and every page except the last links to the next; links are
  day-relative (`../HHMM-N/`). Every day page shows at most one "Unavailable
  today" warning listing each failed Source once. The search input has an
  accessible name. All existing tests still pass unchanged (the new
  `story_page` parameters default to None). All tests green, lint clean, no
  files outside scope touched, status row updated.

## Findings considered and rejected

- **Vote buttons above the title** (pages.py:136–141, before `<h1>`):
  rejected as a change — the module docstring (line 5) documents the
  placement as intentional ("👍/👎 at the top"), and `TestPages` pins it
  (line 222). Moving votes below the title is a defensible design tweak
  (Hacker News puts them under), but it contradicts a documented decision;
  left to the owner. If the owner wants it, it is a two-line swap plus one
  test update — not worth a plan on its own.
- **Per-Tag prev/next navigation**: rejected — Stories cross Tag groups
  within an Edition; day-level sequence is the honest unit.
- **Removing `unavailable_note` from render.py too**: rejected — the Markdown
  Digest and Telegram messages are per-Edition surfaces where the note is
  correct; only the day page merges Editions.
- **A `<label>` element for the search box instead of `aria-label`**:
  rejected — there is no visible label text to associate (the placeholder is
  the label by design), and `aria-label` on the input is the standard fix
  for placeholder-only inputs.