"""The GitHub Pages site.

    /                        index of days
    /YYYY/MM/DD/             the day's Editions, newest first, Stories grouped by primary Tag
    /YYYY/MM/DD/HHMM-N/      one Story: 👍/👎 at the top, then Summary, detail and Sources
    /health/                 Source health (see health.py)

Votes are stored by the Cloudflare Worker in worker/ (docs/adr/0002).
"""

import json
import re
from html import escape

from ainews import config, feeds, search
from ainews.render import (
    EMOJI,
    coverage_note,
    group_heading,
    groups,
    tagger_marker,
)

STYLE = """
:root { --bg:#fbfaf7; --fg:#1f1d1a; --muted:#6b665e; --line:#e4e0d8; --accent:#9a4d12;
        --tag-bg:#f0ebe2; --card:#ffffff; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#161513; --fg:#ebe7df; --muted:#9d978c; --line:#2e2b27; --accent:#f0a35e;
          --tag-bg:#26231f; --card:#1d1b18; }
  .tag-models { border-color:hsl(20 70% 60%); color:hsl(20 70% 60%); }
  .tag-research { border-color:hsl(262 55% 60%); color:hsl(262 55% 60%); }
  .tag-agents { border-color:hsl(150 55% 60%); color:hsl(150 55% 60%); }
  .tag-tools { border-color:hsl(205 65% 60%); color:hsl(205 65% 60%); }
  .tag-open-source { border-color:hsl(35 75% 60%); color:hsl(35 75% 60%); }
  .tag-products { border-color:hsl(330 55% 60%); color:hsl(330 55% 60%); }
  .tag-industry { border-color:hsl(185 55% 60%); color:hsl(185 55% 60%); }
  .tag-policy { border-color:hsl(0 60% 60%); color:hsl(0 60% 60%); }
  .tag-hardware { border-color:hsl(45 75% 60%); color:hsl(45 75% 60%); }
  .tag-robotics { border-color:hsl(105 50% 60%); color:hsl(105 50% 60%); }
}
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
       font:16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
main { max-width:720px; margin:0 auto; padding:32px 16px 64px; }
a { color:var(--accent); }
header p, .meta, footer, nav { color:var(--muted); font-size:14px; }
h1 { font-size:28px; line-height:1.25; margin:0 0 6px; }
h2 { font-size:20px; border-bottom:2px solid var(--fg); padding-bottom:4px; margin:44px 0 8px; }
h3 { font-size:13px; letter-spacing:.06em; text-transform:uppercase; color:var(--muted);
     margin:22px 0 4px; }
ul.stories { list-style:none; padding:0; margin:0; }
ul.stories li { padding:8px 0; border-bottom:1px solid var(--line); }
ul.stories a { color:var(--fg); text-decoration:none; font-weight:600; }
ul.stories a:hover { color:var(--accent); }
ul.stories .meta { margin-left:6px; font-weight:400; }
.tag { display:inline-block; background:var(--tag-bg); border-radius:4px; padding:0 6px;
       font-size:12px; margin-right:4px; }
.tag-models { border:1px solid hsl(20 70% 38%); color:hsl(20 70% 38%); }
.tag-research { border:1px solid hsl(262 55% 42%); color:hsl(262 55% 42%); }
.tag-agents { border:1px solid hsl(150 55% 32%); color:hsl(150 55% 32%); }
.tag-tools { border:1px solid hsl(205 65% 36%); color:hsl(205 65% 36%); }
.tag-open-source { border:1px solid hsl(35 75% 34%); color:hsl(35 75% 34%); }
.tag-products { border:1px solid hsl(330 55% 42%); color:hsl(330 55% 42%); }
.tag-industry { border:1px solid hsl(185 55% 32%); color:hsl(185 55% 32%); }
.tag-policy { border:1px solid hsl(0 60% 42%); color:hsl(0 60% 42%); }
.tag-hardware { border:1px solid hsl(45 75% 32%); color:hsl(45 75% 32%); }
.tag-robotics { border:1px solid hsl(105 50% 32%); color:hsl(105 50% 32%); }
.tag-other { border:1px solid var(--line); color:var(--muted); }
.summary { font-size:18px; }
.sources { padding-left:20px; font-size:14px; }
.warning { background:var(--card); border:1px solid var(--line); border-radius:6px;
           padding:10px 14px; font-size:14px; }
.votes { display:flex; gap:8px; margin:16px 0 20px; }
.votes button { font:inherit; font-size:16px; padding:6px 14px; border-radius:999px;
                border:1px solid var(--line); background:var(--card); color:var(--fg);
                cursor:pointer; min-width:72px; }
.votes button[aria-pressed="true"] { border-color:var(--accent); outline:1px solid var(--accent); }
.votes button:disabled { opacity:.5; cursor:default; }
ol.days { list-style:none; padding:0; }
ol.days li { padding:10px 0; border-bottom:1px solid var(--line); }
ol.days li a { display:inline-block; padding:8px 0; }
.table { overflow-x:auto; }
table { border-collapse:collapse; width:100%; font-size:14px; }
th, td { text-align:right; padding:8px 6px; border-bottom:1px solid var(--line);
         white-space:nowrap; }
th { color:var(--muted); font-weight:600; font-size:12px; }
th:first-child, td.name { text-align:left; white-space:normal; }
.flag { color:var(--accent); font-size:12px; }
"""

