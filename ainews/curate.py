"""curate: turn Items into Stories with the Anthropic API, as an alternative to the routine.

The routine agent normally does this step itself (docs/adr/0001). This module runs the same
instructions, the "Curate" part of routine/PROMPT.md, through the Messages API, so curation
can run locally or in CI, and so every call reports its tokens, cost and latency. The eval
(ainews/eval.py) uses it to re-curate frozen Editions whenever the prompt changes.

    python -m ainews.curate                 build/items.json -> build/stories.json
    python -m ainews.curate --model claude-sonnet-5-5

Needs Anthropic credentials (ANTHROPIC_API_KEY, or an `ant auth login` profile).
"""

import argparse
import json
import time
from dataclasses import asdict, dataclass, field

from pydantic import BaseModel

from ainews import config, render

PROMPT_FILE = config.ROOT / "routine" / "PROMPT.md"
CURATE_HEADING = "# Curate"
FIX_ATTEMPTS = 2  # Same as the routine: rewrite invalid Stories at most twice.


class StoryOut(BaseModel):
    title: str
    tags: list[str]
    summary: str
    more: str
    item_ids: list[str]


class StoriesOut(BaseModel):
    stories: list[StoryOut]


@dataclass
class Usage:
    """What one curate call cost, summed over every API request it made."""
    model: str
    requests: int = 0
    input_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    fix_rounds: int = 0
    problems: list[str] = field(default_factory=list)

    def add(self, usage, seconds):
        self.requests += 1
        self.input_tokens += usage.input_tokens
        self.cache_read_tokens += usage.cache_read_input_tokens or 0
        self.cache_write_tokens += usage.cache_creation_input_tokens or 0
        self.output_tokens += usage.output_tokens
        self.seconds += seconds

    @property
    def cost_usd(self):
        price = settings()["prices"].get(self.model)
        if not price:
            return None
        per = 1_000_000
        return (self.input_tokens * price["input"] + self.output_tokens * price["output"]
                + self.cache_read_tokens * price["cache_read"]
                + self.cache_write_tokens * price["input"] * 1.25) / per

    def as_dict(self):
        return asdict(self) | {"cost_usd": self.cost_usd}


class CurateFailed(RuntimeError):
    pass


def settings():
    return config.settings()["curate"]


def instructions(prompt_text=None):
    """The curate instructions from PROMPT.md: everything from "# Curate" on.

    The Run steps above that heading are for the routine agent only.
    """
    text = prompt_text if prompt_text is not None else PROMPT_FILE.read_text(encoding="utf-8")
    start = text.find(CURATE_HEADING)
    if start < 0:
        raise CurateFailed(f"{PROMPT_FILE.name} has no {CURATE_HEADING!r} section")
    return text[start:]


def system_prompt(prompt_text=None):
    tags = "\n".join(f"- {name}: {desc}" for name, desc in config.tags().items())
    return (instructions(prompt_text)
            + "\n\n# config/tags.yaml\n\n" + tags
            + "\n\nReply with the Stories only, in the output schema. Leave out `tagged_by`:"
              " the code sets it.")


def items_message(items):
    """The Items as the model needs them; URLs and ids of other Runs are left out."""
    keep = ("id", "source", "source_name", "title", "published", "excerpt")
    return json.dumps({"items": [{k: i.get(k) for k in keep} for i in items]},
                      ensure_ascii=False, indent=1)


def call(client, model, system, messages, usage):
    started = time.monotonic()
    response = client.messages.parse(
        model=model,
        max_tokens=settings()["max_tokens"],
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=messages,
        output_config={"effort": settings()["effort"]},
        output_format=StoriesOut,
    )
    usage.add(response.usage, time.monotonic() - started)
    if response.stop_reason == "max_tokens":
        raise CurateFailed(f"the reply hit max_tokens ({settings()['max_tokens']})")
    if response.stop_reason == "refusal":
        raise CurateFailed("the model declined to curate these Items")
    return response


def curate(items, prompt_text=None, model=None, client=None):
    """Return (stories, Usage) for a list of Items. Stories pass render.validate."""
    import anthropic  # Only this path needs the SDK; the routine never imports it.

    client = client or anthropic.Anthropic(max_retries=settings()["max_retries"])
    model = model or settings()["model"]
    usage = Usage(model=model)
    if not items:
        return [], usage

    system = system_prompt(prompt_text)
    messages = [{"role": "user", "content": items_message(items)}]
    by_id = {i["id"]: i for i in items}
    for round_ in range(FIX_ATTEMPTS + 1):
        response = call(client, model, system, messages, usage)
        stories = [s.model_dump() | {"tagged_by": "agent"}
                   for s in response.parsed_output.stories]
        try:
            render.validate(by_id, stories)
            return stories, usage
        except render.InvalidStories as error:
            usage.problems.append(str(error))
            if round_ == FIX_ATTEMPTS:
                raise CurateFailed(f"Stories still invalid after {FIX_ATTEMPTS} fixes:\n{error}")
            usage.fix_rounds += 1
            messages += [
                {"role": "assistant", "content": response.content},
                {"role": "user", "content": "render rejected these Stories. Fix these problems"
                                            f" and reply with every Story again:\n{error}"},
            ]
    raise AssertionError("unreachable")


def main():
    config.load_env()
    parser = argparse.ArgumentParser(prog="python -m ainews.curate")
    parser.add_argument("--model", help=f"default: {settings()['model']}")
    args = parser.parse_args()
    items = json.loads(config.ITEMS_FILE.read_text(encoding="utf-8"))["items"]
    stories, usage = curate(items, model=args.model)
    config.STORIES_FILE.write_text(json.dumps({"stories": stories}, indent=1, ensure_ascii=False),
                                   encoding="utf-8")
    cost = "unknown cost" if usage.cost_usd is None else f"${usage.cost_usd:.4f}"
    print(f"{len(items)} Items -> {len(stories)} Stories with {usage.model}: "
          f"{usage.input_tokens + usage.cache_read_tokens} in / {usage.output_tokens} out tokens, "
          f"{cost}, {usage.seconds:.1f}s, {usage.fix_rounds} fix rounds")


if __name__ == "__main__":
    main()
