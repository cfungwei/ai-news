"""Characterization tests for the fetch window logic in fetch.main.

These pin today's behaviour (plan 002); they do not demand improvements.
The fake fetchers replace fetch.FETCHERS, so no network is touched.
"""

import json
from datetime import datetime, timedelta, timezone

from ainews import config, fetch

SOURCE = {"id": "x", "name": "X", "kind": "feed", "url": "https://example.invalid"}


def item(source_id, key):
    return {"id": f"{source_id}:{key}", "source": source_id, "source_name": source_id.title(),
            "title": f"Item {key}", "url": f"https://example.invalid/{key}",
            "published": None, "excerpt": ""}


def setup_env(monkeypatch, tmp_path):
    """Redirect every path fetch.main touches into tmp_path; one fake Source."""
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    build = tmp_path / "build"
    build.mkdir()
    monkeypatch.setattr(config, "STATE", state_dir)
    monkeypatch.setattr(config, "SEEN_FILE", state_dir / "seen.json")
    monkeypatch.setattr(config, "BUILD", build)
    monkeypatch.setattr(config, "ITEMS_FILE", build / "items.json")
    monkeypatch.setattr(config, "sources", lambda: [SOURCE])


def written():
    return json.loads(config.ITEMS_FILE.read_text())


class TestFetchWindow:
    def test_first_run_uses_the_lookback_window(self, monkeypatch, tmp_path):
        setup_env(monkeypatch, tmp_path)
        captured = {}

        def fake(client, source, since, state):
            captured["since"] = since
            return []

        monkeypatch.setitem(fetch.FETCHERS, "feed", fake)
        lookback = timedelta(hours=config.settings()["first_run_lookback_hours"])
        before = datetime.now(timezone.utc)
        fetch.main()
        after = datetime.now(timezone.utc)
        # Two datetime.now() calls happen inside main(); compare with bounds, not equality.
        since = datetime.fromisoformat(written()["since"])
        assert before - lookback <= since <= after - lookback
        assert captured["since"] == since

    def test_seen_items_are_dropped(self, monkeypatch, tmp_path):
        setup_env(monkeypatch, tmp_path)
        config.SEEN_FILE.write_text(json.dumps(
            {"last_digest": None, "source_ok": {}, "seen": {"x": ["x:1"]}, "baselined": []}))

        def fake(client, source, since, state):
            return [item("x", "1"), item("x", "2")]

        monkeypatch.setitem(fetch.FETCHERS, "feed", fake)
        fetch.main()
        assert [i["id"] for i in written()["items"]] == ["x:2"]

    def test_a_failed_source_keeps_its_window_open(self, monkeypatch, tmp_path):
        setup_env(monkeypatch, tmp_path)
        last_ok = "2026-09-26T01:00:00+00:00"
        config.SEEN_FILE.write_text(json.dumps(
            {"last_digest": datetime.now(timezone.utc).isoformat(),
             "source_ok": {"x": last_ok}, "seen": {}, "baselined": []}))
        captured = {}

        def fake(client, source, since, state):
            captured["since"] = since
            return []

        monkeypatch.setitem(fetch.FETCHERS, "feed", fake)
        fetch.main()
        assert captured["since"] == datetime.fromisoformat(last_ok)

    def test_a_failing_source_is_recorded_not_fatal(self, monkeypatch, tmp_path):
        setup_env(monkeypatch, tmp_path)

        def fake(client, source, since, state):
            raise ValueError("boom")

        monkeypatch.setitem(fetch.FETCHERS, "feed", fake)
        fetch.main()
        data = written()
        assert data["sources_failed"] == [{"source": "x", "name": "X", "error": "ValueError: boom"}]
        assert data["items"] == []

    def test_items_json_shape(self, monkeypatch, tmp_path):
        setup_env(monkeypatch, tmp_path)

        def fake(client, source, since, state):
            return [item("x", "1")]

        monkeypatch.setitem(fetch.FETCHERS, "feed", fake)
        fetch.main()
        data = written()
        assert {"fetched_at", "since", "sources_failed", "items"} <= data.keys()
        entry = data["items"][0]
        keys = {"id", "source", "source_name", "title", "url", "published", "excerpt"}
        assert keys <= entry.keys()