# The light-mode accent (#9a4d12, see --accent above); favicons have no dark mode.
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#9a4d12"/>'
    '<text x="32" y="45" font-family="sans-serif" font-size="30" font-weight="bold"'
    ' text-anchor="middle" fill="#fff">AI</text></svg>'
)

DESCRIPTION = ("AI news digest published four Editions a day: Stories merged "
               "from many Sources, grouped by Tag.")


def page(title, body, root, script=""):
    feed_links = "".join(
        f'<link rel="alternate" type="application/rss+xml" title="AI Digest — {t}" '
        f'href="{root}feeds/{t}.xml">'
        for t in config.tags())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="{root}favicon.svg">
<title>{escape(title)}</title>
<meta name="description" content="{DESCRIPTION}">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{DESCRIPTION}">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{escape(title)}">
<meta name="twitter:description" content="{DESCRIPTION}">
{feed_links}<style>{STYLE}</style></head>
<body><main>{body}
<footer><p><a href="{root}">All Digests</a></p></footer></main>{script}</body></html>
"""


# Story ids and paths

def story_id(saved, index):
    """e.g. 2026-10-11-1130-3: the 3rd Story of the 11:30 Edition on 11 October."""
    return f"{config.digest_key(saved['date'], saved['edition'])}-{index + 1}"


def story_path(sid):
    """2026-10-11-1130-3 -> 2026/10/11/1130-3/"""
    return f"{sid[:10].replace('-', '/')}/{sid[11:]}/"


def story_url(sid):
    return config.settings()["site_url"].rstrip("/") + "/" + story_path(sid)


# Story page

VOTE_SCRIPT = """<script>
(() => {
  const api = %(api)s, story = %(story)s;
  const bar = document.querySelector(".votes");
  if (!api) { bar.hidden = true; return; }
  let voter;
  try {
    voter = localStorage.getItem("ai-news-voter");
    if (!voter) { voter = crypto.randomUUID(); localStorage.setItem("ai-news-voter", voter); }
  } catch (e) { voter = crypto.randomUUID(); }
  const up = document.getElementById("up"), down = document.getElementById("down");
  let mine = 0;
  function show(c) {
    mine = c.mine;
    up.querySelector("span").textContent = c.up;
    down.querySelector("span").textContent = c.down;
    up.setAttribute("aria-pressed", mine === 1);
    down.setAttribute("aria-pressed", mine === -1);
    up.disabled = down.disabled = false;
  }
  async function call(path, options) {
    try { const r = await fetch(api + path, options); if (r.ok) show(await r.json()); }
    catch (e) { /* Votes are optional; the page works without them. */ }
  }
  function vote(v) {
    up.disabled = down.disabled = true;
    call("/vote", { method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ story, voter, vote: mine === v ? 0 : v }) });
  }
  up.onclick = () => vote(1);
  down.onclick = () => vote(-1);
  call("/votes?story=" + encodeURIComponent(story) + "&voter=" + encodeURIComponent(voter));
})();
</script>"""


def tag_chip(tag):
    emoji = EMOJI.get(tag, "")
    inner = f'<span aria-hidden="true">{emoji}</span> {escape(tag)}' if emoji else escape(tag)
    return f'<span class="tag tag-{escape(tag)}">{inner}</span>'


def story_page(story, sid, saved, prev_sid=None, next_sid=None):
    tags = "".join(tag_chip(t) for t in story["tags"])
    fallback = tagger_marker(story)
    sources = "".join(
        (f'<li><a href="{escape(i["url"])}">'
         f'{escape(i["source_name"])}: {escape(i["title"])}</a></li>')
        for i in story["items"])
    # prev is the Story shown above on the day page (newer); next is below (older).
    steps = []
    if prev_sid:
        steps.append(f'<a href="../{prev_sid[11:]}/">← Previous Story</a>')
    if next_sid:
        steps.append(f'<a href="../{next_sid[11:]}/">Next Story →</a>')
    nav = (f'<nav><a href="../">← AI Digest · {saved["date"]}</a>'
           f' · {saved["edition"]} Edition'
           + (f' · {" · ".join(steps)}' if steps else "") + "</nav>")
    body = f"""{nav}
