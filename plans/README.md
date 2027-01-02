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
| 001 | [Lint gate in CI + AGENTS.md](001-lint-and-agent-doc.md) | P1 | S | LOW | — | dx | done |
| 002 | [Characterization tests (fetch window, Run, stats)](002-characterization-tests.md) | P1 | M | LOW | — | tests | done |
| 003 | [Telegram oversized Tag-group split](003-telegram-group-split.md) | P1 | S | LOW | 002 | bug | done |
| 004 | [Day-page Story links for identical Stories](004-story-link-position.md) | P2 | S | LOW | 002 | bug | done |
| 005 | [Eval gate runnable + labelling runbook](005-eval-gate-runnable.md) | P1 | M | LOW | — | direction (verification baseline) | done |
| 006 | ["(tagged by fallback)" marker only for real fallbacks](006-tagged-by-marker.md) | P2 | S | LOW | — | bug (polish) | done |
| 007 | [Pin dependencies to tested versions](007-pin-dependencies.md) | P2 | S | LOW | 001 | dx | done |
| 008 | [Concurrent Source fetching](008-parallel-fetch.md) | P2 | M | MED | 001, 002 | performance | done |
| 009 | [r/LocalLLaMA: probe, then switch to JSON or disable](009-reddit-source.md) | P2 | M | MED | 002, 008 | reliability | done (branch B: disabled) |
| 010 | [One RSS feed per Tag](010-tag-feeds.md) | P3 | M | LOW | 004 | direction (D1) | done |
| 011 | [Static site search](011-site-search.md) | P3 | M | LOW | 004 | direction (D3) | done |
| 012 | [Weekly stats digest in the health message](012-weekly-stats.md) | P3 | S | LOW | — | direction (D2, scheduled half) | done |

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

## Second audit: user experience (2027-01-02)

Five more self-contained plans from an advisor audit that used the live site
(`https://cfungwei.github.io/ai-news/`) as a reader would — desktop and
mobile, every page type — plus the generated-page code. Written at commit
`cb9a4af` (the tip of PR #3); they assume PR #3 is merged before execution
(the feeds and search code they touch ships with it). Base branch:
`advisor/user-ux-plans`; each implementation branches from the previous
plan's tip.

| # | Plan | Priority | Effort | Risk | Depends on | Category | Status |
|---|------|----------|--------|------|------------|----------|--------|
| 013 | [Homepage shows latest Stories, then a month-grouped archive](013-homepage-latest-stories.md) | P1 | M | LOW | — | direction (UX) | not started |
| 014 | [Site identity: favicon, meta description, social card](014-site-identity.md) | P2 | S | LOW | 013 | direction (UX) | not started |
| 015 | [Make the RSS feeds discoverable](015-feed-discovery.md) | P2 | S | LOW | 013, 014 | direction (UX) | not started |
| 016 | [Tag chips get a colour and emoji per Tag](016-tag-chips.md) | P2 | S | LOW | 015 | direction (UX) | not started |
| 017 | [Story prev/next, one day-level warning, labelled search box](017-story-nav-and-polish.md) | P3 | S | LOW | 016 | direction (UX) + accessibility | not started |

Notes on ordering:

- **Strict stack 013 → 017**: every plan edits `ainews/pages.py` (and 015
  also `feeds.py`, 017 also `search.py`); running them out of order creates
  conflicts none of them are written to resolve.
- **013 first** because the homepage is the highest-leverage fix: it is the
  first page every visitor sees and today shows no news at all.
- Accessibility check results folded in, no separate plans: WCAG contrast
  passes in both colour schemes (no finding); small tap targets (19–21 px
  text links) are fixed inside 013's CSS step; the unlabelled search input
  is fixed inside 017.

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

From the UX audit (2027-01-02), in addition to the per-plan rejections:

- Vote buttons above the Story title — documented as intentional
  (`pages.py:5` docstring) and pinned by `TestPages`; a design tweak, not a
  bug. Left to the owner (see plan 017's rejected findings).
- Colour contrast — automated WCAG check passes in light and dark; no
  finding.
- Archive pagination — rejected in favour of month grouping (plan 013);
  revisit past ~2 years of days.
- `og:image` and canonical URLs — rejected in plan 014 (SVG not supported by
  social platforms; `page()` lacks path awareness).

From the first audit:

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