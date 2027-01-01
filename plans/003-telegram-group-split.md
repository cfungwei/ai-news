# Plan 003: A Tag group too long for one Telegram message is split at line boundaries instead of sent oversized

> **Executor instructions**: Follow this plan step by step. Run every
> verification command and confirm the expected result before moving to the
> next step. If anything in the "STOP conditions" section occurs, stop and
> report — do not improvise. When done, update the status row for this plan
> in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat 7a11cd8..HEAD -- ainews/telegram.py tests/test_digest.py`
> If either file changed since this plan was written, compare the
> "Current state" excerpts against the live code before proceeding; on a
> mismatch, treat it as a STOP condition.

## Status

- **Priority**: P1
- **Effort**: S
- **Risk**: LOW
- **Depends on**: plans/002-characterization-tests.md
- **Category**: bug
- **Planned at**: commit `7a11cd8`, 2027-01-01

## Why this matters

`telegram.edition_messages` splits a long Edition between Tag groups but
never inside one. On a busy day a single Tag group (typically `models`) can
exceed Telegram's 4,096-character limit; the oversized message is rejected
by the Bot API, the whole `send_all` raises, the Edition is marked failed,
and readers get nothing until the next Run — while the news itself was
published to the site. The fix keeps the existing promise ("an Edition too
long for one message is split between Tag groups, never inside one" — that
promise is about not splitting a *Story's line*, which the fix preserves)
by splitting *between lines inside* an oversized group.

## Current state

- `ainews/telegram.py` — `edition_messages` (lines 33-55). The packing loop:
  ```python
  messages, current = [], "\n".join(head)
  for block in blocks + [footer]:
      candidate = f"{current}\n\n{block}"
      if len(candidate) > LIMIT and current:
          messages.append(current)
          candidate = block
      current = candidate
  messages.append(current)
  ```
  `LIMIT = 4096` (line 16). If one `block` alone is over `LIMIT`, it is
  appended as a single oversized message. `head`/`footer` are short and
  cannot exceed the limit realistically, but the loop must still handle a
  `current` that is empty.
- `render.groups(stories, tag_order)` returns `(tag, group)` pairs; blocks
  are `"<b>{heading}</b>"` followed by one `• <a ...>title</a>` line per
  Story (telegram.py:43-44).
- `send_all` (112-117) sends messages in order, first one notifying, rest
  silent, 1s apart.
- Tests: `tests/test_digest.py` has `class TestTelegram` with
  `test_long_editions_split_between_groups` (line ~196) using 12 Stories —
  too few to trigger the bug. Model new tests on that class.
- Vocabulary: `CONTEXT.md` — an "Edition" is one publication; messages must
  never split inside a Story's line.

## Commands you will need

| Purpose | Command | Expected on success |
|---------|---------|---------------------|
| Tests | `pytest -q` (this machine: `C:\Users\User\miniconda3\envs\ai-news\python.exe -m pytest -q`) | all pass |
| Lint | `ruff check ainews/telegram.py tests/test_digest.py` | exit 0 |

## Scope

**In scope**:
- `ainews/telegram.py`
- `tests/test_digest.py` (add tests to `TestTelegram` only)

**Out of scope**:
- `ainews/render.py`, `ainews/pages.py`, message wording, the footer/head
  format, `send`/`api` retry logic.

## Git workflow

- Branch: `advisor/003-telegram-group-split`
- Commit style: imperative, no prefix, e.g. "Split an oversized Tag group
  across Telegram messages at line boundaries".
- Do NOT push or open a PR.

## Steps

### Step 1: Reproduce the bug as a failing test

In `tests/test_digest.py`, inside `class TestTelegram`, add:

```python
def test_one_huge_tag_group_is_split_at_line_boundaries(self):
    stories = [story(f"Story number {n} with a rather long title to pad it out {n}",
                     ["models"], [f"m{n}"]) for n in range(60)]
    ITEMS.update({i["id"] for ...})  # build items for each id via the item() helper
    messages = telegram.edition_messages("AI Digest · test · 11:30",
                                         ordered(stories), [], "https://example.invalid/day/",
                                         lambda s: f"https://example.invalid/story/{n}", TAG_ORDER)
    assert all(len(m) <= telegram.LIMIT for m in messages)
    assert len(messages) > 1
