"""Characterization tests for stats.compute (plan 002).

The fake saved Editions use the shape stats.load_editions produces: dict with
date, edition, failed, stories, plus key. Stories carry both item_ids and the
items themselves, because compute reads both.
"""

from datetime import datetime

from ainews import config, stats


def edition(day, time, stories, failed=()):
    return {"date": day, "edition": time,
            "failed": [{"source": f, "name": f} for f in failed],
            "stories": stories, "key": f"{day}-{time.replace(':', '')}"}


def story(tags, item_ids, sources):
    return {"title": "T", "tags": tags, "item_ids": item_ids,
            "items": [{"id": i, "source": s, "source_name": s.title(), "title": i,
                       "url": f"https://example.com/{i}", "published": None, "excerpt": ""}
                      for i, s in zip(item_ids, sources)]}


class TestCompute:
    def test_counts_and_uptime(self):
        ids = [s["id"] for s in config.sources()]
        sid1, sid2 = ids[0], ids[1]
        editions = [
            edition("2026-10-11", "11:30", [story(["models"], ["a", "b"], [sid1, sid1])],
                    failed=[sid2]),
            edition("2026-10-11", "16:30", [story(["research"], ["c"], [sid2])]),
        ]
        state = {"votes": {"s": {"up": 2, "down": 1}}, "feedback": {}}
        now = datetime(2026, 10, 11, 23, 0)
        report = stats.compute(editions, state, ["06:30", "11:30", "16:30", "21:30"], now)

        assert report["editions_published"] == 2
        assert report["items"] == 3
        assert report["stories"] == 2
        assert report["items_per_story"] == 1.5
        assert report["sources"][sid2]["failed_editions"] == 1
        assert report["sources"][sid2]["uptime"] < 1
