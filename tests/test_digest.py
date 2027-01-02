import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pytest

from ainews import config, feeds, fetch, health, pages, render, run, search, stats, telegram
from ainews.run import RunFailed, check_fetch

TAG_ORDER = ["models", "research", "agents", "tools", "open-source", "products", "industry",
             "policy", "hardware", "robotics", "other"]


def item(item_id, source, published="2026-09-26T01:00:00+00:00"):
    return {"id": item_id, "source": source, "source_name": source.title(), "title": item_id,
            "url": f"https://example.com/{item_id}", "published": published, "excerpt": ""}


def story(title, tags, item_ids):
    return {"title": title, "tags": tags, "tagged_by": "agent", "summary": f"{title} summary.",
            "more": f"{title} more.", "item_ids": item_ids}


ITEMS = {i["id"]: i for i in [
    item("a1", "verge"), item("a2", "techcrunch"), item("a3", "hn"),
    item("b1", "verge", "2026-09-26T05:00:00+00:00"),
    item("c1", "techcrunch"), item("c2", "hn"),
    item("d1", "verge"), item("e1", "hn"), item("f1", "verge"),
]}


def ordered(stories):
    return render.order(stories, ITEMS, TAG_ORDER)


def saved_edition(day, stories, failed=(), edition="06:30"):
    return {"date": day, "edition": edition, "failed": [{"source": f, "name": f} for f in failed],
            "stories": ordered(stories)}


class TestValidate:
    def test_accepts_every_item_in_exactly_one_story(self):
        render.validate({"a1": {}, "a2": {}}, [story("A", ["models"], ["a1", "a2"])])

    def test_lists_every_problem(self):
        stories = [story("A", ["crypto"], ["a1"]), story("B", ["models"], ["a1", "zz"])]
        with pytest.raises(render.InvalidStories) as error:
            render.validate({"a1": {}, "a2": {}}, stories)
        message = str(error.value)
        assert "unknown Tag 'crypto'" in message
        assert "Item a1 is in Stories 1 and 2" in message
        assert "Item a2 is in no Story" in message
        assert "unknown Item zz" in message

    def test_rejects_missing_fields(self):
        broken = story("A", ["models"], ["a1"]) | {"summary": ""}
        with pytest.raises(render.InvalidStories, match="has no summary"):
            render.validate({"a1": {}}, [broken])

    def test_rejects_long_titles_and_summaries(self):
        long = story("T" * 91, ["models"], ["a1"]) | {"summary": "word " * 46}
        with pytest.raises(render.InvalidStories) as error:
            render.validate({"a1": {}}, [long])
        assert "title is over 90 characters" in str(error.value)
        assert "summary is over 45 words" in str(error.value)

    def test_accepts_limits_exactly(self):
        ok = story("T" * 90, ["models"], ["a1"]) | {"summary": "word " * 45}
        render.validate({"a1": {}}, [ok])


class TestOrder:
    def test_coverage_counts_distinct_sources(self):
        [s] = ordered([story("A", ["models"], ["a1", "a2", "a3", "d1"])])
        assert s["coverage"] == 3

    def test_groups_by_primary_tag_biggest_first_other_last(self):
        stories = ordered([
            story("other 1", ["other"], ["a1"]), story("other 2", ["other"], ["a2"]),
            story("other 3", ["other"], ["a3"]),
            story("policy", ["policy"], ["b1"]),
            story("agents 1", ["agents", "models"], ["c1"]), story("agents 2", ["agents"], ["c2"]),
            story("models", ["models"], ["d1"]),
        ])
        assert [tag for tag, _ in render.groups(stories, TAG_ORDER)] == [
            "agents", "models", "policy", "other"]  # Ties between models and policy: Tag order.

    def test_inside_a_group_coverage_then_newest(self):
        stories = ordered([
            story("coverage 1, older", ["models"], ["d1"]),
            story("coverage 1, newer", ["models"], ["b1"]),
            story("coverage 2", ["models"], ["c1", "c2"]),
        ])
        assert [s["title"] for s in stories] == [
            "coverage 2", "coverage 1, newer", "coverage 1, older"]


