# Plan 006: Stories no longer display "(tagged by fallback)" while the routine agent is the tagger

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/render.py ainews/pages.py routine/PROMPT.md tests/test_digest.py`
> If any changed, compare excerpts against live code; on mismatch, STOP.

## Status

- **Priority**: P2
- **Effort**: S
- **Risk**: LOW
- **Depends on**: none
- **Category**: bug (reader-visible polish)
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

`render.tag_list` and `pages.story_page` show " (tagged by fallback)" for
any Story whose `tagged_by` is not `"jev"`. The routine's prompt
(`routine/PROMPT.md:41`) tells the agent to set `"tagged_by": "agent"`, and
`ainews/curate.py:143` sets the same — so **every published Story** (all
2,151 so far) carries a fallback marker readers never asked for, implying
the tagging is degraded when it is the normal path. The marker exists for
the future "Jev" tagger (`docs/adr/0001`: "assigns Tags (until Jev replaces
it)"); until then it should stay silent for `"agent"`.

## Current state

- `ainews/render.py:74-76`:
  ```python
  def tag_list(story):
      marker = "" if story["tagged_by"] == "jev" else " (tagged by fallback)"
      return " ".join(f"`{t}`" for t in story["tags"]) + marker
  ```
- `ainews/pages.py:129` has the same logic inline:
  ```python
  tags_html = "".join(f'<span class="tag">{escape(t)}</span>' for t in story["tags"])
  + ("" if story["tagged_by"] == "jev" else ' <span class="meta">(tagged by fallback)</span>')
  ```
- `routine/PROMPT.md:41`: `Set `"tagged_by": "agent"`. (Jev will later tag
  Stories instead, and the Digest marks which tagger was used.)`
- `ainews/curate.py:143`: `s.model_dump() | {"tagged_by": "agent"}`
- Tests: `tests/test_digest.py` imports `render` and `pages`; no test
  currently asserts on the marker text.
- Vocabulary: `CONTEXT.md` — "Tag" is one of the fixed labels; the marker
  wording is reader-facing copy.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/render.py ainews/pages.py` | exit 0 |

## Scope

**In scope**:
- `ainews/render.py` (`tag_list` only)
- `ainews/pages.py` (the `tags_html` line in `story_page` only)
- `tests/test_digest.py` (new tests)

**Out of scope**:
- `routine/PROMPT.md`, `ainews/curate.py` (the `"agent"` value stays),
  anything about actually building the Jev tagger, the Tag list itself.

## Git workflow

- Branch: `advisor/006-tagged-by-marker`
- Commit style: imperative, e.g. "Show the tagger marker only for real
  fallbacks, not for the routine agent".
- Do NOT push or open a PR.

## Steps

### Step 1: Failing tests

Add to `tests/test_digest.py` (new class `TestTagMarker` or extend an
existing class — match the file's style):

```python
def test_agent_tagged_stories_carry_no_fallback_marker(self):
    s = story("A", ["models"], ["a1"])  # tagged_by == "agent" via the helper
    assert render.tag_list(s) == "`models`"

def test_jev_tagged_stories_carry_no_marker(self):
    s = story("A", ["models"], ["a1"]) | {"tagged_by": "jev"}
    assert render.tag_list(s) == "`models`"

def test_unknown_tagger_still_marks_fallback(self):
    s = story("A", ["models"], ["a1"]) | {"tagged_by": "something-else"}
    assert "tagged by fallback" in render.tag_list(s)
```

Plus one page-level assertion: render a Story with `tagged_by: "agent"`
through `pages.story_page` and assert "fallback" does not appear in the
HTML. (Model on `TestPages.test_story_page_has_summary_detail_and_sources`
if present, otherwise on the file's existing pages tests.)

**Verify**: `pytest tests/test_digest.py -q` → the agent/jev marker tests
FAIL (current code marks everything but `"jev"`).

### Step 2: Fix both render sites

In `ainews/render.py`:

```python
def tag_list(story):
    marker = "" if story["tagged_by"] in ("agent", "jev") else " (tagged by fallback)"
    return " ".join(f"`{t}`" for t in story["tags"]) + marker
```

In `ainews/pages.py`, factor the same rule into a tiny helper next to
`tag_list` usage — preferred: import and reuse `render.tag_list`'s rule by
adding to render.py:

```python
def tagger_marker(story):
    """"(tagged by fallback)" for taggers other than the routine agent and Jev."""
    return "" if story["tagged_by"] in ("agent", "jev") else " (tagged by fallback)"
```

then `tag_list` uses it, and `pages.py` replaces its inline conditional with
the HTML variant of the same rule (keep the `<span class="meta">` wrapper;
empty string when no marker). Do not duplicate the tuple in three places —
one source of truth in `render.py`.

**Verify**: `pytest tests/test_digest.py -q` → all pass.

### Step 3: Full check

**Verify**: `pytest -q` → exit 0. `ruff check ainews/render.py
ainews/pages.py tests/test_digest.py` → exit 0. `git diff --stat` shows
only the three in-scope files.

## Done criteria

- [ ] `tagged_by == "agent"` and `"jev"` render no marker; any other value
      still renders "(tagged by fallback)"
- [ ] Both the Markdown digest path (`render.tag_list`) and the page path
      (`pages.story_page`) use the same rule
- [ ] `pytest -q` exits 0
- [ ] Only the three in-scope files changed
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The marker strings or `tagged_by` values differ from the excerpts.
- Any published data under `build/site/` suggests the marker is meant to be
  visible to readers as a feature (e.g. a doc or ADR says so) — then this
  is a product decision for the owner, not a fix.
- `tag_list` has callers beyond `render.markdown` and `pages.py` that
  depend on the marker for `"agent"` (grep for `tag_list` first).

## Maintenance notes

- When Jev lands, the tuple becomes `("jev",)`-only-normal or gains a real
  fallback path; update `tagger_marker` and its tests together.
- Already-published Editions on the `digests` branch keep their old marker
  until re-rendered; `python -m ainews.run rebuild` refreshes them (not
  part of this plan — owner runs it if desired).