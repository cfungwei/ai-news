"""Characterization tests for Run orchestration: record(), publish, prepare.

These pin today's behaviour (plan 002), including two deliberate quirks:
the double site.publish in publish() (crash recovery) and prepare returning
DONE without re-fetching an Edition that is already sent.
"""

import json
from argparse import Namespace

from ainews import config, fetch, run, site


def item(item_id, source, published="2026-09-26T01:00:00+00:00"):
    return {"id": item_id, "source": source, "source_name": source.title(), "title": item_id,
            "url": f"https://example.com/{item_id}", "published": published, "excerpt": ""}


def story(title, tags, item_ids):
    return {"title": title, "tags": tags, "tagged_by": "agent", "summary": f"{title} summary.",
            "more": f"{title} more.", "item_ids": item_ids}


class TestRecord:
    def test_seen_source_ok_and_last_digest(self, monkeypatch, tmp_path):
        seen_file = tmp_path / "seen.json"
        monkeypatch.setattr(config, "STATE", tmp_path / "state")
        monkeypatch.setattr(config, "SEEN_FILE", seen_file)
        sources = [{"id": "x", "name": "X"}, {"id": "y", "name": "Y"}, {"id": "z", "name": "Z"}]
        monkeypatch.setattr(config, "sources", lambda: sources)
        fetched_at = "2026-09-26T01:00:00+00:00"
        fetched = {
            "fetched_at": fetched_at,
            "since": fetched_at,
            "sources_failed": [{"source": "z", "name": "Z", "error": "ValueError: boom"}],
            "items": [item("x:1", "x"), item("y:1", "y")],
        }
        run.record(fetched)
        state = json.loads(seen_file.read_text())
        assert state["seen"]["x"] == ["x:1"]
        assert state["seen"]["y"] == ["y:1"]
        assert set(state["source_ok"]) == {"x", "y"}  # only the Sources that did not fail
        assert state["last_digest"] == fetched_at


class TestPublishFlow:
    def test_publish_renders_then_publishes_twice(self, monkeypatch, tmp_path):
        site_dir = tmp_path / "site"
        (site_dir / "data").mkdir(parents=True)
        digests = site_dir / "digests"
        digests.mkdir()
        build = tmp_path / "build"
        build.mkdir()
        state_dir = site_dir / "state"
        monkeypatch.setattr(config, "SITE", site_dir)
        monkeypatch.setattr(config, "DIGESTS", digests)
        monkeypatch.setattr(config, "STATE", state_dir)
        monkeypatch.setattr(config, "SEEN_FILE", state_dir / "seen.json")
        monkeypatch.setattr(config, "ITEMS_FILE", build / "items.json")
        monkeypatch.setattr(config, "STORIES_FILE", build / "stories.json")

        fetched = {"fetched_at": "2026-09-26T01:00:00+00:00", "since": None,
                   "sources_failed": [],
                   "items": [item("a1", "verge"), item("a2", "techcrunch")]}
        config.ITEMS_FILE.write_text(json.dumps(fetched))
        config.STORIES_FILE.write_text(json.dumps(
            {"stories": [story("Model ships", ["models"], ["a1", "a2"])]}))

        sent, pushed = [], []
        monkeypatch.setattr(run, "send", lambda edition: sent.append(edition.key))
        monkeypatch.setattr(site, "publish", lambda message: pushed.append(message))

        run.publish(Namespace(local=False))

        assert len(sent) == 1
        # Today's behaviour, pinned: site is pushed before Telegram (crash recovery)
        # and once more after, so a Telegram failure still leaves the Edition published.
        assert len(pushed) == 2
        assert list(digests.glob("*.md"))  # the Edition markdown exists (real clock, glob)
        assert list((site_dir / "data").glob("*.json"))


class TestPrepareAlreadySent:
    def test_done_without_fetching(self, monkeypatch, tmp_path):
        site_dir = tmp_path / "site"
        (site_dir / "data").mkdir(parents=True)
        state_dir = site_dir / "state"
        state_dir.mkdir()
        monkeypatch.setattr(config, "SITE", site_dir)
        monkeypatch.setattr(config, "DIGESTS", site_dir / "digests")
        monkeypatch.setattr(config, "STATE", state_dir)
        monkeypatch.setattr(config, "SEEN_FILE", state_dir / "seen.json")
        monkeypatch.setattr(config, "ITEMS_FILE", tmp_path / "items.json")

        edition = run.Edition()  # the real current Edition, from the real clock
        edition.markdown.parent.mkdir(parents=True, exist_ok=True)
        edition.markdown.write_text("# done")
        edition.data.parent.mkdir(parents=True, exist_ok=True)
        edition.data.write_text(json.dumps({"date": edition.date, "edition": edition.time,
                                            "failed": [], "stories": []}))
        config.SEEN_FILE.write_text(json.dumps(
            {"last_digest": None, "source_ok": {}, "seen": {}, "baselined": [],
             "telegram_sent": edition.key}))

        fetched_calls = []
        monkeypatch.setattr(fetch, "main", lambda: fetched_calls.append("fetch"))
        monkeypatch.setattr(site, "checkout", lambda: None)
        monkeypatch.setattr(run.telegram, "check_env", lambda: None)
        monkeypatch.setattr(run, "refresh_votes", lambda: False)

        assert run.prepare(Namespace()) == run.DONE
        assert fetched_calls == []
