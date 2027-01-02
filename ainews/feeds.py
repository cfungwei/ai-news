"""feeds: one RSS 2.0 feed per Tag, rewritten from every saved Edition on each render.

Readers who live in feed readers subscribe to models, research, tools, ... without
platforms of their own: GitHub Pages serves whatever a publish commits to the
`digests` branch, so feeds/<tag>.xml is live the moment an Edition lands. A Story
appears under every Tag it carries; items are newest first.
"""

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime

from ainews import config


def _newest(story):
    """The Story's newest Item publish stamp, parsed, or None."""
    stamps = [i["published"] for i in story.get("items", []) if i["published"]]
    return datetime.fromisoformat(max(stamps)) if stamps else None


def _description(story):
    """Summary first, then where it came from. ElementTree escapes it all."""
    lines = [story["summary"]]
    lines += [f"{i['source_name']}: {i['url']}" for i in story.get("items", [])]
    return "\n".join(lines)


def _feed(tag, entries, site_url):
    """One RSS 2.0 document. entries: (datetime|None, story-url, Story), newest first."""
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = f"ai-news — {tag}"
    ET.SubElement(channel, "link").text = site_url.rstrip("/") + "/"
    ET.SubElement(channel, "description").text = f"AI news, tagged {tag}, published 4× daily."
    ET.SubElement(channel, "language").text = "en"
    if entries:
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(entries[0][0])
    else:
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))
    for dt, url, story in entries:
        node = ET.SubElement(channel, "item")
        ET.SubElement(node, "title").text = story["title"]
        ET.SubElement(node, "link").text = url
        if dt is not None:
            ET.SubElement(node, "pubDate").text = format_datetime(dt)
        ET.SubElement(node, "guid", {"isPermaLink": "true"}).text = url
        ET.SubElement(node, "description").text = _description(story)
    return root


def write_all():
    """Rewrite every Tag's feed from all saved Editions under build/site/data.

    pages.write calls this after the day's pages land: feeds accumulate across
    days, so one full rewrite keeps every feed consistent with the site that was
    just rendered. Tags with no Stories still get an (empty, valid) feed.
    """
    # pages imports this module at top level; defer ours to avoid the cycle.
    from ainews import pages

    site_url = config.settings()["site_url"]
    per_tag = {}
    skipped = 0
    for date in pages.all_dates():
        for saved in pages.day_editions(date):
            for index, story in enumerate(saved["stories"]):
                if not story["tags"]:
                    skipped += 1  # validate() should prevent this; stay defensive.
                    continue
                dt, url = _newest(story), pages.story_url(pages.story_id(saved, index))
                for tag in story["tags"]:
                    per_tag.setdefault(tag, []).append((dt, url, story))

    out = config.SITE / "feeds"
    out.mkdir(parents=True, exist_ok=True)
    tags = sorted(set(config.tags()) | set(per_tag))
    for tag in tags:
        entries = sorted(per_tag.get(tag, []),
                         key=lambda e: e[0] or datetime(1, 1, 1, tzinfo=timezone.utc),
                         reverse=True)
        tree = ET.ElementTree(_feed(tag, entries, site_url))
        ET.indent(tree, space="  ")
        tree.write(out / f"{tag}.xml", encoding="utf-8", xml_declaration=True)
    items = "".join(f'<li><a href="{t}.xml">ai-news — {t}</a></li>' for t in tags)
    body = ("<p>One RSS feed per Tag — a Story appears under every Tag it "
            "carries.</p>" f'<ul class="stories">{items}</ul>')
    (out / "index.html").write_text(pages.page("AI Digest feeds", body, root="../"),
                                    encoding="utf-8")
    print(f"feeds: {len(tags)} Tag feeds written, {skipped} untagged Stories skipped")
