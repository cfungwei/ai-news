"""eval: measure whether curation is right, and stop prompt changes that make it worse.

Curation makes three judgements: which Items are one Story (merging), which Tags a Story
gets (tagging), and what its text says (Summary faithfulness). The eval checks each against
a hand-labelled gold set of whole Editions, in eval/gold.json.

    python -m ainews.eval sample [--stories 100]   pick Editions into eval/gold.json to label
    python -m ainews.eval label                    correct merges and Tags, Edition by Edition
    python -m ainews.eval score                    score the deployed output against gold
    python -m ainews.eval judge [RUN]              LLM-as-judge on Summary faithfulness
    python -m ainews.eval curate                   re-curate gold Editions with today's prompt
    python -m ainews.eval gate                     curate + score + judge vs eval/baseline.json
    python -m ainews.eval agreement RUN            judge vs your spot-check verdicts

Only Editions with "reviewed": true count. `score` and `sample` cost nothing; `judge`,
`curate` and `gate` call the Anthropic API and print what they spent. See eval/README.md.
"""

import argparse
import json
import os
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import combinations
from typing import Literal

from pydantic import BaseModel

from ainews import config
from ainews import curate as curate_step

EVAL = config.ROOT / "eval"
GOLD_FILE = EVAL / "gold.json"
BASELINE_FILE = EVAL / "baseline.json"
RUNS = config.BUILD / "eval"
PRODUCTION = "production"

# The gate fails if any of these drops by more than TOLERANCE from the baseline.
GATED = ("merge_f1", "tag_f1", "primary_tag_accuracy", "faithful_rate")
TOLERANCE = 0.03

ITEM_FIELDS = ("id", "source", "source_name", "title", "url", "published", "excerpt")
TEXT_FIELDS = ("title", "tags", "summary", "more", "item_ids")


# --- Scoring (pure functions; tested in tests/test_eval.py) -------------------------------

def item_pairs(stories):
    """Every pair of Items that share a Story. Merging is right when these pairs are."""
    return {frozenset(p) for s in stories for p in combinations(sorted(s["item_ids"]), 2)}


def item_tags(stories):
    """{(item id, tag)} for every Item: an Item carries its Story's Tags."""
    return {(i, t) for s in stories for i in s["item_ids"] for t in s["tags"]}


def primary_tags(stories):
    return {i: s["tags"][0] for s in stories for i in s["item_ids"]}


def prf(predicted, gold):
    """(precision, recall, f1, true positives) of two sets. None where undefined."""
    tp = len(predicted & gold)
    precision = tp / len(predicted) if predicted else None
    recall = tp / len(gold) if gold else None
    if precision is None and recall is None:
        f1 = None  # Nothing to find and nothing found.
    elif precision and recall:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = 0.0
    return precision, recall, f1, tp


