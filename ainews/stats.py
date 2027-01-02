"""Headline numbers from the `digests` branch: how reliably Editions go out, how much
news they carry, how far curation compresses it, Source uptime and Feedback.

    python -m ainews.stats            Markdown report, from the four-Edition schedule on
    python -m ainews.stats --since 2026-09-27 --json

Reads build/site (checked out from the `digests` branch first). Changes nothing.
"""

import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta

from ainews import config, site

# The day the four-Edition schedule started (commit 78fdcfd). Earlier days had one Digest.
FOUR_EDITIONS_SINCE = "2026-10-11"


def load_editions(since=None):
    editions = []
    for path in sorted((config.SITE / "data").glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        if since and saved["date"] < since:
            continue
        saved["key"] = path.stem
        editions.append(saved)
    return editions


def scheduled_slots(first, last, times, now):
    """Every (date, time) Edition slot from `first` to `last` that is already due."""
    slots, day = [], date.fromisoformat(first)
    while day <= date.fromisoformat(last):
        for time in times:
            hours, minutes = (int(x) for x in time.split(":"))
            due = datetime(day.year, day.month, day.day, hours, minutes, tzinfo=now.tzinfo)
            if due <= now:
                slots.append((day.isoformat(), time))
        day += timedelta(days=1)
    return slots


def compute(editions, state, times, now):
    if not editions:
        return {}
    first, last = editions[0]["date"], now.date().isoformat()
    slots = scheduled_slots(first, last, times, now)
    published = {(e["date"], e["edition"]) for e in editions}
    by_time = {t: {"scheduled": 0, "published": 0} for t in times}
    for day, time in slots:
        by_time[time]["scheduled"] += 1
        by_time[time]["published"] += (day, time) in published

    stories = [s for e in editions for s in e["stories"]]
    items = [i for s in stories for i in s["items"]]
    days = len({e["date"] for e in editions})
    sizes = Counter(len(s["item_ids"]) for s in stories)

    source_ids = [s["id"] for s in config.sources()]
    names = {s["id"]: s["name"] for s in config.sources()}
    failed = Counter(f["source"] for e in editions for f in e["failed"])
    item_counts = Counter(i["source"] for i in items)
    uptime = {
        sid: {"name": names[sid], "items": item_counts[sid], "failed_editions": failed[sid],
              "uptime": 1 - failed[sid] / len(editions)}
        for sid in source_ids
    }

    votes = state.get("votes") or {}
    reactions = state.get("feedback") or {}
    return {
        "from": first, "to": last, "days": days,
        "editions_scheduled": len(slots),
        "editions_published": len(published),
        "edition_success_rate": len(published) / len(slots) if slots else None,
        "by_edition_time": by_time,
        "editions_fully_fetched": sum(not e["failed"] for e in editions) / len(editions),
        "items": len(items), "stories": len(stories),
        "items_per_day": len(items) / days, "stories_per_day": len(stories) / days,
        "items_per_story": len(items) / len(stories) if stories else None,
        "merged_story_share": 1 - sizes[1] / len(stories) if stories else None,
        "largest_story": max(sizes) if sizes else 0,
        "primary_tags": dict(Counter(s["tags"][0] for s in stories).most_common()),
        "sources": uptime,
        "page_votes": {"stories": len(votes),
                       "up": sum(v["up"] for v in votes.values()),
                       "down": sum(v["down"] for v in votes.values())},
        "telegram_reactions": {"stories": len(reactions),
                               "up": sum(r["up"] for r in reactions.values()),
                               "down": sum(r["down"] for r in reactions.values())},
    }


def pct(x):
    return "n/a" if x is None else f"{x:.1%}"


def weekly_text(editions, state, times, now):
    """A few plain-text lines summarising the last week, for Telegram.

    Deliberately short: it rides along with the weekly health message.
    """
    since = (now.date() - timedelta(days=7)).isoformat()
    week = [e for e in editions if e["date"] >= since]
    if not week:
        return "No Editions published in the last 7 days."
    s = compute(week, state, times, now)
    lines = [f"📈 Last 7 days ({s['from']} to {s['to']}):",
             f"• Editions: {s['editions_published']} of {s['editions_scheduled']} scheduled",
             f"• Every Source fetched: {pct(s['editions_fully_fetched'])}",
             f"• {s['items']} Items in {s['stories']} Stories"]
    worst = min(s["sources"].values(), key=lambda v: v["uptime"])
    lines.append(f"• Lowest Source uptime: {worst['name']} at {pct(worst['uptime'])}")
    if s["page_votes"]["stories"]:
        lines.append(f"• Page votes: {s['page_votes']['up']} 👍 / {s['page_votes']['down']} 👎")
    return "\n".join(lines)


def markdown(s):
    if not s:
        return "No Editions found.\n"
    lines = [
        f"# ai-news numbers, {s['from']} to {s['to']}\n",
        "| Measure | Value |", "|---|---|",
        f"| Editions published / scheduled | {s['editions_published']} / {s['editions_scheduled']}"
        f" ({pct(s['edition_success_rate'])}) |",
        f"| Editions with every Source fetched | {pct(s['editions_fully_fetched'])} |",
        f"| Items collected | {s['items']} ({s['items_per_day']:.1f} a day) |",
        f"| Stories published | {s['stories']} ({s['stories_per_day']:.1f} a day) |",
        f"| Items per Story | {s['items_per_story']:.2f} |",
        f"| Stories that merged 2+ Items | {pct(s['merged_story_share'])} |",
        f"| Largest Story | {s['largest_story']} Items |",
        f"| Page votes | {s['page_votes']['up']} 👍 / {s['page_votes']['down']} 👎"
        f" on {s['page_votes']['stories']} Stories |",
        f"| Telegram reactions (old design) | {s['telegram_reactions']['up']} 👍 /"
        f" {s['telegram_reactions']['down']} 👎 |",
        "", "## Editions by scheduled time\n", "| Time | Published | Scheduled |", "|---|---|---|",
    ]
    lines += [f"| {t} | {v['published']} | {v['scheduled']} |"
              for t, v in s["by_edition_time"].items()]
    lines += ["", "## Source uptime\n", "| Source | Items | Editions failed | Uptime |",
              "|---|---|---|---|"]
    for sid, v in sorted(s["sources"].items(), key=lambda kv: kv[1]["uptime"]):
        lines.append(f"| {v['name']} | {v['items']} | {v['failed_editions']} | "
                     f"{pct(v['uptime'])} |")
    lines += ["", "## Primary Tags\n", "| Tag | Stories |", "|---|---|"]
    lines += [f"| {t} | {n} |" for t, n in s["primary_tags"].items()]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(prog="python -m ainews.stats")
    parser.add_argument("--since", default=FOUR_EDITIONS_SINCE,
                        help=f"first day to count (default {FOUR_EDITIONS_SINCE})")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-checkout", action="store_true", help="use build/site as it is")
    args = parser.parse_args()
    if not args.no_checkout:
        site.checkout()
    state = json.loads(config.SEEN_FILE.read_text(encoding="utf-8"))
    result = compute(load_editions(args.since), state, config.editions(), config.now())
    print(json.dumps(result, indent=1) if args.json else markdown(result))


if __name__ == "__main__":
    main()
