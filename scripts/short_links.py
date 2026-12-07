"""Generate short links for specific posts shared off-site."""

from html import escape
from urllib.parse import urlencode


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


def write_short_links(out):
    for path, target in SHORT_LINKS.items():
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