def score(pairs_of_editions, tag_names):
    """Score predicted Stories against gold across Editions.

    `pairs_of_editions` is [(gold stories, predicted stories)] per Edition. Merging and Tags
    are pooled across Editions (micro-averaged), so big Editions weigh more.
    """
    gold_pairs, pred_pairs = set(), set()
    gold_tags, pred_tags = set(), set()
    primary_right = items = exact = gold_story_count = 0
    for n, (gold, pred) in enumerate(pairs_of_editions):
        # Prefix item ids with the Edition so pairs never cross Editions.
        tag = lambda x: (n, x)  # noqa: E731
        gold_pairs |= {frozenset(map(tag, p)) for p in item_pairs(gold)}
        pred_pairs |= {frozenset(map(tag, p)) for p in item_pairs(pred)}
        gold_tags |= {(n, *p) for p in item_tags(gold)}
        pred_tags |= {(n, *p) for p in item_tags(pred)}
        gold_primary, pred_primary = primary_tags(gold), primary_tags(pred)
        items += len(gold_primary)
        primary_right += sum(pred_primary.get(i) == t for i, t in gold_primary.items())
        pred_sets = {frozenset(s["item_ids"]) for s in pred}
        gold_story_count += len(gold)
        exact += sum(frozenset(s["item_ids"]) in pred_sets for s in gold)

    mp, mr, mf, _ = prf(pred_pairs, gold_pairs)
    tp, tr, tf, _ = prf(pred_tags, gold_tags)
    per_tag = {}
    for name in tag_names:
        pred = {x for x in pred_tags if x[2] == name}
        gold = {x for x in gold_tags if x[2] == name}
        p, r, f, _ = prf(pred, gold)
        support = sum(1 for x in gold_tags if x[2] == name)
        if support or p is not None:
            per_tag[name] = {"precision": p, "recall": r, "f1": f, "gold_items": support}
    return {
        "editions": len(pairs_of_editions), "gold_stories": gold_story_count, "items": items,
        "merge_precision": mp, "merge_recall": mr, "merge_f1": mf,
        "gold_merge_pairs": len(gold_pairs), "predicted_merge_pairs": len(pred_pairs),
        "story_exact_match": exact / gold_story_count if gold_story_count else None,
        "tag_precision": tp, "tag_recall": tr, "tag_f1": tf,
        "primary_tag_accuracy": primary_right / items if items else None,
        "per_tag": per_tag,
    }


def gate_failures(current, baseline, tolerance=TOLERANCE):
    """Metrics that fell more than `tolerance` below the baseline."""
    failures = []
    for name in GATED:
        was, now = baseline.get(name), current.get(name)
        if was is not None and (now is None or now < was - tolerance):
            failures.append(f"{name}: {was:.3f} -> {'n/a' if now is None else f'{now:.3f}'}")
    return failures


# --- Gold set -----------------------------------------------------------------------------

def load_gold(reviewed_only=True):
    gold = json.loads(GOLD_FILE.read_text(encoding="utf-8"))
    editions = gold["editions"]
    return [e for e in editions if e["reviewed"]] if reviewed_only else editions


def sample(args):
    """Pick whole Editions (merging is decided per Edition) until there are enough Stories."""
    from ainews import site, stats

    if GOLD_FILE.exists() and not args.force:
        sys.exit(f"{GOLD_FILE.relative_to(config.ROOT)} exists. Pass --force to replace it"
                 " (this discards your labels).")
    site.checkout()
    editions = [e for e in stats.load_editions(args.since) if e["stories"]]
    random.Random(args.seed).shuffle(editions)
    merges = lambda e: sum(len(s["item_ids"]) > 1 for s in e["stories"])  # noqa: E731
    picked, days, count, merged = [], set(), 0, 0

    def take(edition):
        nonlocal count, merged
        days.add(edition["date"])  # At most one Edition per day, for variety.
        picked.append(edition)
        count += len(edition["stories"])
        merged += merges(edition)

    # Only ~8% of Stories merge Items, so a purely random sample can't measure merging.
    # Fill a quota of merged Stories first, from Editions that have several, then fill
    # the rest at random.
    for edition in editions:
        if merged >= args.merged:
            break
        if edition["date"] not in days and merges(edition) >= 2 and len(edition["stories"]) <= 25:
            take(edition)
    for edition in editions:
        if count >= args.stories:
            break
        if edition["date"] not in days and edition not in picked:
            take(edition)

    out = []
    for e in sorted(picked, key=lambda e: e["key"]):
        items = [{k: i.get(k) for k in ITEM_FIELDS} for s in e["stories"] for i in s["items"]]
        production = [{k: s[k] for k in TEXT_FIELDS} for s in e["stories"]]
        out.append({
            "key": e["key"], "reviewed": False, "notes": "",
            "items": sorted(items, key=lambda i: i["id"]),
            # Starts as a copy of what was published. Correct it, then set reviewed: true.
            "stories": [{"item_ids": s["item_ids"], "tags": s["tags"]} for s in production],
            "production": production,
        })
    EVAL.mkdir(exist_ok=True)
    GOLD_FILE.write_text(json.dumps({
        "about": "Gold labels for the curate eval. See eval/README.md before editing.",
        "seed": args.seed, "editions": out}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(out)} Editions, {count} Stories ({merged} merged), "
          f"{sum(len(e['items']) for e in out)} Items to {GOLD_FILE.relative_to(config.ROOT)}")
    return 0