class TestMarkdown:
    def test_quiet_edition_with_unavailable_note(self):
        text = render.markdown("AI Digest", [], [{"source": "vb", "name": "VentureBeat AI"}],
                               TAG_ORDER)
        assert "Nothing new since the last Digest." in text
        assert "Unavailable this Edition: VentureBeat AI" in text

    def test_grouped_under_tag_headings(self):
        text = render.markdown("AI Digest", ordered([story("M", ["industry"], ["e1"])]), [],
                               TAG_ORDER)
        assert "## 💼 Industry" in text and "### M" in text


class TestTelegram:
    def messages(self, stories, failed=()):
        return telegram.edition_messages(
            "AI Digest · 2026-10-11 · 11:30", stories, list(failed), "https://x/2026/10/11/",
            lambda s: f"https://x/{s['title']}/", TAG_ORDER)

    def test_one_line_per_story_grouped_by_tag(self):
        [text] = self.messages(ordered([story("Sonnet 5.5 ships", ["models"], ["a1"]),
                                        story("Agents & <tools>", ["agents"], ["c1"])]))
        assert text.startswith("🗞 <b>AI Digest · 2026-10-11 · 11:30</b> · 2 Stories")
        assert ("<b>🧠 Models</b>\n• <a href=\"https://x/Sonnet 5.5 ships/\">"
                "Sonnet 5.5 ships</a>") in text
        assert "Agents &amp; &lt;tools&gt;" in text
        assert "summary" not in text  # Summaries live on the Story page.
        assert text.endswith('<a href="https://x/2026/10/11/">Open the day\'s page →</a>')

    def test_long_editions_split_between_groups(self):
        tags = ["models", "agents", "tools", "policy", "industry"]
        items = {f"{tag}{n}": item(f"{tag}{n}", "verge") for tag in tags for n in range(12)}
        stories = render.order([story(f"{tag} {n} " + "x" * 70, [tag], [f"{tag}{n}"])
                                for tag in tags for n in range(12)], items, TAG_ORDER)
        messages = self.messages(stories)
        assert len(messages) > 1
        assert all(len(m) <= telegram.LIMIT for m in messages)
        for m in messages:  # Every message starts a group, never mid-group.
            assert m.startswith(("🗞", "<b>"))

    def test_oversized_tag_group_splits_at_line_boundaries(self):
        # One Tag group alone over Telegram's limit: it must split between lines,
        # never inside one, and every Story's line must survive exactly once.
        n = 30
        items = {f"big{i}": item(f"big{i}", "verge") for i in range(n)}
        stories = render.order(
            [story(f"Story {i} " + "x" * 160, ["models"], [f"big{i}"]) for i in range(n)],
            items, TAG_ORDER)
        messages = self.messages(stories)
        assert all(len(m) <= telegram.LIMIT for m in messages)
        assert len(messages) > 2  # head, split group fragments, footer
        joined = "\n".join(messages)
        for s in stories:
            line = f'• <a href="https://x/{s["title"]}/">{telegram.escape(s["title"])}</a>'
            assert joined.count(line) == 1
        # Fragments of a split group carry a recognizable heading.
        assert any("(continued)" in m for m in messages[1:-1])

    def test_near_limit_story_stays_one_message(self):
        # A single Story whose line nearly fills a message: no regression.
        # The title appears twice per line (href + text), so the pad halves it.
        pad = (telegram.LIMIT - 400) // 2
        stories = render.order([story("S " + "y" * pad, ["models"], ["one"])],
                               {"one": item("one", "verge")}, TAG_ORDER)
        [text] = self.messages(stories)
        assert len(text) <= telegram.LIMIT

    def test_split_block_units(self):
        heading = "<b>H</b>"
        block = heading + "\n" + "\n".join("z" * 1000 for _ in range(5))
        pieces = telegram.split_block(block, 4096)
        assert all(len(p) <= 4096 for p in pieces)
        assert len(pieces) > 1
        for p in pieces:
            assert p.startswith(heading) or "(continued)" in p.split("\n", 1)[0]
        # No line is cut: every original body line survives whole.
        assert "\n".join(line for p in pieces for line in p.split("\n")[1:]) == "\n".join(
            "z" * 1000 for _ in range(5))

    def test_quiet_edition(self):
        [text] = self.messages([])
        assert "nothing new" in text

    def test_failure_message_says_next_edition_catches_up(self):
        text = telegram.failure_message("AI Digest · 2026-09-30 · 11:30", "boom")
        assert "11:30 failed" in text and "next Edition" in text


