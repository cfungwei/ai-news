"""search: a static index and a client-side search page — no server, no build step.

The whole corpus already lives as saved Edition JSON under build/site/data/, so
the index is one JSON file the search page loads once. Filtering is vanilla JS:
case-insensitive substring match across title+summary+tags, title matches
ranked first, capped at 50 shown, debounced. See docs/adr/0001 (static Pages,
no infrastructure).
"""

import json

from ainews import config

JS = """
const records = __PAYLOAD__;
const input = document.getElementById("q");
const results = document.getElementById("results");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;",
  ">": "&gt;", '"': "&quot;"}[c]));
let timer;
function show(q) {
  const needle = q.trim().toLowerCase();
  if (!needle) { results.innerHTML = ""; return; }
  const hits = [];
  for (const r of records) {
    const hay = (r.title + " " + r.summary + " " + r.tags.join(" ")).toLowerCase();
    if (hay.includes(needle)) hits.push([r.title.toLowerCase().includes(needle) ? 0 : 1, r]);
  }
  hits.sort((a, b) => a[0] - b[0]);
  results.innerHTML = hits.slice(0, 50).map(([, r]) =>
    `<li><a href="${esc(r.url)}">${esc(r.title)}</a> <span class="meta">${
      r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</span>` +
    `<div class="summary">${esc(r.summary)}</div></li>`).join("");
}
input.addEventListener("input", () => {
  clearTimeout(timer); timer = setTimeout(() => show(input.value), 150);
});
"""


def build_index():
    """One record per Story across every saved Edition, newest day first.

    Reads the same saved JSON the pages read; Story ids and URLs come from
    pages.py, not from a copy (deferred import: pages imports this module).
    """
    from ainews import pages

    records = []
    for date in pages.all_dates():
        for saved in pages.day_editions(date):
            for index, story in enumerate(saved["stories"]):
                sid = pages.story_id(saved, index)
                records.append({"sid": sid, "date": saved["date"],
                                "slot": saved["edition"].replace(":", ""),
                                "title": story["title"], "summary": story["summary"],
                                "tags": story["tags"], "url": pages.story_url(sid)})
    return records


def search_page(records):
    """The /search/ page: a box, a results list, and the inline filter.

    Reuses the site's head/style via pages.page so it looks like every other
    page; no new CSS.
    """
    from ainews import pages

    # json.dumps does not escape "/" or U+2028/2029; a JS string literal needs them escaped.
    payload = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    payload = payload.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    body = """<h1>Search</h1>
<p class="meta">Filters the whole archive in your browser — nothing is sent anywhere.</p>
<input id="q" type="search" placeholder="What did the digest say about…"
       autocomplete="off" aria-label="Search the digest"
       style="font:inherit; padding:8px; width:100%">
<ul class="stories" id="results"></ul>"""
    script = "<script>" + JS.replace("__PAYLOAD__", payload) + "</script>"
    return pages.page("AI Digest — Search", body, root="../", script=script)


def write(records):
    """Write search/index.html and search/index.json under the site."""
    out = config.SITE / "search"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    (out / "index.html").write_text(search_page(records), encoding="utf-8")
    print(f"search: index.json with {len(records)} records")