LABEL_HELP = """Commands (Story numbers as shown):
  Enter          accept this Edition as shown and mark it reviewed
  t N tag,tag    set Story N's Tags, primary first
  m N M          merge Story M into Story N
  s N K          split Item K (as listed under Story N) out into a new Story
  skip           leave this Edition unreviewed for now
  q              save and quit"""


def show(edition, by_id):
    for n, story in enumerate(edition["stories"], 1):
        print(f"\n[{n}] {', '.join(story['tags'])}")
        for k, item_id in enumerate(story["item_ids"], 1):
            item = by_id[item_id]
            excerpt = (item.get("excerpt") or "")[:160]
            print(f"    {k}. {item['source_name']}: {item['title']}\n       {excerpt}")


def label_edition(edition, ask=input):
    """Edit one Edition's gold Stories in place. Returns "done", "skip" or "quit"."""
    by_id = {i["id"]: i for i in edition["items"]}
    tags = set(config.tags())
    while True:
        print(f"\n=== {edition['key']}: {len(edition['items'])} Items, "
              f"{len(edition['stories'])} Stories ===")
        show(edition, by_id)
        command = ask("\n> ").strip()
        parts, stories = command.split(), edition["stories"]
        try:
            if not command:
                edition["reviewed"] = True
                return "done"
            if command in ("skip", "q"):
                return {"skip": "skip", "q": "quit"}[command]
            if parts[0] == "t":
                new = [t.strip() for t in parts[2].split(",") if t.strip()]
                unknown = [t for t in new if t not in tags]
                if unknown or not 1 <= len(new) <= 3:
                    print(f"Need 1-3 Tags from config/tags.yaml; unknown: {unknown}")
                    continue
                stories[int(parts[1]) - 1]["tags"] = new
            elif parts[0] == "m":
                keep, gone = stories[int(parts[1]) - 1], stories[int(parts[2]) - 1]
                keep["item_ids"] += gone["item_ids"]
                stories.remove(gone)
            elif parts[0] == "s":
                story = stories[int(parts[1]) - 1]
                if len(story["item_ids"]) < 2:
                    print("That Story has one Item; nothing to split.")
                    continue
                item_id = story["item_ids"].pop(int(parts[2]) - 1)
                stories.append({"item_ids": [item_id], "tags": list(story["tags"])})
            else:
                print(LABEL_HELP)
        except (IndexError, ValueError):
            print(LABEL_HELP)


def cmd_label(args):
    gold = json.loads(GOLD_FILE.read_text(encoding="utf-8"))
    todo = [e for e in gold["editions"] if args.all or not e["reviewed"]]
    print(LABEL_HELP)
    print("\nJudge each Story on its own: would you merge or tag it this way? Don't defer to"
          " what's shown; it is the published output, not the answer.")
    for edition in todo:
        result = label_edition(edition)
        GOLD_FILE.write_text(json.dumps(gold, indent=1, ensure_ascii=False), encoding="utf-8")
        if result == "quit":
            break
    done = sum(e["reviewed"] for e in gold["editions"])
    print(f"{done} of {len(gold['editions'])} Editions reviewed. Saved {GOLD_FILE.name}.")
    return 0


# --- Runs ---------------------------------------------------------------------------------

def run_path(name):
    return RUNS / f"{name}.json"


