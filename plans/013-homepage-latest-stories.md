# Plan 013 (UX audit, finding UX-01): The homepage shows the latest Stories, then a month-grouped archive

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
> code at `cb9a4af`). Create `advisor/013-homepage-news` from it. If PR #3 is
> already merged into `main`, branch from `main` instead — the excerpts are
> identical either way.

## Status

- **Priority**: P1
- **Effort**: M
- **Risk**: LOW — additive HTML/CSS in one generator function; no pipeline,
  data-format or API change.
- **Depends on**: none (first in the 013–017 stack; the others build on it)
- **Category**: direction (user experience)
- **Planned at**: commit `cb9a4af`, 2027-01-02

## Why this matters

The homepage is the face of the product, and today it shows no news at all.
`pages.py:index_page` (lines 183–188) renders a flat `<ol>` of every day's
date link — 100+ entries and growing by four per day — with no headlines, no
grouping, and no way to see what's new without clicking dates one by one. A
reader arriving at the site sees a calendar, not a digest. Showing the newest
day's Stories at the top, and grouping the archive by month, makes the
homepage eye-catching and the archive browsable. This is the highest-leverage
visual fix in the audit: one page, the first one every visitor sees.

## Current state

- `ainews/pages.py`:
  - `index_page(dates)` (183–188), complete:

    ```python
    def index_page(dates):
        items = "".join(f'<li><a href="{d.replace("-", "/")}/">{d}</a></li>' for d in dates)
        body = (f"<header><h1>AI Digest</h1><p>What's new in AI, four Editions a day. "
                f'<a href="health/">Source health</a> · <a href="search/">Search</a></p></header>'
                f'<ol class="days">{items}</ol>')
        return page("AI Digest", body, root="./")
    ```

  - `day_editions(date)` (191–194): reads the saved Edition JSON files
    (`config.SITE/data/<date>-<hhmm>.json`), sorted newest Edition first.
  - `all_dates()` (197–199): every day with saved Editions, newest first.
  - `write(date)` (202–224): the only caller of `index_page` —
    `(config.SITE / "index.html").write_text(index_page(all_dates()),
    encoding="utf-8")` (line 221).
  - `story_path(sid)` (80–82): `"2026-10-11-1130-3"` → `"2026-10-11/1130-3/"`
    — already relative to the site root, which is exactly what the index needs.
  - `story_id(saved, index)` (75–77): builds the Story id from a saved Edition.
  - Day-page Story rows (inside `edition_section`, lines 164–169) render each
    Story as `<li><a href="…">{title}</a><span class="meta">{coverage_note(story)}</span></li>`.
    Saved Stories already carry `coverage` (confirmed by the fixtures:
    `render.order` attaches `items`/`coverage`/`newest` before a Story is
    saved — see `tests/test_digest.py:36-38` `saved_edition`), so
    `coverage_note` works directly on saved Stories.
  - Names already available in `pages.py` for this work: `escape`,
    `coverage_note`, `story_id`, `story_path`, `day_editions`, `config`.
- `STYLE` (pages.py:18–60) already styles `ol.days` (line 51–52:
  `ol.days li { padding:10px 0; border-bottom:1px solid var(--line); }`) and
  `.meta` (line 38). Reuse both; add only what step 4 specifies.
- Vocabulary (`CONTEXT.md`): Edition, Story, Tag, Source, Digest. Never
  "article" or "post" — not in code, comments, or test names.

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass; baseline at planning time: **82 passed** |
| Lint | `ruff check .` | no errors (line length 100; imports sorted) |

Do not run `python -m ainews.curate`, `python -m ainews.eval`, or anything
that calls the Anthropic API; this plan is fixture-tested and fully offline.
Do not `git push` or open a PR (repo ground rule for plan executors).

## Steps

1. **Branch**: `git checkout -b advisor/013-homepage-news` (from
   `advisor/user-ux-plans`, or from merged `main`). Run the drift check above.

2. **Add a latest-day preview.** Add a module-level helper next to
   `index_page`:

   ```python
   def latest_preview(date, limit=12):
       """Titles of the newest day's Stories, newest Edition first."""
       parts, shown = [], 0
       for saved in day_editions(date):
           stories = saved["stories"]
           if not stories:
               continue
           rows = []
           for index, story in enumerate(stories):
               if shown >= limit:
                   break
               sid = story_id(saved, index)
               rows.append(f'<li><a href="{story_path(sid)}">{escape(story["title"])}</a>'
                           f'<span class="meta">{coverage_note(story)}</span></li>')
               shown += 1
           if rows:
               parts.append(f"<h3>{saved['edition']} Edition · {len(stories)} Stories</h3>"
                            f'<ul class="stories">{"".join(rows)}</ul>')
           if shown >= limit:
               break
       return "".join(parts)
   ```

   Mind these details:
   - The Edition heading wording matches `edition_section` line 160
     (`"{edition} Edition · {n} Stories"`); `len(stories)` is the Edition's
     count even when the 12-row cap truncates its list.
   - Row markup matches day-page rows (lines 168–169) but with root-relative
     links (`story_path(sid)`, not `sid[11:]/`).
   - Skip Editions with no Stories; skip an Edition heading entirely if the
     cap was reached before it contributed a row.
   - `index_page` wraps the result: `<h2>Latest Stories</h2>` + the returned
     blocks, only when `dates` is non-empty and `latest_preview` is
     non-empty. An empty day (no Stories anywhere) shows no preview block.
   - Keep it deterministic — no sorting beyond what `day_editions` already
     gives (newest Edition first).

