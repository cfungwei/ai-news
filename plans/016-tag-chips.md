# Plan 016 (UX audit, finding UX-04): Tag chips get a colour and an emoji per Tag

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**:
> `git diff --stat cb9a4af..HEAD -- ainews/pages.py tests/test_digest.py`
> If either changed, compare the excerpts below against live code; on
> mismatch, STOP and report.
>
> **Base**: branch `advisor/user-ux-plans` (plans 013–017). Create
> `advisor/016-tag-chips` from the tip of plan 015
> (`advisor/015-feed-discovery`) — or from merged `main` if the earlier plans
> already landed.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW — CSS classes plus chip markup on one page type; no
  pipeline, data or API change.
- **Depends on**: 015 (stack order; both edit `STYLE`/`page()`-adjacent code)
- **Category**: direction (user experience)
- **Planned at**: commit `cb9a4af`, 2027-01-02

## Why this matters

Story pages show their Tags as chips (pages.py:128), but every chip is the
same grey (`--tag-bg`, STYLE lines 39–40) — the site's most identity-rich
vocabulary, Tag, is visually anonymous. Meanwhile the codebase already fixes
a one-to-one Tag→emoji map (`render.py:13-15`, `EMOJI`), used for the
Markdown Digest and Telegram headings (`group_heading`, render.py:70–71).
Giving each chip its hue and emoji makes Stories scannable at a glance and
carries the digest's identity onto the site — the "eye-catching" ask of this
audit, at minimal cost.

## Current state

- `ainews/pages.py`:
  - Story-page chips (line 128, inside `story_page`):

    ```python
    tags = "".join(f'<span class="tag">{escape(t)}</span>' for t in story["tags"])
    ```

    rendered at line 142 as `<p class="meta">{tags}{fallback} · {coverage_note(story)}</p>`.
  - `STYLE` (18–60): `.tag` base rule at lines 39–40:

    ```css
    .tag { display:inline-block; background:var(--tag-bg); border-radius:4px; padding:0 6px;
           font-size:12px; margin-right:4px; }
    ```

    Palette vars (lines 19–23): light `--tag-bg:#f0ebe2`, dark `#26231f`;
    dark mode switches via `@media (prefers-color-scheme: dark)`.
  - Import line 16 (extend it here):

    ```python
    from ainews.render import coverage_note, group_heading, groups, tagger_marker, unavailable_note
    ```
- `ainews/render.py`: `EMOJI` (13–15) maps all 11 Tags — models 🧠,
  research 📄, agents 🤖, tools 🛠, open-source 🔓, products 📱, industry 💼,
  policy ⚖️, hardware 🔌, robotics 🦾, other 📰. `config/tags.yaml` defines
  the same 11 Tags; validation rejects unknown Tags, but pages must still
  render gracefully if one ever slips through (`EMOJI.get` with a default).
- `tests/test_digest.py`: `TestPages` (186–224) and `TestTagMarker`
  (227–244) show the fixture patterns; `TAG_ORDER` (line 10) lists the Tags.
- Vocabulary (`CONTEXT.md`): Tag, Story, Edition, Source. Never "article".

## Commands you will need

| Purpose | Command | Expected |
|---------|---------|----------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass; baseline at planning time: **82 passed** (+ the counts of plans already landed in the stack) |
| Lint | `ruff check .` | no errors (line length 100; imports sorted — `EMOJI` sorts before the lowercase names on line 16) |

No API calls. Do not `git push` or open a PR.

## Steps

1. **Branch**: `git checkout -b advisor/016-tag-chips` (from plan 015's tip,
   or merged `main`). Run the drift check above.

2. **Chip markup.** Extend the render import (line 16) with `EMOJI`, then
   replace line 128 with a small helper next to `story_page`:

   ```python
   def tag_chip(tag):
       emoji = EMOJI.get(tag, "")
       inner = f'<span aria-hidden="true">{emoji}</span> {escape(tag)}' if emoji else escape(tag)
       return f'<span class="tag tag-{escape(tag)}">{inner}</span>'
   ```

   and `tags = "".join(tag_chip(t) for t in story["tags"])`.
   The emoji is decorative: `aria-hidden="true"` keeps screen readers from
   announcing "brain models" while sighted readers get the visual. An unknown
   Tag still renders — no emoji, class falls back to `tag-<name>` with no CSS
   match, base `.tag` styling applies.