def load_run(name):
    """A run's Stories per Edition key. `production` is what was actually published."""
    if name == PRODUCTION:
        run = {"name": PRODUCTION,
               "editions": {e["key"]: {"stories": e["production"]} for e in load_gold()}}
        if run_path(PRODUCTION).exists():  # Keep judge verdicts and spot-checks from before.
            saved = json.loads(run_path(PRODUCTION).read_text(encoding="utf-8"))
            if "judge" in saved:
                run["judge"] = saved["judge"]
        return run
    return json.loads(run_path(name).read_text(encoding="utf-8"))


def save_run(run):
    RUNS.mkdir(parents=True, exist_ok=True)
    run_path(run["name"]).write_text(json.dumps(run, indent=1, ensure_ascii=False),
                                     encoding="utf-8")


def score_run(run):
    gold = load_gold()
    if not gold:
        sys.exit("No reviewed Editions in eval/gold.json yet. Label some first (eval/README.md).")
    missing = [e["key"] for e in gold if e["key"] not in run["editions"]]
    if missing:
        sys.exit(f"Run {run['name']} has no Stories for {', '.join(missing)}")
    return score([(e["stories"], run["editions"][e["key"]]["stories"]) for e in gold],
                 list(config.tags()))


def curate_gold(model=None):
    """Re-curate every reviewed gold Edition with the current routine/PROMPT.md."""
    run = {"name": datetime.now().strftime("%Y%m%d-%H%M%S"), "model": None,
           "prompt": curate_step.instructions(), "editions": {}, "usage": {}}
    totals = Counter()
    for edition in load_gold():
        stories, usage = curate_step.curate(edition["items"], model=model)
        run["model"] = usage.model
        run["editions"][edition["key"]] = {"stories": stories, "usage": usage.as_dict()}
        for k in ("requests", "input_tokens", "cache_read_tokens", "output_tokens", "fix_rounds"):
            totals[k] += getattr(usage, k)
        totals["seconds"] += usage.seconds
        totals["cost_usd"] += usage.cost_usd or 0
        print(f"  {edition['key']}: {len(edition['items'])} Items -> {len(stories)} Stories, "
              f"${usage.cost_usd or 0:.4f}, {usage.seconds:.0f}s, {usage.fix_rounds} fixes")
    run["usage"] = dict(totals)
    save_run(run)
    print(f"Curated {len(run['editions'])} Editions: ${totals['cost_usd']:.4f}, "
          f"{totals['seconds']:.0f}s of model time. Saved {run_path(run['name'])}")
    return run


# --- Faithfulness (LLM-as-judge) ----------------------------------------------------------

JUDGE_SYSTEM = """You check a news digest for faithfulness. You get the source Items (titles \
and excerpts) behind one Story, then the Story's title, summary and "more" paragraph.

A claim is supported if the Items state it or it follows directly from what they state. A \
claim is unsupported if it adds a fact, number, name, date, cause or consequence the Items \
don't give, or states as fact something the Items only report as a claim, rumour or plan. \
Background a well-informed reader would know (e.g. "OpenAI makes ChatGPT") is fine. Do not \
judge style, length or importance.

List each unsupported claim, quoted or closely paraphrased, with what the Items say instead. \
The verdict is "faithful" only if there are none."""


class Unsupported(BaseModel):
    claim: str
    items_say: str


class Verdict(BaseModel):
    verdict: Literal["faithful", "unfaithful"]
    unsupported: list[Unsupported]


def judge_story(client, model, story, items):
    sources = "\n\n".join(f"[{i['source_name']}] {i['title']}\n{i.get('excerpt') or '(no excerpt)'}"
                          for i in items)
    text = f"Title: {story['title']}\nSummary: {story['summary']}\nMore: {story['more']}"
    content = f"<items>\n{sources}\n</items>\n\n<story>\n{text}\n</story>"
    response = client.messages.parse(
        model=model, max_tokens=4000, system=JUDGE_SYSTEM,
        output_config={"effort": "medium"}, output_format=Verdict,
        messages=[{"role": "user", "content": content}],
    )
    return response.parsed_output, response.usage


