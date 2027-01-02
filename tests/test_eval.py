from types import SimpleNamespace

import pytest

from ainews import curate
from ainews import eval as ev


def s(ids, tags):
    return {"item_ids": ids, "tags": tags}


class TestScore:
    def test_perfect_prediction_scores_one(self):
        gold = [s(["a", "b"], ["models", "open-source"]), s(["c"], ["policy"])]
        m = ev.score([(gold, gold)], ["models", "open-source", "policy"])
        assert m["merge_f1"] == m["tag_f1"] == m["primary_tag_accuracy"] == 1
        assert m["story_exact_match"] == 1

    def test_missed_merge_hurts_recall_not_precision(self):
        gold = [s(["a", "b", "c"], ["models"])]
        pred = [s(["a", "b"], ["models"]), s(["c"], ["models"])]
        m = ev.score([(gold, pred)], ["models"])
        assert m["merge_precision"] == 1
        assert m["merge_recall"] == pytest.approx(1 / 3)  # 1 of the pairs ab, ac, bc
        assert m["story_exact_match"] == 0

    def test_wrong_merge_hurts_precision(self):
        gold = [s(["a"], ["models"]), s(["b"], ["models"])]
        pred = [s(["a", "b"], ["models"])]
        m = ev.score([(gold, pred)], ["models"])
        assert m["merge_precision"] == 0 and m["merge_recall"] is None
        assert m["merge_f1"] == 0

    def test_no_merges_anywhere_is_undefined_not_zero(self):
        gold = [s(["a"], ["models"])]
        assert ev.score([(gold, gold)], ["models"])["merge_f1"] is None

    def test_tags_are_scored_per_item_with_primary_separately(self):
        gold = [s(["a"], ["models", "open-source"])]
        pred = [s(["a"], ["open-source", "tools"])]
        m = ev.score([(gold, pred)], ["models", "open-source", "tools"])
        assert m["tag_precision"] == 0.5 and m["tag_recall"] == 0.5
        assert m["primary_tag_accuracy"] == 0
        assert m["per_tag"]["models"]["recall"] == 0
        assert m["per_tag"]["open-source"]["f1"] == 1

    def test_pairs_never_cross_editions(self):
        one = [s(["x", "y"], ["models"])]
        m = ev.score([(one, one), (one, one)], ["models"])
        assert m["gold_merge_pairs"] == 2


class TestGate:
    def test_flags_drops_beyond_tolerance_only(self):
        base = {"merge_f1": 0.8, "tag_f1": 0.9, "primary_tag_accuracy": 0.85, "faithful_rate": 0.95}
        now = base | {"merge_f1": 0.78, "tag_f1": 0.8}
        assert ev.gate_failures(now, base) == ["tag_f1: 0.900 -> 0.800"]

    def test_undefined_baseline_metric_is_skipped(self):
        assert ev.gate_failures({"merge_f1": None}, {"merge_f1": None}) == []

    def test_gate_without_a_baseline_warns_and_passes(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(ev, "BASELINE_FILE", tmp_path / "baseline.json")
        monkeypatch.setenv("CI", "1")
        assert ev.cmd_gate(SimpleNamespace(model=None, judge_model=None,
                                           update_baseline=False)) == 0
        assert "warning" in capsys.readouterr().out


ITEMS = [{"id": "a", "source": "x", "source_name": "X", "title": "A",
          "published": "", "excerpt": ""},
         {"id": "b", "source": "y", "source_name": "Y", "title": "B",
          "published": "", "excerpt": ""}]


def reply(stories, stop="end_turn"):
    usage = SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0,
                            cache_creation_input_tokens=0)
    parsed = curate.StoriesOut(stories=[curate.StoryOut(**x) for x in stories])
    return SimpleNamespace(stop_reason=stop, usage=usage, parsed_output=parsed, content=[])


def story(ids, tags=("models",)):
    return {"title": "T", "tags": list(tags), "summary": "S.", "more": "M.", "item_ids": ids}


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return self.replies.pop(0)


class TestCurate:
    def test_system_prompt_is_the_curate_section_plus_tags(self):
        prompt = curate.system_prompt("# The Run\nsteps\n# Curate: x\nrules")
        assert prompt.startswith("# Curate: x") and "steps" not in prompt
        assert "- models:" in prompt

    def test_valid_stories_come_back_tagged_by_agent_with_cost(self):
        client = FakeClient(reply([story(["a", "b"])]))
        stories, usage = curate.curate(ITEMS, "# Curate", model="claude-opus-5-5", client=client)
        assert stories[0]["tagged_by"] == "agent"
        assert usage.requests == 1 and usage.cost_usd == pytest.approx((1000 * 4 + 200 * 20) / 1e6)

    def test_invalid_stories_are_sent_back_with_the_problems(self):
        client = FakeClient(reply([story(["a"])]), reply([story(["a"]), story(["b"])]))
        stories, usage = curate.curate(ITEMS, "# Curate", client=client)
        assert len(stories) == 2 and usage.fix_rounds == 1
        assert "Item b is in no Story" in client.calls[1]["messages"][-1]["content"]

    def test_gives_up_after_two_fixes(self):
        bad = reply([story(["a"], ["crypto"]), story(["b"])])
        with pytest.raises(curate.CurateFailed, match="unknown Tag"):
            curate.curate(ITEMS, "# Curate", client=FakeClient(bad, bad, bad))

    def test_truncated_reply_fails_loudly(self):
        with pytest.raises(curate.CurateFailed, match="max_tokens"):
            curate.curate(ITEMS, "# Curate", client=FakeClient(reply([], stop="max_tokens")))

    def test_no_items_makes_no_call(self):
        client = FakeClient()
        assert curate.curate([], "# Curate", client=client)[0] == [] and not client.calls


class TestLabel:
    def edition(self):
        items = [{"id": x, "source_name": x.upper(), "title": x, "excerpt": ""} for x in "abc"]
        return {"key": "k", "reviewed": False, "items": items,
                "stories": [s(["a"], ["models"]), s(["b"], ["models"]), s(["c", "a2"], ["policy"])]}

    def run(self, edition, *commands):
        answers = iter(commands)
        return ev.label_edition(edition, ask=lambda _: next(answers))

    def test_merge_retag_and_accept(self, capsys):
        e = self.edition()
        e["stories"][2]["item_ids"] = ["c"]
        assert self.run(e, "m 1 2", "t 2 policy,industry", "") == "done"
        assert e["reviewed"] and e["stories"] == [s(["a", "b"], ["models"]),
                                                  s(["c"], ["policy", "industry"])]

    def test_rejects_unknown_tags_and_keeps_going(self, capsys):
        e = self.edition()
        e["stories"][2]["item_ids"] = ["c"]
        assert self.run(e, "t 1 crypto", "skip") == "skip"
        assert e["stories"][0]["tags"] == ["models"] and not e["reviewed"]
        assert "unknown" in capsys.readouterr().out

    def test_split_moves_an_item_into_a_new_story(self, capsys):
        e = self.edition()
        e["items"].append({"id": "a2", "source_name": "A2", "title": "a2", "excerpt": ""})
        assert self.run(e, "s 3 2", "q") == "quit"
        assert e["stories"][2]["item_ids"] == ["c"] and e["stories"][3] == s(["a2"], ["policy"])