class TestPages:
    def test_story_id_and_path(self):
        saved = {"date": "2026-10-11", "edition": "11:30"}
        assert pages.story_id(saved, 2) == "2026-10-11-1130-3"
        assert pages.story_path("2026-10-11-1130-3") == "2026/10/11/1130-3/"

    def test_day_page_lists_editions_newest_first_linking_story_pages(self):
        morning = saved_edition("2026-10-11", [story("A", ["models"], ["a1"])])
        noon = saved_edition("2026-10-11", [story("B", ["agents"], ["b1"])], edition="11:30")
        html = pages.day_page("2026-10-11", [noon, morning], TAG_ORDER)
        assert html.index("11:30 Edition") < html.index("06:30 Edition")
        assert '<a href="1130-1/">B</a>' in html and '<a href="0630-1/">A</a>' in html

    def test_day_page_identical_stories_link_to_their_own_pages(self):
        # Two byte-identical Stories in one Edition: each must link to its own
        # position, not both to the first equal match.
        saved = saved_edition("2026-10-11", [story("Same", ["models"], ["a1"]),
                                             story("Same", ["models"], ["a1"])])
        html = pages.day_page("2026-10-11", [saved], TAG_ORDER)
        assert '<a href="0630-1/">Same</a>' in html
        assert '<a href="0630-2/">Same</a>' in html

    def test_day_page_normal_edition_links_in_digest_order(self):
        # Regression guard: a normal Edition's links are unchanged.
        saved = saved_edition("2026-10-11", [story("A", ["models"], ["a1"]),
                                             story("B", ["agents"], ["b1"]),
                                             story("C", ["models"], ["a2"])])
        html = pages.day_page("2026-10-11", [saved], TAG_ORDER)
        assert '<a href="0630-1/">A</a>' in html  # models group first; B is newest
        assert '<a href="0630-2/">C</a>' in html
        assert '<a href="0630-3/">B</a>' in html

    def test_story_page_has_votes_then_the_story(self):
        saved = saved_edition("2026-10-11", [story("A <b>", ["models"], ["a1", "a2"])],
                              edition="11:30")
        html = pages.story_page(saved["stories"][0], "2026-10-11-1130-1", saved)
        assert html.index('class="votes"') < html.index("<h1>A &lt;b&gt;</h1>")
        assert 'story = "2026-10-11-1130-1"' in html
        assert "A &lt;b&gt; summary." in html and "Verge: a1" in html

    def test_pages_carry_identity_meta(self):
        # One edit to page() fixes every page: icon, description, social card.
        saved = saved_edition("2026-10-11", [story("A <b>", ["models"], ["a1", "a2"])],
                              edition="11:30")
        html = pages.story_page(saved["stories"][0], "2026-10-11-1130-1", saved)
        assert 'rel="icon"' in html and "A &lt;b&gt;" in html  # escaping unchanged
        assert 'name="description"' in html
        assert 'property="og:title"' in html
        assert 'name="twitter:card"' in html

    def test_page_head_advertises_tag_feeds(self):
        # Autodiscovery: every page head links one RSS feed per Tag.
        saved = saved_edition("2026-10-11", [story("A", ["models"], ["a1"])])
        html = pages.story_page(saved["stories"][0], "2026-10-11-0630-1", saved)
        assert 'rel="alternate"' in html
        assert 'type="application/rss+xml"' in html
        assert "feeds/models.xml" in html

    def test_story_page_links_prev_and_next(self):
        # Display order (newest Edition first): 1130-1, 1130-2, 0630-1, 0630-2.
        noon = saved_edition("2026-10-11", [story("A", ["models"], ["a1"]),
                                            story("B", ["agents"], ["b1"])], edition="11:30")
        morning = saved_edition("2026-10-11", [story("C", ["models"], ["a2"]),
                                               story("D", ["agents"], ["d1"])])
        html_first = pages.story_page(noon["stories"][0], "2026-10-11-1130-1", noon,
                                      next_sid="2026-10-11-1130-2")
        assert "Previous Story" not in html_first
        assert 'href="../1130-2/"' in html_first and "Next Story →" in html_first
        html_mid = pages.story_page(noon["stories"][1], "2026-10-11-1130-2", noon,
                                    prev_sid="2026-10-11-1130-1",
                                    next_sid="2026-10-11-0630-1")
        assert 'href="../1130-1/"' in html_mid and 'href="../0630-1/"' in html_mid
        html_last = pages.story_page(morning["stories"][1], "2026-10-11-0630-2", morning,
                                     prev_sid="2026-10-11-0630-1")
        assert "Next Story" not in html_last
        assert 'href="../0630-1/"' in html_last and "← Previous Story" in html_last

    def test_day_page_warns_once_per_day(self):
        failed = ("FakeSource",)  # Not in ITEMS, so its name is unique to the warning.
        noon = saved_edition("2026-10-11", [story("A", ["models"], ["a1"])],
                             failed=failed, edition="11:30")
        morning = saved_edition("2026-10-11", [story("B", ["agents"], ["b1"])],
                                failed=failed)
        html = pages.day_page("2026-10-11", [noon, morning], TAG_ORDER)
        assert html.count("Unavailable") == 1  # Was one per Edition before.
        assert "Unavailable today: FakeSource" in html
        assert html.count("FakeSource") == 1