def judge_run(run, model=None, workers=8):
    import anthropic

    model = model or curate_step.settings()["judge_model"]
    client = anthropic.Anthropic(max_retries=curate_step.settings()["max_retries"])
    gold = {e["key"]: e for e in load_gold()}
    jobs = []
    for key, edition in run["editions"].items():
        if key not in gold:
            continue
        by_id = {i["id"]: i for i in gold[key]["items"]}
        for n, story in enumerate(edition["stories"]):
            jobs.append((key, n, story, [by_id[i] for i in story["item_ids"] if i in by_id]))

    usage = curate_step.Usage(model=model)
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda j: judge_story(client, model, j[2], j[3]), jobs))
    verdicts = []
    for (key, n, story, _), (verdict, u) in zip(jobs, results):
        usage.add(u, 0)
        verdicts.append({"edition": key, "story": n, "title": story["title"],
                         "verdict": verdict.verdict,
                         "unsupported": [x.model_dump() for x in verdict.unsupported],
                         "human": None})  # Your spot-check: "faithful" or "unfaithful".
    run["judge"] = {"model": model, "verdicts": verdicts, "usage": usage.as_dict(),
                    "faithful_rate": (sum(v["verdict"] == "faithful" for v in verdicts)
                                      / len(verdicts)) if verdicts else None}
    save_run(run)
    print(f"Judged {len(verdicts)} Stories with {model}: {run['judge']['faithful_rate']:.1%} "
          f"faithful, ${usage.cost_usd or 0:.4f}. Saved {run_path(run['name'])}")
    return run


def agreement(run):
    """How often the judge agrees with your spot-check verdicts."""
    checked = [v for v in run.get("judge", {}).get("verdicts", []) if v["human"]]
    if not checked:
        return None
    agree = sum(v["human"] == v["verdict"] for v in checked)
    return {"checked": len(checked), "agree": agree, "rate": agree / len(checked),
            "judge_missed": sum(v["human"] == "unfaithful" and v["verdict"] == "faithful"
                                for v in checked),
            "judge_false_alarm": sum(v["human"] == "faithful" and v["verdict"] == "unfaithful"
                                     for v in checked)}


# --- Reports and commands -----------------------------------------------------------------

def fmt(x):
    return "n/a" if x is None else f"{x:.3f}"


def report(metrics, title):
    rows = [("Merge precision", "merge_precision"), ("Merge recall", "merge_recall"),
            ("Merge F1", "merge_f1"), ("Stories matched exactly", "story_exact_match"),
            ("Tag precision", "tag_precision"), ("Tag recall", "tag_recall"),
            ("Tag F1", "tag_f1"), ("Primary Tag accuracy", "primary_tag_accuracy"),
            ("Faithful Summaries", "faithful_rate")]
    lines = [f"## {title}", "",
             f"{metrics['editions']} Editions, {metrics['gold_stories']} gold Stories, "
             f"{metrics['items']} Items, {metrics['gold_merge_pairs']} gold merge pairs.", "",
             "| Metric | Value |", "|---|---|"]
    lines += [f"| {label} | {fmt(metrics.get(key))} |" for label, key in rows if key in metrics]
    lines += ["", "| Tag | Precision | Recall | F1 | Gold Items |", "|---|---|---|---|---|"]
    for t, v in metrics["per_tag"].items():
        lines.append(f"| {t} | {fmt(v['precision'])} | {fmt(v['recall'])} | "
                     f"{fmt(v['f1'])} | {v['gold_items']} |")
    return "\n".join(lines) + "\n"


def metrics_for(run):
    metrics = score_run(run)
    if "judge" in run:
        metrics["faithful_rate"] = run["judge"]["faithful_rate"]
    return metrics


