# AGENTS.md

Orientations for any AI agent working in this repo.

## What this is

ai-news is an AI news digest that runs itself: four times a day it collects new
Items from 20 Sources, merges overlapping coverage into Stories, tags and
summarises them with Claude, and publishes an Edition to a website and a
Telegram channel. It has run unattended since late September 2026.

## Vocabulary is fixed — read `CONTEXT.md` first

`CONTEXT.md` defines the words used in every module, comment and doc: Source,
Item, Story, Edition, Run, Digest, Tag, Summary, Feedback, Source health, Gold
set, Gate. Each term has an **Avoid** list of synonyms (e.g. never "article",
"post", "newsletter"). Use the fixed word in names, comments and docs; never
the synonym.

## Architecture

- `ainews/config.py` — loads `config/` and holds the paths shared by fetch, curate, render and publish.
- `ainews/fetch.py` — collect new Items from every Source into `build/items.json`; a failing Source is recorded and the Run carries on.
- `ainews/curate.py` — turn Items into Stories with the Anthropic API, as an alternative to the routine; the eval uses it to re-curate frozen Editions.
- `ainews/render.py` — validate curated Stories, order them, and write the Markdown Digest.
- `ainews/pages.py` — the GitHub Pages site: index of days, day pages, one page per Story, `/health/`.
- `ainews/telegram.py` — one message per Edition, one line per Story, grouped by primary Tag.
- `ainews/health.py` — Source health over the last 7 and 30 days; a Source is flagged, never dropped.
- `ainews/votes.py` — read 👍/👎 vote totals from the Cloudflare Worker.
- `ainews/site.py` — the `digests` branch as a git worktree; Runs read state from it and publish to it.
- `ainews/run.py` — one Run publishes one Edition: `prepare`, `publish`, `fail`, `rebuild`, `hosts`.
- `ainews/stats.py` — headline numbers from the `digests` branch (reliability, volume, compression, uptime, Feedback).
- `ainews/eval.py` — measure whether curation is right (merge F1, tag F1, primary-tag accuracy, faithfulness) and gate prompt changes against `eval/baseline.json`.
- `routine/PROMPT.md` — the prompt the cloud routine follows when curating.
- `worker/` — the votes Cloudflare Worker (D1-backed; docs/adr/0002).
- `eval/` — the Gold set (`gold.json`), the baseline, labelling runbook and README.

## Commands

```
pip install -r requirements-dev.txt
pytest -q                    # full suite
ruff check .                 # lint gate, same rules CI runs
python -m ainews.run prepare   # fetch into build/items.json
python -m ainews.curate        # curate via the API (needs ANTHROPIC_API_KEY)
python -m ainews.run publish --local
python -m ainews.stats         # the headline numbers
python -m ainews.run hosts     # hosts for the routine's network allowlist
```

On this machine the project environment is the conda env `ai-news`
(`C:\Users\User\miniconda3\envs\ai-news\python.exe`); `conda` is not on PATH.

Dependencies are pinned to exact versions in `requirements*.txt`. Bump a
version only in its own commit, with `pytest -q` green before and after;
never let CI float to newest.

## Hard rules

1. **Never write to `main`.** Runs push only the `digests` branch (docs/adr/0001). An autonomous agent must not be able to change code, Sources or the prompt.
2. **Never print `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID`** (routine/PROMPT.md). They live in `.env` or the environment; redact them in any log, error or report.
3. **Prompt or Tag changes must pass the eval gate**: `python -m ainews.eval gate --model claude-sonnet-5` (docs/adr/0003). The baseline in `eval/baseline.json` is the reference; the gate fails if any metric drops more than the tolerance.
4. **Plans for future work live in `plans/`** — each is self-contained with its own drift check, verification commands, scope limits and STOP conditions. Follow a plan exactly; do not improvise past a STOP condition.