3. **Month-group the archive.** Add module-level:

   ```python
   MONTHS = ["January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"]
   ```

   In `index_page`, when `dates` is non-empty, emit: the header (unchanged,
   lines 185–186) → `<h2>Latest Stories</h2>` + `latest_preview(dates[0])`
   (if non-empty) → `<h2>Archive</h2>` → per month, a `<h3>` month label and
   an `<ol class="days">` with that month's day links (same `<li><a>` markup
   as today). Months appear newest-first, following the order of `dates`:

   ```python
   def archive_html(dates):
       parts = []
       for ym in dict.fromkeys(d[:7] for d in dates):  # order-preserving, newest first
           label = f"{MONTHS[int(ym[5:7]) - 1]} {ym[:4]}"
           items = "".join(f'<li><a href="{d.replace("-", "/")}/">{d}</a></li>'
                           for d in dates if d.startswith(ym))
           parts.append(f'<h3>{label}</h3><ol class="days">{items}</ol>')
       return "".join(parts)
   ```

   No date library, no locale. Every day link must still appear exactly once
   — the archive contains the full `dates` list, unchanged in content. When
   `dates` is empty, keep today's behaviour (header, empty archive).

4. **Tap-target padding** (design-audit nit: day links measured 19–21 px
   tall on desktop). In `STYLE`, after the `ol.days li` rule (line 52), add:

   ```css
   ol.days li a { display:inline-block; padding:8px 0; }
   ```

   Nothing else in `STYLE` changes in this plan.

5. **Tests** — add `class TestHomepage` to `tests/test_digest.py` directly
   after `TestPages` (which ends at line 224), using the module helpers
   `saved_edition(day, stories, failed=(), edition=...)` and `story(title,
   tags, item_ids)` (lines 19–38):
   - `test_homepage_shows_latest_day_stories_above_archive`: two days —
     `"2026-10-12"` with `saved_edition("2026-10-12", [story("Fresh", ["models"], ["a1"])])`
     and `"2026-10-11"` with a Story `"Old"`. Build `dates = ["2026-10-12",
     "2026-10-11"]`, call `pages.index_page(dates)`, and assert: "Fresh"
     appears; its position is before the `<h2>Archive</h2>` marker; both day
     links (`2026-10-12/` and `2026-10-11/`) still appear.
   - `test_homepage_groups_archive_by_month`: two days in different months
     (e.g. `"2026-10-12"` and `"2026-09-30"`); assert "October 2026" and
     "September 2026" both appear, and each month label's index is before
     its own day link's index.
   - `test_homepage_empty_dates_still_renders`: `pages.index_page([])` returns
     a page containing the header and no day links; does not raise.

## Verify

- `pytest -q` → all pass. Expected **85 passed** (82 + 3).
- `ruff check .` → no errors.
- Sanity (offline, no data needed):
  `python -c "from ainews import pages; print(pages.index_page([]))"` →
  prints a valid page with the header and no crash. (Local
  `config.SITE/data` may be empty; that is expected and not a failure.)

## Scope

- `ainews/pages.py`, `tests/test_digest.py`. Nothing else. In particular:
  do not touch `render.py`, `search.py`, `feeds.py`, `health.py`, `config/`,
  or `STYLE` beyond the one rule in step 4.

## STOP conditions

- The drift check shows `pages.py` or `test_digest.py` changed since `cb9a4af`
  in ways that move the quoted line numbers or alter the `index_page` body →
  STOP and report.
- `index_page` has callers other than `write()` (grep `index_page(` across
  the repo before relying on line 221 being the only one) → STOP and report.
- Saved Edition Stories lack `coverage` (the day page would already be
  broken; if a fixture reveals it) → STOP and report.
- `pytest -q` fails for any reason not caused by this plan's changes → STOP.

## Done criteria

- Homepage HTML order: header → `Latest Stories` (newest Edition first,
  ≤ 12 rows, each a link to its Story page with a coverage meta) →
  `Archive` → per-month day links. Every day that had a link before still
  has one. Day links have a comfortable tap height. All tests green, lint
  clean, no files outside scope touched, status row updated.

## Findings considered and rejected

- **Pagination of the archive**: rejected for now — month grouping already
  tames 100+ links; pagination adds generated pages or JS and a stale-data
  surface for little gain. Revisit if the archive passes ~2 years of days.
- **Reusing `edition_section` verbatim for the preview**: rejected — it emits
  day-relative Story links (`sid[11:]/`, line 168) and per-Tag `<h3>` groups;
  the index needs root-relative links and a flatter list. Copy the row shape,
  not the function.
- **Month grouping with `datetime` formatting**: rejected — plain string
  slicing plus a `MONTHS` list keeps the generator dependency-free and
  deterministic.