3. **Per-Tag colours in `STYLE`.** After the `.tag` base rule (lines 39–40),
   add one rule per Tag — a coloured border and matching text on the neutral
   chip background. Keep light-mode lightness ≤ 42% so chip text holds
   ≥ 4.5:1 contrast on `--tag-bg` (#f0ebe2), and dark-mode text ≥ 60% on
   #26231f. Starting block (light):

   ```css
   .tag-models { border:1px solid hsl(20 70% 38%); color:hsl(20 70% 38%); }
   .tag-research { border:1px solid hsl(262 55% 42%); color:hsl(262 55% 42%); }
   .tag-agents { border:1px solid hsl(150 55% 32%); color:hsl(150 55% 32%); }
   .tag-tools { border:1px solid hsl(205 65% 36%); color:hsl(205 65% 36%); }
   .tag-open-source { border:1px solid hsl(35 75% 34%); color:hsl(35 75% 34%); }
   .tag-products { border:1px solid hsl(330 55% 42%); color:hsl(330 55% 42%); }
   .tag-industry { border:1px solid hsl(185 55% 32%); color:hsl(185 55% 32%); }
   .tag-policy { border:1px solid hsl(0 60% 42%); color:hsl(0 60% 42%); }
   .tag-hardware { border:1px solid hsl(45 75% 32%); color:hsl(45 75% 32%); }
   .tag-robotics { border:1px solid hsl(105 50% 32%); color:hsl(105 50% 32%); }
   .tag-other { border:1px solid var(--line); color:var(--muted); }
   ```

   and inside the existing dark block (lines 21–23), the same ten hues with
   lightness 60% (`.tag-other` needs no override — its vars adapt):

   ```css
   .tag-models { border-color:hsl(20 70% 60%); color:hsl(20 70% 60%); }
   .tag-research { border-color:hsl(262 55% 60%); color:hsl(262 55% 60%); }
   .tag-agents { border-color:hsl(150 55% 60%); color:hsl(150 55% 60%); }
   .tag-tools { border-color:hsl(205 65% 60%); color:hsl(205 65% 60%); }
   .tag-open-source { border-color:hsl(35 75% 60%); color:hsl(35 75% 60%); }
   .tag-products { border-color:hsl(330 55% 60%); color:hsl(330 55% 60%); }
   .tag-industry { border-color:hsl(185 55% 60%); color:hsl(185 55% 60%); }
   .tag-policy { border-color:hsl(0 60% 60%); color:hsl(0 60% 60%); }
   .tag-hardware { border-color:hsl(45 75% 60%); color:hsl(45 75% 60%); }
   .tag-robotics { border-color:hsl(105 50% 60%); color:hsl(105 50% 60%); }
   ```

   The hues are a starting point, not gospel: if a hue reads poorly against
   the chip background, adjust lightness within the stated bounds — never
   change the hue mapping (one hue per Tag, stable).

4. **Tests** — add to `tests/test_digest.py`, a new `class TestTagChips`
   after `TestTagMarker` (ends line 244), using the `saved_edition`/`story`
   helpers:
   - `test_story_page_chips_carry_emoji_and_class`: a Story tagged
     `["models", "open-source"]` → HTML contains `class="tag tag-models"`
     with `🧠` inside an `aria-hidden="true"` span, and `class="tag
     tag-open-source"` with `🔓`.
   - `test_story_page_unknown_tag_still_renders`: a Story tagged `["nope"]`
     → HTML contains `class="tag tag-nope"` and the text `nope`; no emoji;
     no exception.

## Verify

- `pytest -q` → all pass. Expected **84 passed** from the 82 baseline (+2);
  add the counts of plans already landed in the stack (013: +3, 014: +2,
  015: +2 → 91 if all three landed).
- `ruff check .` → no errors.
- Contrast sanity (offline, optional): compute the chip text/background
  contrast for the lightest hue used (`hsl(... 42%)`) against `#f0ebe2` and
  confirm ≥ 4.5:1; if not, lower lightness until it is.

## Scope

- `ainews/pages.py`, `tests/test_digest.py`. Nothing else. Do not touch
  `render.py` (EMOJI stays the single source), `config/tags.yaml`, day-page
  row markup, or search-result markup (see rejected findings).

## STOP conditions

- The drift check shows line 128 or the `.tag` rule changed since `cb9a4af`
  → STOP and report.
- `EMOJI` no longer covers all 11 Tags in `config/tags.yaml` → STOP and
  report (the colour block assumes the fixed Tag list).
- `pytest -q` fails for any reason not caused by this plan's changes → STOP.

## Done criteria

- Story-page chips show `<emoji> <tag>` with a per-Tag coloured border and
  text in both colour schemes; the emoji is hidden from assistive tech;
  unknown Tags render with base styling. Day-page rows and search results
  are unchanged. All tests green, lint clean, no files outside scope touched,
  status row updated.

## Findings considered and rejected

- **Adding chips to day-page rows and search results**: rejected for this
  plan — day-page rows already carry per-Tag `<h3>` headings with emoji
  (`group_heading`), and search results show Tags as text; adding chips
  everywhere in one step inflates the diff. Story pages are where chip colour
  pays off most; revisit day-page chips as a follow-up if desired.
- **Background fills instead of borders**: rejected — filled chips at 12px
  font size fight the existing grey-chip rhythm and need 11×2 background
  colours with contrast maths; borders tint the chip while keeping the
  palette calm.
- **Generating colours from the Tag name (hash → hue)**: rejected — unstable
  hues across deploys and no control over contrast; the fixed map matches
  the repo's fixed-vocabulary rule.
- **Emoji without `aria-hidden`**: rejected — screen readers announce emoji
  by name ("brain"), which is noise next to the spoken Tag; the emoji is
  decoration for sighted readers.