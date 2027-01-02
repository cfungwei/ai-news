# Plan 004: Day-page Story links point at the right Story even when two Stories are identical

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/pages.py tests/test_digest.py`
> If either file changed since this plan was written, compare the
> "Current state" excerpts against the live code before proceeding; on a
> mismatch, treat it as a STOP condition.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW
- **Depends on**: plans/002-characterization-tests.md
- **Category**: bug
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

`pages.edition_section` resolves each Story's id with
`stories.index(story)` — a dict/list equality search. If an Edition
contains two Stories with identical content (possible: the curator can emit
near-duplicate Stories, and `render.validate` only checks structure),
`index()` returns the *first* match, so both list entries link to the same
Story page and the second Story's votes land on the wrong page. It is also
O(n²) over the Edition's Stories. The fix is to carry the position through
instead of searching for it.

## Current state

- `ainews/pages.py` — `edition_section(saved, tag_order)` (lines 149-173).
  The bug, verbatim (line 160):
  ```python
  for tag, group in groups(stories, tag_order):
      heading = group_heading(tag)
      items_html = []
      for story in group:
          sid = story_id(saved, stories.index(story))
  ```
  `stories` is `saved["stories"]` — the Edition's Stories in Digest order;
  `story_id(saved, index)` builds `{key}-{index+1}` (lines 75-77).
- `story_id` and `story_path` are also used by `health.py:49`
  (`votes.get(story_id(data, index), {})` with a correct `enumerate` index)
  and `run.py:64` (uses object-identity `id()` keys — correct but fragile;
  see "Findings considered and rejected").
- Tests: `tests/test_digest.py` `class TestPages` has
  `test_day_page_lists_editions` (line ~216) — model new tests on it. The
  helpers `item()`/`story()`/`ordered()` at the top build fixtures.
- Vocabulary: `CONTEXT.md` — a Story's page path is
  `/YYYY/MM/DD/HHMM-N/` where N is the Story's position in the Edition.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/pages.py tests/test_digest.py` | exit 0 |

## Scope

**In scope**:
- `ainews/pages.py`
- `tests/test_digest.py` (add to `TestPages`)

**Out of scope**:
- `story_id`/`story_path` semantics (the id scheme stays identical),
  `health.py`, `run.py`, the vote widget.

## Git workflow

- Branch: `advisor/004-story-link-position`
- Commit style: imperative, e.g. "Resolve Story positions by index instead
  of equality search on the day page".
- Do NOT push or open a PR.

## Steps

### Step 1: Reproduce with a failing test

In `class TestPages`, add a test that builds an Edition whose `stories`
list contains two *equal* dicts at positions 0 and 1, writes it as a saved
Edition (model on `test_day_page_lists_editions`), calls
`pages.edition_section`, and asserts the two links differ — today both
point at `...-1/` (the first position), so the test fails.

Concretely: `story = story("Same title", ["models"], ["a1"])` used twice is
not enough — `stories.index` needs equal dicts, and `story()` returns equal
dicts for equal args, so `[story("Same", ["models"], ["a1"]), story("Same",
["models"], ["a1"])]` reproduces it. But `render.validate` would reject
duplicate item_ids — `edition_section` does not validate, so bypass
`ordered()` and construct the saved dict directly with
`"stories": [s1, s2]` where both reference distinct items but identical
text (e.g. item_ids `["a1"]` and `["a2"]` with identical titles/summaries —
`story()` builds summary from the title, so make the titles equal and item
ids differ; then `index()` still matches because the dicts differ only in
`item_ids`... ). If exact-dict equality is hard to arrange, the simpler
reproduction: two Stories that are byte-identical including `item_ids`
(`edition_section` doesn't care). Assert the rendered HTML contains both
`-1/` and `-2/` link hrefs; today it contains `-1/` twice.

**Verify**: `pytest tests/test_digest.py -q -k day_page_story` (name your
test) → FAILS before the fix. If it passes, STOP — the code differs.

### Step 2: Fix edition_section

Replace the equality search with positional tracking. `render.groups`
returns the same Story objects, so map object identity to position once:

```python
def edition_section(saved, tag_order):
    stories = saved["stories"]
    failed = saved.get("failed") or []
    position = {id(s): n for n, s in enumerate(stories)}  # Story object -> its place in the Edition
    ...
    for story in group:
        sid = story_id(saved, position[id(story)])
```

`id()` here is safe: `stories` keeps every object alive for the whole
function (unlike `run.py:64`, where the dict is also short-lived but the
objects come from a JSON load — same lifetime, still fine; see rejected
findings).

**Verify**: `pytest tests/test_digest.py -q` → all pass.

### Step 3: Add a normal-path regression test

Add a test that a normal Edition (3 distinct Stories across two Tags) still
renders the same links as before the fix — e.g. extend or mirror
`test_day_page_lists_editions` assertions for the `-1/ -2/ -3/` hrefs.

**Verify**: `pytest -q` → all pass; `ruff check ainews/pages.py
tests/test_digest.py` → exit 0.

## Done criteria

- [ ] New test passes; two identical Stories in one Edition produce two
      distinct Story links
- [ ] `pytest -q` exits 0
- [ ] Link hrefs for a normal Edition are unchanged (`-1/ -2/ -3/`)
- [ ] Only `ainews/pages.py` and `tests/test_digest.py` changed
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The step-1 test passes before the fix (the excerpt does not match the
  code — e.g. `stories.index` was already replaced).
- `render.groups` no longer returns the same Story objects from
  `saved["stories"]` (identity mapping would break).

## Maintenance notes

- If Story objects are ever rebuilt (deep-copied) between load and render,
  the identity map breaks; a positional field on the Story (set at load)
  would be the durable alternative — not worth it until that happens.