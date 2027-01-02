# The curate eval

Curation makes three judgements, and each can be wrong in a way that product numbers such as votes and Source health never show:

| Judgement | What can go wrong | Measured by |
|---|---|---|
| Merging Items into Stories | Two different events merged, hiding one. Or one event left as two Stories. | Pairwise precision and recall over Items that share a Story |
| Tagging | A wrong Tag, a missing Tag, or the wrong primary Tag | Precision and recall over (Item, Tag) pairs, plus primary Tag accuracy |
| Writing the Summary and "more" | A fact, number or cause that no Source gave | LLM-as-judge faithfulness, checked against your own spot-checks |

## The gold set

`eval/gold.json` holds 7 whole Editions: 100 Stories made of 123 Items. Whole Editions are used because merging is decided across an Edition. A missed merge can only be seen when both Items are in the set.

Only about 8% of published Stories merge Items. A purely random sample would hold three merges, which is too few to measure. `sample` therefore first takes Editions that contain several merged Stories, then fills the rest at random. The sample has 17 merged Stories and 31 gold merge pairs. Merge precision and recall are conditional rates, so this does not bias them. The share of Stories that merge is higher in the gold set than in production, so don't quote it from here.

Each Edition starts with `stories` copied from what was published and `"reviewed": false`. Only reviewed Editions count.

## Labelling (about an hour)

```
python -m ainews.eval label
```

The labeller shows one Edition at a time, with every Story's Items and excerpts. You can merge Stories, split an Item out, or set Tags, then press Enter to mark the Edition reviewed. It saves after every Edition, so you can stop and resume. Labelling is the owner's judgement call; the full runbook — including establishing the baseline — is `eval/LABELING.md`.

Judge each Story as if you were curating it yourself. The Stories shown start as the published output, so it is easy to accept them by default. That anchoring inflates every score. Two habits help:

- For each Edition, first scan all the Item titles for pairs about the same event, before you look at how they were grouped.
- Use the Tag descriptions in `config/tags.yaml` and the rules in `routine/PROMPT.md`, not your sense of what a Tag usually means.

Write anything ambiguous in the Edition's `notes` field in `gold.json`. Those cases are where the prompt needs clearer rules.

## Commands

| Command | Cost | What it does |
|---|---|---|
| `python -m ainews.eval score` | free | Scores what was actually published against gold |
| `python -m ainews.eval judge` | about $0.50 | Judges the published Summaries for faithfulness |
| `python -m ainews.eval agreement` | free | How often the judge agrees with your spot-checks |
| `python -m ainews.eval curate` | about $0.70 | Re-curates the gold Editions with today's `routine/PROMPT.md` and scores the result |
| `python -m ainews.eval gate` | about $1.20 | `curate`, then `judge`, then a comparison with `eval/baseline.json` |

Costs are rough estimates from token counts. A gate run costs about $1.10 in practice (first baseline: Claude Sonnet 5 as curator, Sonnet 5.5 as judge). Every command that calls the API prints what it actually spent. Runs are saved under `build/eval/`.

The API commands need Anthropic credentials: the `ANTHROPIC_API_KEY` environment variable, which the SDK reads automatically. Install the extra packages with `pip install -r requirements-api.txt`.

## Checking the judge

An LLM judge is only useful if it agrees with you. After `judge`, open `build/eval/production.json`. Set `"human"` to `"faithful"` or `"unfaithful"` on about 20 verdicts, including every one the judge called unfaithful. Then run `agreement`.

If the judge misses Stories you consider unfaithful, tighten `JUDGE_SYSTEM` in `ainews/eval.py`. Re-check before you trust its rate.

## The gate on prompt changes

Before you ship a change to `routine/PROMPT.md` or `config/tags.yaml`:

```
python -m ainews.eval gate
```

The gate fails if merge F1, Tag F1, primary Tag accuracy or the faithful rate drops more than 0.03 below `eval/baseline.json`. The first run writes the baseline, which you then commit. When a change is a real improvement, adopt its numbers with `--update-baseline`.

The same gate runs in GitHub Actions on any pull request that touches the prompt, the Tags, the curator or the gold set. It needs an `ANTHROPIC_API_KEY` repository secret. Without one, it skips with a warning.

The routine curates with Claude Sonnet 5, while the gate curates through the API. To make the gate measure the prompt as production runs it, run with `--model claude-sonnet-5` (the committed baseline and the CI workflow both pin this model, so keep it in sync if you change either).

The 0.03 tolerance is a starting guess. Model output varies between runs, so measure the real noise first. Run `curate` twice on an unchanged prompt and compare the two runs, then set `TOLERANCE` in `ainews/eval.py` just above that gap.
