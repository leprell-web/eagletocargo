"""Generate short links for specific posts shared off-site."""

from html import escape
import re
from urllib.parse import quote, urlencode


SHORT_LINKS = {
    "brown/index.html": "../rumors/ups-next-widebody-freighter.html?" + urlencode({
        "utm_source": "x",
        "utm_medium": "social",
        "utm_campaign": "eagletocargo",
        "utm_content": "next-in-brown",
    }),
    "acars/index.html": "../rumors/can-a-crew-trust-the-clearance.html?" + urlencode({
        "utm_source": "x",
        "utm_medium": "social",
        "utm_campaign": "eagletocargo",
        "utm_content": "acars-cartoon",
    }),
    "peak/index.html": "../stories/holiday-peak.html?" + urlencode({
        "utm_source": "x",
        "utm_medium": "social",
        "utm_campaign": "eagletocargo",
        "utm_content": "peak-reply",
    }),
}


def short_links_for(news):
    links = SHORT_LINKS.copy()
    for story in news:
        alias = story.get("x_short_link")
        if alias is None:
            continue
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", alias):
            raise ValueError(f"Invalid X short link: {alias}")
        path = f"{alias}/index.html"
        if path in links:
            raise ValueError(f"Duplicate short link: {alias}")
        tracking = urlencode({"utm_source": "x", "utm_medium": "social",
                              "utm_campaign": "eagletocargo", "utm_content": story["slug"]})
        links[path] = f"../stories/{quote(story['slug'], safe='')}.html?{tracking}"
    return links


def write_short_links(out, news):
    for path, target in short_links_for(news).items():
        href = escape(target, quote=True)
        file = out / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f'''<!doctype html>
<html lang="en-US">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="robots" content="noindex,follow">
  <meta http-equiv="refresh" content="0; url={href}">
  <title>Continue to EagletoCargo</title>
</head>
<body>
  <main><h1>Continue to EagletoCargo</h1><p><a href="{href}">Read the full article</a></p></main>
</body>
</html>
''', encoding="utf-8")