class TestHomepage:
    def site(self, monkeypatch, tmp_path, editions):
        """A tmp SITE with saved Editions under data/, for index rendering."""
        site = tmp_path / "site"
        data = site / "data"
        data.mkdir(parents=True)
        for day, stories in editions.items():
            saved = saved_edition(day, stories, edition="06:30")
            (data / f"{day}-0630.json").write_text(json.dumps(saved), encoding="utf-8")
        monkeypatch.setattr(config, "SITE", site)

    def test_homepage_shows_latest_day_stories_above_archive(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path, {
            "2026-10-12": [story("Fresh", ["models"], ["a1"])],
            "2026-10-11": [story("Old", ["agents"], ["b1"])],
        })
        html = pages.index_page(["2026-10-12", "2026-10-11"])
        assert "Fresh" in html
        assert html.index("Fresh") < html.index("<h2>Archive</h2>")
        assert 'href="2026/10/12/"' in html and 'href="2026/10/11/"' in html

    def test_homepage_groups_archive_by_month(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path, {
            "2026-10-12": [story("A", ["models"], ["a1"])],
            "2026-09-30": [story("B", ["agents"], ["b1"])],
        })
        html = pages.index_page(["2026-10-12", "2026-09-30"])
        assert "October 2026" in html and "September 2026" in html
        assert html.index("October 2026") < html.index('<a href="2026/10/12/">')
        assert html.index("September 2026") < html.index('<a href="2026/09/30/">')

    def test_homepage_empty_dates_still_renders(self):
        html = pages.index_page([])
        assert "<h1>AI Digest</h1>" in html
        assert '<h2>Archive</h2>' not in html and 'class="days"' not in html


class TestSiteIdentity:
    def test_write_emits_favicon(self, monkeypatch, tmp_path):
        site = tmp_path / "site"
        data = site / "data"
        data.mkdir(parents=True)
        saved = saved_edition("2026-10-11", [story("M", ["models"], ["a1"])])
        (data / "2026-10-11-0630.json").write_text(json.dumps(saved), encoding="utf-8")
        monkeypatch.setattr(config, "SITE", site)
        pages.write("2026-10-11")
        favicon = site / "favicon.svg"
        assert favicon.exists()
        assert favicon.read_text(encoding="utf-8").startswith("<svg")


