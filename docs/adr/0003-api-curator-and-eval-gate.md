---
status: accepted
---

# Curation can also run through the API, and an eval gates prompt changes

The routine agent still curates every Run (docs/adr/0001). `ainews/curate.py` runs the same instructions, the "Curate" part of `routine/PROMPT.md`, through the Anthropic Messages API with a structured output schema. It checks the reply with the same `render.validate`, and sends the problems back at most twice, as the routine does. Every call records its tokens, cost and latency.

We added it for two reasons. First, an eval needs to re-curate frozen Editions on demand, which a scheduled routine cannot do. Second, it answers the portability question: if the Pro plan or routines went away, `prepare`, then `python -m ainews.curate`, then `publish` would run the whole Digest on the API, at about $0.10–0.20 an Edition on Claude Opus 5.5.

`ainews/eval.py` scores curation against a hand-labelled gold set of whole Editions. It measures merge precision and recall, Tag precision and recall, primary Tag accuracy, and Summary faithfulness judged by a second model. `eval gate` fails when any of these falls below the committed baseline. A GitHub Actions workflow runs the gate on pull requests that change the prompt or the Tags.

## Considered Options

- **Move every Run to the API now.** Rejected: it costs money every day, and the routine has been reliable. The API path stays a tested drop-in.
- **Score against the Telegram reactions or page votes.** Rejected: 12 reactions in two weeks and 1 page vote in seven weeks are far too few, and they measure interest, not correctness.
- **Tool calling instead of structured outputs.** Rejected: curation is one input and one output with no actions to take. A schema-constrained reply is simpler and is validated by the SDK.

## Consequences

- The gold set must be labelled by hand before any score means anything. Until then `score` and `gate` refuse to run.
- The gate curates through the API, not the routine. Pass `--model claude-sonnet-5` to match the routine's model.
- The API path adds two optional dependencies, `anthropic` and `pydantic`, in `requirements-api.txt`. A Run never imports them.