```

(Adapt to the file's actual helpers: `item()`/`story()`/`ordered()` at the
top of `tests/test_digest.py`; the story URLs can be a simple counter. Each
line is roughly 90-120 chars, so 60 Stories ≈ 6,000+ chars — comfortably
over one message.)

**Verify**: `pytest tests/test_digest.py -q -k huge` → the new test FAILS
with an assertion about message length (this proves the bug). If it passes,
STOP — the code differs from the excerpt.

### Step 2: Fix the packing loop

In `ainews/telegram.py`, replace the packing loop (lines 47-54) so that a
block which alone exceeds `LIMIT` is emitted as multiple messages, split at
its internal line boundaries (the heading line stays with the first
fragment; later fragments repeat the group heading so the reader can tell
which group they are in):

```python
messages, current = [], "\n".join(head)
for block in blocks + [footer]:
    # A block larger than one message is split between its lines, never
    # inside a line; each continuation repeats the group heading.
    for piece in split_block(block, LIMIT):
        candidate = f"{current}\n\n{piece}" if current else piece
        if len(candidate) > LIMIT and current:
            messages.append(current)
            candidate = piece
        current = candidate
messages.append(current)
```

and add a module-level helper:

```python
def split_block(block, limit):
    """Split one block into pieces of at most `limit` chars, on line
    boundaries. A group heading that is repeated is marked "(continued)"
    so fragments of the same Tag group are recognisable."""
    lines = block.split("\n")
    heading, body = lines[0], lines[1:]
    pieces, current = [], []
    for line in body:
        candidate = current + [line]
        if len("\n".join([heading] + candidate)) > limit and current:
            pieces.append("\n".join([heading] + current))
            current = [line]
        else:
            current = candidate
    if current:
        pieces.append("\n".join([heading] + current))
    if len(pieces) > 1:
        pieces = [pieces[0]] + [f"{heading[:-4]} (continued)</b>" if heading.endswith("</b>")
                                else heading] + p for p in pieces[1:]]
    return pieces
```

(Refine the "(continued)" marker construction as needed so the HTML stays
valid — the heading is `<b>Heading</b>`; the marker should produce
`<b>Heading (continued)</b>`. Keep it simple and correct rather than
clever.)

Also guard the head itself: if `"\n".join(head)` alone exceeds `LIMIT`
(only possible with an extreme failure note), truncate the failure note —
`unavailable_note` is already used with `failed` sources; cap the head's
warning line the same way `failure_message` caps its reason
(`telegram.py:61`, `reason[:1500]`). Do not over-engineer; a one-line
`head` truncation suffices.

**Verify**: `pytest tests/test_digest.py -q` → all pass, including the new
test and the existing `test_long_editions_split_between_groups`.

### Step 3: Add the guard tests

Add two small tests to `TestTelegram`:

1. A single Story whose title is near the limit still produces exactly one
   message (no regression on the normal path).
2. `split_block` unit test: a block of 5 lines each 1,000 chars with a
   20-char heading splits into pieces each ≤ 4096, every piece starts with
   the heading (first or "(continued)" variant), and no line is cut.

**Verify**: `pytest -q` → all pass. `ruff check ainews/telegram.py
tests/test_digest.py` → exit 0.

### Step 4: Full check

**Verify**: `pytest -q` → exit 0. `git diff --stat` shows only the two
in-scope files.

## Done criteria

- [ ] The new failing test now passes; `pytest -q` exits 0
- [ ] Every message produced for a 60-Story single-Tag Edition is ≤ 4096
      chars, and no Story's line appears split across messages
- [ ] Continuation fragments carry a recognizable heading marker
- [ ] Only `ainews/telegram.py` and `tests/test_digest.py` changed
- [ ] `plans/README.md` status row updated

## STOP conditions

Stop and report back if:

- The step-1 test passes before the fix (bug not reproduced — the excerpt
  in "Current state" does not match the code).
- `LIMIT` or the message format differs from the excerpt.
- You find the routine or `run.py` already truncates or retries oversized
  messages in a way that changes the failure mode.

## Maintenance notes

- If Telegram raises its limit or the message format changes, only
  `LIMIT` and `split_block` need review.
- The existing comment at `telegram.py:1-4` ("split between Tag groups,
  never inside one") should be updated to mention line-boundary splits
  inside oversized groups.