class TestTagMarker:
    def test_agent_tagged_stories_carry_no_fallback_marker(self):
        # The routine agent is the normal tagger; the marker is for real fallbacks.
        assert render.tag_list(story("A", ["models"], ["a1"])) == "`models`"

    def test_jev_tagged_stories_carry_no_marker(self):
        s = story("A", ["models"], ["a1"]) | {"tagged_by": "jev"}
        assert render.tag_list(s) == "`models`"

    def test_unknown_tagger_still_marks_fallback(self):
        s = story("A", ["models"], ["a1"]) | {"tagged_by": "something-else"}
        assert "tagged by fallback" in render.tag_list(s)

    def test_agent_tagged_story_page_has_no_fallback_word(self):
        saved = saved_edition("2026-10-11", [story("A", ["models"], ["a1", "a2"])],
                              edition="11:30")
        html = pages.story_page(saved["stories"][0], "2026-10-11-1130-1", saved)
        assert "fallback" not in html


class TestTagChips:
    def test_story_page_chips_carry_emoji_and_class(self):
        saved = saved_edition("2026-10-11", [story("A", ["models", "open-source"], ["a1"])])
        html = pages.story_page(saved["stories"][0], "2026-10-11-0630-1", saved)
        assert 'class="tag tag-models"' in html
        assert '<span aria-hidden="true">🧠</span> models' in html
        assert 'class="tag tag-open-source"' in html
        assert '<span aria-hidden="true">🔓</span> open-source' in html

    def test_story_page_unknown_tag_still_renders(self):
        saved = saved_edition("2026-10-11", [story("A", ["nope"], ["a1"])])
        html = pages.story_page(saved["stories"][0], "2026-10-11-0630-1", saved)
        assert 'class="tag tag-nope"' in html and "nope" in html
        assert "aria-hidden" not in html  # No emoji for an unknown Tag.


class TestHealth:
    SOURCES = [{"id": "verge", "name": "Verge"}, {"id": "hn", "name": "HN"},
               {"id": "techcrunch", "name": "TechCrunch"}]

    def report(self, saved, votes=None, today="2026-10-08"):
        return {r["id"]: r for r in health.rows(saved, votes or {}, self.SOURCES, today)}

    def test_counts_items(self):
        saved = {"2026-10-08-0630": saved_edition("2026-10-08", [
            story("P", ["models"], ["a1", "a2"]), story("M", ["industry"], ["f1"])])}
        rows = self.report(saved)
        assert rows["verge"]["items7"] == 2
        assert rows["techcrunch"]["items30"] == 1

    def test_votes_count_for_every_source_behind_a_story(self):
        saved = {"2026-10-08-0630": saved_edition("2026-10-08", [
            story("P", ["models"], ["a1", "a2"])])}
        rows = self.report(saved, {"2026-10-08-0630-1": {"up": 2, "down": 1}})
        assert (rows["verge"]["up"], rows["verge"]["down"]) == (2, 1)
        assert (rows["techcrunch"]["up"], rows["techcrunch"]["down"]) == (2, 1)
        assert rows["hn"]["up"] == 0

    def test_silent_flag_needs_a_week_of_history(self):
        recent = {"a": saved_edition("2026-10-06", [story("P", ["models"], ["a1"])])}
        assert self.report(recent)["hn"]["flags"] == []
        older = recent | {"b": saved_edition("2026-10-01", [])}
        assert self.report(older)["hn"]["flags"] == ["no Items in 7 days"]

    def test_failing_days_and_disliked_flags(self):
        saved = {f"d{d}": saved_edition(f"2026-10-0{d}", [story("P", ["models"], ["a3"])],
                                        failed=["verge"]) for d in (6, 7, 8)}
        votes = {"2026-10-07-0630-1": {"up": 1, "down": 3}}
        rows = self.report(saved, votes)
        assert "failed on 3 of the last 7 days" in rows["verge"]["flags"]
        assert rows["hn"]["flags"] == ["more 👎 than 👍"]
        # A second failed Edition on the same day doesn't count as another day.
        saved["x"] = saved_edition("2026-10-08", [], failed=["hn"], edition="11:30")
        saved["y"] = saved_edition("2026-10-08", [], failed=["hn"], edition="16:30")
        assert self.report(saved, votes)["hn"]["failed7"] == 1


