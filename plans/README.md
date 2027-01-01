# Plans

Twelve self-contained implementation plans produced by an advisor audit at
commit `7a11cd8` (2027-01-01). Each plan is written for a zero-context
executor: it carries its own drift check, verification commands with
expected results, scope limits, STOP conditions, and done criteria. The
executor of a plan must never edit source outside that plan's scope, and
must stop — not improvise — when a STOP condition fires.

## Execution order

Run in this order; the dependency column is the rule.

| # | Plan | Priority | Effort | Risk | Depends on | Category | Status |
|---|------|----------|--------|------|------------|----------|--------|
| 001 | [Lint gate in CI + AGENTS.md](001-lint-and-agent-doc.md) | P1 | S | LOW | — | dx | not started |
| 002 | [Characterization tests (fetch window, Run, stats)](002-characterization-tests.md) | P1 | M | LOW | — | tests | not started |
| 003 | [Telegram oversized Tag-group split](003-telegram-group-split.md) | P1 | S | LOW | 002 | bug | not started |
| 004 | [Day-page Story links for identical Stories](004-story-link-position.md) | P2 | S | LOW | 002 | bug | not started |
| 005 | [Eval gate runnable + labelling runbook](005-eval-gate-runnable.md) | P1 | M | LOW | — | direction (verification baseline) | not started |
| 006 | ["(tagged by fallback)" marker only for real fallbacks](006-tagged-by-marker.md) | P2 | S | LOW | — | bug (polish) | not started |
| 007 | [Pin dependencies to tested versions](007-pin-dependencies.md) | P2 | S | LOW | 001 | dx | not started |
| 008 | [Concurrent Source fetching](008-parallel-fetch.md) | P2 | M | MED | 001, 002 | performance | not started |
| 009 | [r/LocalLLaMA: probe, then switch to JSON or disable](009-reddit-source.md) | P2 | M | MED | 002, 008 | reliability | not started |
| 010 | [One RSS feed per Tag](010-tag-feeds.md) | P3 | M | LOW | 004 | direction (D1) | not started |
| 011 | [Static site search](011-site-search.md) | P3 | M | LOW | 004 | direction (D3) | not started |
| 012 | [Weekly stats digest in the health message](012-weekly-stats.md) | P3 | S | LOW | — | direction (D2, scheduled half) | not started |

Notes on ordering:

- **001 and 002 first**: 001 gives every later diff a lint gate; 002 pins
  down the behaviour that 003, 004, 008 and 009 change.
- **005 is the verification baseline** for all curation-prompt work
  (ADR-0003): until its runbook is executed by the owner (labelling the
  Gold set, ~1 h, then one gated run), no prompt/Tag change can be
  validated. Its executor part (warn-instead-of-fail + runbook) is small
  and unblocked.
- **009 after 008**: concurrency alone stops one rate-limited Source from
  stalling the Run; the Reddit fix builds on that.
- **010/011 after 004**: feeds and search advertise Story links; the
  identical-Stories id bug must be fixed before anything links to Stories.
- 003, 006, 012 are independent and can run any time after their (few)
  prerequisites.

## What the audit found (summary)

1. **Eval gate non-functional** — `eval/gold.json` has 7 Editions, none
   reviewed; `eval/baseline.json` absent; the CI gate hard-fails every
   prompt PR until a baseline exists. → plans 005 (and 012 completes D2).
2. **Telegram delivery failure on long groups** — `edition_messages`
   splits between Tag groups but never inside one; a single group over
   4,096 chars is sent oversized and rejected. → plan 003.
3. **Wrong Story ids for identical Stories** — `pages.py` resolves Story
   positions with `stories.index(story)` (first-equal-match, O(n²)). →
   plan 004.
4. **"(tagged by fallback)" on every Story** — the marker fires for the
   routine agent's `"agent"` tagger, implying degradation on all 2,151
   published Stories. → plan 006.
5. **No lint/typecheck beyond pytest, no AGENTS.md**. → plan 001.
6. **Unpinned dependencies** (`>=` only) — CI and the routine float to
   newest. → plan 007.
7. **Sequential fetching; Reddit rate-limiting** — 56.8% of Editions fully
   fetched; every failure is r/LocalLLaMA. → plans 008 + 009.
8. **Test gaps** — fetch window logic, Run orchestration, stats untested;
   of the fetchers, only `fetch_page` parsing is tested. → plan 002.

## Findings considered and rejected (do not re-flag)

- `run.py:64`'s `id()`-keyed dict for vote tracking — correct; objects
  outlive the dict within the call.
- `fetch.get` returning `None` — impossible; it raises or returns a
  Response.
- The double `site.publish` in `run.publish` — deliberate crash recovery
  (site pushed before Telegram so a Telegram failure still leaves the
  Edition published); plan 002's tests pin it.
- `USER_AGENT` malformed URL — cosmetic; folded into plan 009's fetcher
  work only.
- `stats.py:72` dead `feedback` state key — trivial; noted in plan 012's
  maintenance notes, not worth its own plan.
- ADR-0001 "Preferences" doc drift — documentation nit; no plan.
- `ant auth login` credential path (`ainews/curate.py:11`,
  `eval/README.md:46`) — `ant` is an internal CLI: not published, not
  installable via `requirements-api.txt` (anthropic + pydantic only), and
  absent on this machine. Confirmed dead end for the owner on 2027-01-01.
  The only working credential path is `ANTHROPIC_API_KEY`. The two doc
  lines should drop the `ant` mention; folded into plan 005's runbook step
  (the runbook it writes must say `ANTHROPIC_API_KEY` only).

## Not audited (out of scope of this audit)

- Dependency CVE status (no audit tool installed; no installs performed).
- Cloud routine configuration (schedules, network allowlist, secrets) —
  lives outside the repo; only its prompt file was reviewed.
- Content quality of `eval/gold.json` beyond its reviewed/unreviewed
  state — labelling is the owner's judgement call (plan 005's runbook).

## Ground rules for executors (from the audit that produced these plans)

- Never edit source outside the plan's scope; never push or open PRs.
- Verification baseline at planning time: `pytest -q` → **51 passed**.
  Each plan states its own expected counts.
- Windows checkout: the project environment is the conda env `ai-news`
  (`C:\Users\User\miniconda3\envs\ai-news\python.exe`; `conda` itself is
  not on PATH — use the full path, or `conda activate ai-news` from a
  shell with Miniconda initialised). A leftover `.venv` from the venv era
  may still exist on disk; it is not the project environment.
- Commit style: imperative subject, no prefix, matching `git log`.
- Vocabulary is fixed by `CONTEXT.md` (Source, Item, Story, Edition, Run,
  Digest, Tag, Summary, Feedback, Source health, Gold set, Gate).