def cmd_score(args):
    print(report(metrics_for(load_run(args.run)), f"Run: {args.run}"))
    return 0


def cmd_curate(args):
    run = curate_gold(args.model)
    print(report(score_run(run), f"Run: {run['name']}"))
    return 0


def cmd_judge(args):
    judge_run(load_run(args.run), args.model)
    return 0


def cmd_agreement(args):
    result = agreement(load_run(args.run))
    if not result:
        sys.exit('No spot-checks yet: set "human" to "faithful" or "unfaithful" on some verdicts.')
    print(f"Judge agrees with you on {result['agree']} of {result['checked']} "
          f"({result['rate']:.1%}). Missed {result['judge_missed']} unfaithful Stories, "
          f"{result['judge_false_alarm']} false alarms.")
    return 0


def cmd_gate(args):
    """Re-curate gold with today's prompt, judge it, and compare with the baseline."""
    if not BASELINE_FILE.exists():
        # A gate that cannot run must not block prompt PRs, and curating
        # without a baseline would spend API credits for nothing.
        if os.environ.get("CI"):
            print("::warning::No eval/baseline.json yet — the Gate cannot run. "
                  "Label the Gold set (eval/LABELING.md), then establish the baseline with "
                  "`python -m ainews.eval gate --update-baseline`.")
        else:
            print("No eval/baseline.json yet. Establish it after labelling the "
                  "Gold set — see eval/LABELING.md.")
        return 0
    run = judge_run(curate_gold(args.model), args.judge_model)
    metrics = metrics_for(run)
    print(report(metrics, f"Gate run: {run['name']}"))
    if args.update_baseline:
        BASELINE_FILE.write_text(json.dumps(
            {"run": run["name"], "model": run["model"], "judge_model": run["judge"]["model"],
             "cost_usd": run["usage"]["cost_usd"] + (run["judge"]["usage"]["cost_usd"] or 0),
             **{k: metrics[k] for k in GATED}}, indent=1), encoding="utf-8")
        print(f"Saved the baseline to {BASELINE_FILE.relative_to(config.ROOT)}. Commit it.")
        return 0
    failures = gate_failures(metrics, json.loads(BASELINE_FILE.read_text(encoding="utf-8")))
    if failures:
        print("GATE FAILED. These fell more than "
              f"{TOLERANCE} below the baseline:\n  " + "\n  ".join(failures))
        return 1
    print("Gate passed: nothing fell more than "
          f"{TOLERANCE} below the baseline. Run with --update-baseline to adopt these numbers.")
    return 0


def main():
    config.load_env()
    parser = argparse.ArgumentParser(prog="python -m ainews.eval")
    steps = parser.add_subparsers(dest="step", required=True)
    p = steps.add_parser("sample")
    p.add_argument("--stories", type=int, default=100)
    p.add_argument("--merged", type=int, default=15, help="merged Stories to include")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--since", default="2026-10-11")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=sample)
    p = steps.add_parser("label")
    p.add_argument("--all", action="store_true", help="also revisit reviewed Editions")
    p.set_defaults(func=cmd_label)
    p = steps.add_parser("score")
    p.add_argument("run", nargs="?", default=PRODUCTION)
    p.set_defaults(func=cmd_score)
    p = steps.add_parser("curate")
    p.add_argument("--model")
    p.set_defaults(func=cmd_curate)
    p = steps.add_parser("judge")
    p.add_argument("run", nargs="?", default=PRODUCTION)
    p.add_argument("--model")
    p.set_defaults(func=cmd_judge)
    p = steps.add_parser("agreement")
    p.add_argument("run", nargs="?", default=PRODUCTION)
    p.set_defaults(func=cmd_agreement)
    p = steps.add_parser("gate")
    p.add_argument("--model")
    p.add_argument("--judge-model")
    p.add_argument("--update-baseline", action="store_true")
    p.set_defaults(func=cmd_gate)
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