class TestEditions:
    TZ = timezone(timedelta(hours=8))
    TIMES = ["06:30", "11:30", "16:30", "21:30"]

    @pytest.mark.parametrize("hhmm, expected", [
        ("06:34", ("2026-09-30", "06:30")),   # A routine that starts a few minutes late.
        ("06:20", ("2026-09-30", "06:30")),   # Or a few minutes early.
        ("11:29", ("2026-09-30", "11:30")),
        ("14:00", ("2026-09-30", "11:30")),   # A manual Run now between Editions.
        ("23:59", ("2026-09-30", "21:30")),
        ("03:00", ("2026-09-29", "21:30")),   # After midnight: yesterday's last Edition.
    ])
    def test_run_time_picks_its_edition(self, hhmm, expected):
        hours, minutes = map(int, hhmm.split(":"))
        now = datetime(2026, 9, 30, hours, minutes, tzinfo=self.TZ)
        assert config.current_edition(now, self.TIMES) == expected

    def test_digest_key(self):
        assert config.digest_key("2026-09-30", "11:30") == "2026-09-30-1130"


class TestRunChecks:
    FAILED = {"source": "x", "name": "X", "error": "403 Forbidden"}

    def test_all_sources_failing_fails_the_run(self):
        with pytest.raises(RunFailed, match="Every Source failed"):
            check_fetch({"sources_failed": [self.FAILED] * 3, "items": []}, 3)

    def test_some_sources_failing_still_publishes(self):
        check_fetch({"sources_failed": [self.FAILED], "items": []}, 3)

    def test_missing_telegram_env_names_the_variables(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        monkeypatch.setenv("TELEGRAM_CHAT_ID", "-100")
        with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN not set"):
            telegram.check_env()


class FakePage:
    def __init__(self, html):
        self.text = html

    def raise_for_status(self):
        pass


class FakeClient:
    def __init__(self, html):
        self.html = html

    def get(self, url, params=None):
        return FakePage(self.html)


class TestPageSource:
    SOURCE = {"id": "lab", "name": "Lab", "url": "https://lab.example/news",
              "link_pattern": 'href="(/news/[a-z-]+)"', "base_url": "https://lab.example"}
    WIDER = SOURCE | {"link_pattern": 'href="(/news/[a-z-]+|/model-[a-z0-9-]+)"'}
    PAGE = '<a href="/news/old-post"></a><a href="/model-one"></a>'

    def fetch(self, source, html, state):
        return list(fetch.fetch_page(FakeClient(html), source, None, state))

    def test_first_fetch_baselines_without_emitting(self):
        state = {"seen": {}, "baselined": []}
        assert self.fetch(self.SOURCE, self.PAGE, state) == []
        assert state["seen"]["lab"] == ["lab:https://lab.example/news/old-post"]

    def test_new_links_after_baseline_are_items(self):
        state = {"seen": {}, "baselined": []}
        self.fetch(self.SOURCE, self.PAGE, state)
        found = self.fetch(self.SOURCE, self.PAGE + '<a href="/news/new-post"></a>', state)
        assert "lab:https://lab.example/news/new-post" in [i["id"] for i in found]

    def test_changing_the_pattern_rebaselines_instead_of_flooding(self):
        state = {"seen": {"lab": ["lab:https://lab.example/news/old-post"]}, "baselined": ["lab"]}
        assert self.fetch(self.WIDER, self.PAGE, state) == []
        assert "lab:https://lab.example/model-one" in state["seen"]["lab"]
        assert state["baselined"] == [fetch.baseline_key(self.WIDER)]
        assert len(state["seen"]["lab"]) == 2  # No duplicates.


class TestFeeds:
    def site(self, monkeypatch, tmp_path, editions):
        """A tmp SITE with saved Editions under data/; returns its feeds directory."""
        site = tmp_path / "site"
        data = site / "data"
        data.mkdir(parents=True)
        for day, stories in editions.items():
            saved = saved_edition(day, stories, edition="11:30")
            (data / f"{day}-1130.json").write_text(json.dumps(saved), encoding="utf-8")
        monkeypatch.setattr(config, "SITE", site)
        return site / "feeds"

    @staticmethod
    def titles(root):
        return [t.text for t in root.iter("title")][1:]  # Skip the channel title.

    def test_a_story_appears_under_every_tag_it_carries(self, monkeypatch, tmp_path):
        feeds_dir = self.site(monkeypatch, tmp_path, {
            "2026-10-11": [story("M1", ["models", "research"], ["a1"]),
                           story("M2", ["models", "research"], ["a2"]),
                           story("S1", ["safety"], ["a3"])]})
        feeds.write_all()
        assert self.titles(ET.parse(feeds_dir / "models.xml").getroot()) == ["M1", "M2"]
        assert self.titles(ET.parse(feeds_dir / "research.xml").getroot()) == ["M1", "M2"]
        assert self.titles(ET.parse(feeds_dir / "safety.xml").getroot()) == ["S1"]

    def test_special_characters_round_trip(self, monkeypatch, tmp_path):
        feeds_dir = self.site(monkeypatch, tmp_path, {
            "2026-10-11": [story("A & B <x>", ["models"], ["a1"])
                           | {"summary": "Tom & Jerry <tag> & more."}]})
        feeds.write_all()
        item = ET.parse(feeds_dir / "models.xml").getroot().find(".//item")
        assert item.find("title").text == "A & B <x>"
        assert "Tom & Jerry <tag> & more." in item.find("description").text

    def test_items_are_newest_first(self, monkeypatch, tmp_path):
        # ITEMS stamps: b1 at 05:00, a1 at 01:00.
        feeds_dir = self.site(monkeypatch, tmp_path, {
            "2026-10-11": [story("Old", ["models"], ["a1"]), story("New", ["models"], ["b1"])]})
        feeds.write_all()
        assert self.titles(ET.parse(feeds_dir / "models.xml").getroot()) == ["New", "Old"]

    def test_every_tag_gets_a_feed_even_with_zero_items(self, monkeypatch, tmp_path):
        feeds_dir = self.site(monkeypatch, tmp_path,
                              {"2026-10-11": [story("M", ["models"], ["a1"])]})
        feeds.write_all()
        for tag in config.tags():
            root = ET.parse(feeds_dir / f"{tag}.xml").getroot()  # Raises if malformed.
            assert root.find("channel/lastBuildDate") is not None
        assert self.titles(ET.parse(feeds_dir / "models.xml").getroot()) == ["M"]

    def test_write_all_emits_a_feed_index(self, monkeypatch, tmp_path):
        feeds_dir = self.site(monkeypatch, tmp_path,
                              {"2026-10-11": [story("M", ["models"], ["a1"])]})
        feeds.write_all()
        html = (feeds_dir / "index.html").read_text(encoding="utf-8")
        assert html.startswith("<!doctype html")  # Site styling, via pages.page.
        for tag in config.tags():
            assert f'<a href="{tag}.xml">' in html


class TestSearch:
    def site(self, monkeypatch, tmp_path, editions):
        """A tmp SITE with saved Editions under data/; returns its search directory."""
        site = tmp_path / "site"
        data = site / "data"
        data.mkdir(parents=True)
        for day, stories in editions.items():
            saved = saved_edition(day, stories, edition="11:30")
            (data / f"{day}-1130.json").write_text(json.dumps(saved), encoding="utf-8")
        monkeypatch.setattr(config, "SITE", site)
        return site / "search"

    def test_build_index_shape_and_links(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path, {"2026-10-11": [story("M", ["models"], ["a1"])]})
        records = search.build_index()
        assert len(records) == 1
        record = records[0]
        assert set(record) == {"sid", "date", "slot", "title", "summary", "tags", "url"}
        assert record["sid"] == "2026-10-11-1130-1"
        assert record["url"] == pages.story_url(record["sid"])
        assert record["date"] == "2026-10-11" and record["slot"] == "1130"
        assert record["title"] == "M" and record["tags"] == ["models"]

    def test_records_survive_json_round_trip(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path,
                  {"2026-10-11": [story('A "quoted" & <b>', ["models"], ["a1"])]})
        records = search.build_index()
        assert json.loads(json.dumps(records)) == records

    def test_search_page_has_an_input_and_the_inline_filter(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path, {"2026-10-11": [story("M", ["models"], ["a1"])]})
        html = search.search_page(search.build_index())
        assert 'id="q"' in html
        assert "<script>" in html
        assert "setTimeout" in html  # Debounced.
        assert "slice(0, 50)" in html  # Capped.

    def test_write_lands_index_json_and_page(self, monkeypatch, tmp_path):
        search_dir = self.site(monkeypatch, tmp_path,
                               {"2026-10-11": [story("M", ["models"], ["a1"])]})
        search.write(search.build_index())
        records = json.loads((search_dir / "index.json").read_text(encoding="utf-8"))
        assert records[0]["sid"] == "2026-10-11-1130-1"
        assert (search_dir / "index.html").exists()

    def test_search_input_has_accessible_label(self, monkeypatch, tmp_path):
        self.site(monkeypatch, tmp_path, {"2026-10-11": [story("M", ["models"], ["a1"])]})
        html = search.search_page(search.build_index())
        assert 'aria-label="Search the digest"' in html


class TestWeeklyStats:
    NOW = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)

    def test_weekly_text_summarises_the_window(self):
        editions = [saved_edition(day, [story(f"S on {day}", ["models"], ["a1"])], edition="06:30")
                    for day in ("2026-12-27", "2027-01-01")]
        text = stats.weekly_text(editions, {"votes": {"s1": {"up": 3, "down": 1}}},
                                 ["06:30"], self.NOW)
        assert "2 of 7 scheduled" in text  # 7 days x one slot per day
        assert "2 Items in 2 Stories" in text
        assert "Lowest Source uptime" in text
        assert "Page votes: 3 👍 / 1 👎" in text
        assert len(text.splitlines()) <= 8

    def test_zero_editions_degrades_to_one_honest_line(self):
        assert stats.weekly_text([], {}, ["06:30"], self.NOW) == \
            "No Editions published in the last 7 days."
        # Editions exist, but none inside the 7-day window.
        old = [saved_edition("2026-09-01", [story("X", ["models"], ["a1"])])]
        assert stats.weekly_text(old, {}, ["06:30"], self.NOW) == \
            "No Editions published in the last 7 days."

    def test_weekly_send_carries_the_digest(self, monkeypatch, tmp_path):
        site_dir = tmp_path / "site"
        (site_dir / "data").mkdir(parents=True)
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        monkeypatch.setattr(config, "SITE", site_dir)
        monkeypatch.setattr(config, "STATE", state_dir)
        monkeypatch.setattr(config, "SEEN_FILE", state_dir / "seen.json")

        edition = run.Edition()  # The real current Edition, from the real clock.
        edition.data.parent.mkdir(parents=True, exist_ok=True)
        edition.data.write_text(json.dumps(saved_edition(
            edition.date, [story("Weekly test", ["models"], ["a1"])], edition=edition.time)),
            encoding="utf-8")

        monkeypatch.setattr(run.Edition, "is_first_of_week", lambda self: True)
        monkeypatch.setattr(health, "write", lambda state: [])
        monkeypatch.setattr(health, "url", lambda: "https://example.com/health/")
        edition_messages, weekly = [], []
        monkeypatch.setattr(telegram, "send_all",
                            lambda messages: edition_messages.extend(messages))
        monkeypatch.setattr(telegram, "send", lambda text, silent=False: weekly.append(text))
        today = config.now().date().isoformat()  # Inside any week's window.
        monkeypatch.setattr(stats, "load_editions",
                            lambda: [saved_edition(today, [story("S", ["models"], ["a1"])])])

        run.send(edition)

        assert len(edition_messages) == 1  # The Edition itself still goes out.
        assert len(weekly) == 1  # Health message and digest fit one message today.
        assert "Weekly Source health" in weekly[0]
        assert "Last 7 days" in weekly[0]
        assert len(weekly[0]) <= telegram.LIMIT