<div class="votes">
<button id="up" aria-label="Thumbs up" disabled>👍 <span>–</span></button>
<button id="down" aria-label="Thumbs down" disabled>👎 <span>–</span></button>
</div>
<h1>{escape(story['title'])}</h1>
<p class="meta">{tags}{fallback} · {coverage_note(story)}</p>
<p class="summary">{escape(story['summary'])}</p>
<p>{escape(story['more'])}</p>
<h3>Sources</h3>
<ul class="sources">{sources}</ul>"""
    script = VOTE_SCRIPT % {"api": json.dumps(config.settings().get("votes_url") or ""),
                            "story": json.dumps(sid)}
    return page(story["title"], body, root="../../../../", script=script)


# Day page and index

def edition_section(saved, tag_order):
    stories = saved["stories"]
    # Story object -> its place in the Edition. Identity, not equality: two
    # byte-identical Stories must not both resolve to the first match. Safe
    # because `stories` keeps every object alive for the whole function.
    position = {id(s): n for n, s in enumerate(stories)}
    count = f"{len(stories)} Stories" if stories else "Nothing new"
    parts = [f"<section><h2>{saved['edition']} Edition · {count}</h2>"]
    for tag, group in groups(stories, tag_order):
        parts.append(f"<h3>{group_heading(tag)}</h3><ul class=\"stories\">")
        for story in group:
            sid = story_id(saved, position[id(story)])
            parts.append(f'<li><a href="{sid[11:]}/">{escape(story["title"])}</a>'
                         f'<span class="meta">{coverage_note(story)}</span></li>')
        parts.append("</ul>")
    return "\n".join(parts) + "</section>"


def day_page(date, editions, tag_order):
    total = sum(len(e["stories"]) for e in editions)
    head = (f"<header><h1>AI Digest · {date}</h1>"
            f"<p>{len(editions)} Edition{'s' if len(editions) != 1 else ''} · "
            f"{total} Stories</p></header>")
    # One warning per day, not per Edition: the same Source failing in every
    # Edition used to repeat its name down the page.
    seen = []
    for e in editions:
        for f in e["failed"]:
            if f["name"] not in seen:
                seen.append(f["name"])
    warning = (f'<p class="warning">⚠️ Unavailable today: {escape(", ".join(seen))}. '
               f'Their news will appear in a later Edition.</p>') if seen else ""
    body = head + (("\n" + warning) if warning else "") + "\n".join(
        edition_section(e, tag_order) for e in editions)
    return page(f"AI Digest · {date}", body, root="../../../")


MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]


def latest_preview(date, limit=12):
    """Titles of the newest day's Stories, newest Edition first."""
    parts, shown = [], 0
    for saved in day_editions(date):
        stories = saved["stories"]
        if not stories:
            continue
        rows = []
        for index, story in enumerate(stories):
            if shown >= limit:
                break
            sid = story_id(saved, index)
            rows.append(f'<li><a href="{story_path(sid)}">{escape(story["title"])}</a>'
                        f'<span class="meta">{coverage_note(story)}</span></li>')
            shown += 1
        if rows:
            parts.append(f"<h3>{saved['edition']} Edition · {len(stories)} Stories</h3>"
                         f'<ul class="stories">{"".join(rows)}</ul>')
        if shown >= limit:
            break
    return "".join(parts)


