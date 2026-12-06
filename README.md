# ai-news

An AI news digest that runs itself. Four times a day it collects new Items from 20 Sources, merges overlapping coverage into Stories, tags and summarises them with Claude, and publishes an Edition to a website and a Telegram channel. It has run unattended since late September 2026.

**Live site:** https://cfungwei.github.io/ai-news/ · **Source health:** https://cfungwei.github.io/ai-news/health/

`CONTEXT.md` defines the vocabulary (Source, Item, Story, Edition, Run) used everywhere in the code and in this file.

## How it works

```mermaid
flowchart LR
    subgraph Run["One Run (Claude Code cloud routine, 4x a day)"]
        P["prepare<br/>fetch 20 Sources<br/>with retries"] --> C["curate<br/>merge, tag, summarise<br/>(routine/PROMPT.md)"]
        C --> V{"validate<br/>render.validate"}
        V -- "problems listed,<br/>at most 2 fixes" --> C
        V -- ok --> Pub["publish<br/>Markdown, pages,<br/>Source health"]
    end
    S[("RSS, APIs,<br/>HTML pages")] --> P
    D[("digests branch<br/>state + seen Items")] <--> P
    Pub --> D
    D --> GH["GitHub Pages<br/>day + Story pages"]
    Pub --> TG["Telegram<br/>one message per Edition"]
    GH -- "👍 / 👎" --> W["Cloudflare Worker + D1<br/>votes"]
    W -- "/export each Run" --> P
```

- **prepare** works out which Edition is due, fetches every Source with retries, and drops Items already seen. A failing Source is recorded and the Run carries on. A Run fails only if every Source fails.
- **curate** groups Items into Stories, assigns 1–3 Tags from a fixed list and writes the text. The routine agent does this by following `routine/PROMPT.md`. `ainews/curate.py` does the same through the Anthropic API.
- **validate** rejects output where an Item is missing or duplicated, a Tag is unknown, or a title or Summary is too long. The model gets the list of problems and fixes them, at most twice.
- **publish** renders the Digest, commits to the `digests` branch, which GitHub Pages serves, and posts one Telegram message.

A failed Run sends a Telegram alert. Its Items stay unseen, so the next Edition picks them up. Runs never write to `main`. They push only to `digests`, which contains the blast radius of an autonomous agent.

## Numbers

From the four-Edition schedule's start on 11 October to 29 November 2026. Reproduce them with `python -m ainews.stats`.

| Measure | Value |
|---|---|
| Items collected | 2,461, about 49 a day |
| Stories published | 2,151, about 43 a day |
| Items per Story | 1.14 |
| Stories that merged 2 or more Items | 8.4%, the largest with 11 Items |
| Editions published at 11:30, 16:30 and 21:30 | 147 of 149 |
| Editions published at 06:30 | 1 of 50, because of a time-zone bug in the schedule, see below |
| Editions with every Source fetched | 56.8%. Every failure is Reddit rate-limiting r/LocalLLaMA |
| Sources other than Reddit | 99.3% to 100% uptime |

The stats report caught this. The routine's cron runs in UTC, but the Edition times are GMT+8. Each Run therefore lands three hours after its slot and publishes the previous Edition, so the 06:30 slot never runs. The fix is to set the routine's cron to the UTC times noted in `config/settings.yaml`.

## The redesign

The first version sent one Telegram message per Story, with 👍/👎 reactions as feedback. Over two weeks it sent 517 messages and drew 12 reactions, and the volume made the channel unpleasant to read.

The redesign changed three things:

- **Four Editions a day instead of one Digest.** Each Edition is one Telegram message, grouped by primary Tag.
- **Votes moved to a page per Story**, on a Cloudflare Worker, so voting is one tap where the reader already is.
- **Source health** counts Items, failed fetches and votes per Source over 7 and 30 days, and flags Sources that go quiet or fail.

Votes are still rare: one in seven weeks with one reader. Votes can't measure whether curation is correct, which is why the eval below exists.

## Measuring curation quality

Product numbers can't show whether a merge, a Tag or a Summary is right. `ainews/eval.py` scores curation against a hand-labelled gold set of 7 whole Editions: 100 Stories made of 123 Items.

- **Merging:** pairwise precision and recall over Items that share a Story.
- **Tagging:** precision and recall over (Item, Tag) pairs, plus primary Tag accuracy.
- **Faithfulness:** an LLM judge, Claude Sonnet 5.5, lists any claim the Sources don't support. The judge is checked against hand spot-checks.
- **Gate:** before a prompt change ships, `python -m ainews.eval gate` re-curates the gold Editions with the new prompt. It fails if any score drops below the committed baseline. GitHub Actions runs the gate on every pull request that touches the prompt or the Tags.

Details and labelling instructions are in `eval/README.md`.

## Decisions and trade-offs

| Decision | Why | Cost of the choice | ADR |
|---|---|---|---|
| Curate in a Claude Code cloud routine, not an API call in CI | $0 running cost on a Pro plan. A prompt change needs no code change | Output is not deterministic. Routines are a research preview | [0001](docs/adr/0001-routine-agent-curates.md) |
| Runs write only to a `digests` branch | An autonomous agent can't change code, Sources or the prompt | Two branches to reason about | [0001](docs/adr/0001-routine-agent-curates.md) |
| Votes on a Cloudflare Worker + D1 | The only free way to vote in one tap on a static site | A second platform. Mitigated by hiding the buttons when it is down | [0002](docs/adr/0002-votes-on-a-cloudflare-worker.md) |
| A tested API curator next to the routine, plus an eval gate | The eval can re-curate on demand. The Digest is not tied to one runner | API credit for each eval run | [0003](docs/adr/0003-api-curator-and-eval-gate.md) |
| Code validates model output and the model fixes it | Invalid Stories never publish, and the Run doesn't fail over a fixable mistake | Up to two extra model turns | |

## Running it locally

```
pip install -r requirements-dev.txt
pytest
python -m ainews.run prepare        # fetch into build/items.json
python -m ainews.curate             # curate via the API (needs ANTHROPIC_API_KEY)
python -m ainews.run publish --local
python -m ainews.stats              # the numbers above
python -m ainews.run hosts          # hosts for the routine's network allowlist
```

`prepare` and `publish` need `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, in `.env` or the environment.

## Stack

Python (httpx, feedparser), Claude Code cloud routines running Claude Sonnet 5, the Anthropic Python SDK with structured outputs for the API curator and the eval judge, GitHub Pages, GitHub Actions for tests and the eval gate, Cloudflare Workers + D1, and the Telegram Bot API.
