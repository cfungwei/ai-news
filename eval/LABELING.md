# Labelling the Gold set — runbook

The **Gold set** is whole Editions whose Stories and Tags the owner has corrected
by hand, in `eval/gold.json`. The **Gate** re-curates the Gold set with the
current prompt and fails if merging, tagging or faithfulness falls below the
committed baseline (`eval/baseline.json`). Only Editions marked
`"reviewed": true` count; `sample`, `label`, `score` and `agreement` cost
nothing — only `curate`, `judge` and `gate` call the API.

**Current state (2027-01-02):** all 7 sampled Editions are labelled and the
baseline exists (`eval/baseline.json`, curator `claude-sonnet-5`, judge
`claude-sonnet-5-5`, about $1.10). This runbook is for the next labelling
session — monthly `sample` adds fresh Editions to label.

## 1. Sample fresh Editions

```
python -m ainews.eval sample
```

Adds new unreviewed Editions to `eval/gold.json` (costs nothing). `--force`
re-samples even when the Gold set already has unreviewed Editions.

## 2. Label them

```
python -m ainews.eval label
```

Budget about 10 minutes per Edition. The loop is **per Edition, not per
Story** — one Edition's Stories are printed as `[1]..[N]` (Tags + source
Items + excerpts), then a single `>` prompt covers the whole Edition:

- **Enter (empty line)** = "this Edition is fine as published" → marks that
  Edition `reviewed: true` and advances to the next Edition. It does not
  approve the whole Gold set at once.
- Per-Story fixes, typed consecutively at that one prompt:
  - `t N tags` — re-tag Story N with 1-3 Tags from `config/tags.yaml`
  - `m N M` — merge Story M into Story N
  - `s N K` — split Item K out of Story N as a new Story
- `skip` leaves the Edition unreviewed; `q` saves and quits (re-running
  `label` resumes; reviewed Editions are skipped). `label --all` revisits
  reviewed Editions too.

Watch the numbering: `m` renumbers later Stories (the merge removes one)
while `s` appends at the end — and the list only reprints after Enter, so
read it afresh after each fix.

Judge each Story on its own: would you merge or tag it this way? The shown
output is the published result, not the answer. Accepting every Edition
unexamined makes the baseline measure nothing.

## 3. Establish or refresh the baseline

The only credential path is the `ANTHROPIC_API_KEY` environment variable,
which the SDK reads automatically (set it with `setx` or `$env:` on Windows;
`pip install -r requirements-api.txt` first). There is no other auth method —
do not go looking for a CLI profile. A missing key fails fast with an auth
error and costs nothing.

```
python -m ainews.eval gate --update-baseline --model claude-sonnet-5
```

Costs about $1.10 per run. Always pass `--model claude-sonnet-5`: that is
the curator production runs with, and the committed baseline was measured
with it; the `config/settings.yaml` default (Opus 5.5) would compare against
the wrong run. Commit `eval/baseline.json` with the prompt change it
reflects.

## 4. Calibrate TOLERANCE

Model output varies between runs. Per `docs/adr/0003`: run `gate` twice on
an unchanged prompt, compare the two runs' scores, and set `TOLERANCE` in
`ainews/eval.py` just above the observed noise (it starts at 0.03).

## 5. Keep it healthy

- `python -m ainews.eval sample` monthly; label; re-baseline only when
  curation genuinely improves.
- `python -m ainews.eval agreement` checks judge verdicts against the
  owner's spot-checks in `gold.json` notes.
- CI runs the same gate on PRs touching `routine/PROMPT.md`,
  `config/tags.yaml`, `ainews/curate.py` or `eval/gold.json`.

## Commands at a glance

| Command | API cost | What it does |
|---------|----------|--------------|
| `sample` | none | Adds fresh Editions to the Gold set |
| `label` | none | Interactive labelling session |
| `score` | none | Scores a saved run against the Gold set |
| `curate` | ~$0.70 | Re-curates the Gold set with today's prompt |
| `judge` | ~$0.40 | Faithfulness judge over a saved run |
| `agreement` | none | Judge vs owner spot-checks |
| `gate` | ~$1.10 | `curate` + `judge` + compare with the baseline |