def archive_html(dates):
    parts = []
    for ym in dict.fromkeys(d[:7] for d in dates):  # order-preserving, newest first
        label = f"{MONTHS[int(ym[5:7]) - 1]} {ym[:4]}"
        items = "".join(f'<li><a href="{d.replace("-", "/")}/">{d}</a></li>'
                        for d in dates if d.startswith(ym))
        parts.append(f'<h3>{label}</h3><ol class="days">{items}</ol>')
    return "".join(parts)


def index_page(dates):
    preview = latest_preview(dates[0]) if dates else ""
    latest = f"<h2>Latest Stories</h2>{preview}" if preview else ""
    archive = f"<h2>Archive</h2>{archive_html(dates)}" if dates else ""
    body = (f"<header><h1>AI Digest</h1><p>What's new in AI, four Editions a day. "
            f'<a href="health/">Source health</a> · <a href="search/">Search</a>'
            f' · <a href="feeds/index.html">Feeds</a></p></header>'
            f'{latest}{archive}')
    return page("AI Digest", body, root="./")


def day_editions(date):
    saved = [json.loads(p.read_text(encoding="utf-8"))
             for p in (config.SITE / "data").glob(f"{date}-*.json")]
    return sorted(saved, key=lambda e: e["edition"], reverse=True)


def all_dates():
    return sorted({p.stem[:10] for p in (config.SITE / "data").glob("*.json")
                   if re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{4}", p.stem)}, reverse=True)


def write(date):
    """Rebuild the day's page and its Story pages, and the index of days.

    Feeds and the search index are rewritten in full afterwards: both
    accumulate across days, so every publish leaves them consistent with
    the site just rendered. (write_all is the rebuild path; the daily
    publish calls write, so both live here — see plan 010's call-graph note.)
    """
    tag_order = list(config.tags())
    editions = day_editions(date)
    day = config.SITE / date.replace("-", "/")
    day.mkdir(parents=True, exist_ok=True)
    (day / "index.html").write_text(day_page(date, editions, tag_order), encoding="utf-8")
    # Display order (newest Edition first, matching the day page) is the
    # prev/next sequence; `next_sid` shadows nothing — the builtin stays free.
    ordered = [(saved, index, story) for saved in editions
               for index, story in enumerate(saved["stories"])]
    sids = [story_id(saved, index) for saved, index, _ in ordered]
    for n, (saved, index, story) in enumerate(ordered):
        sid = sids[n]
        prev_sid = sids[n - 1] if n else None
        next_sid = sids[n + 1] if n + 1 < len(sids) else None
        out = config.SITE / story_path(sid)
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            story_page(story, sid, saved, prev_sid=prev_sid, next_sid=next_sid),
            encoding="utf-8")
    (config.SITE / "index.html").write_text(index_page(all_dates()), encoding="utf-8")
    (config.SITE / ".nojekyll").touch()  # Serve files as-is; don't run Jekyll.
    (config.SITE / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    feeds.write_all()
    search.write(search.build_index())


def write_all():
    for date in all_dates():
        write(date)
