"""Render the market comparison and company updates page."""

from datetime import date
from html import escape
import re


# Set this to the URL of a public X List containing official carrier accounts.
CORPORATE_X_LIST = ""

SECURITIES = (
    ("UPS", "UPS", "NYSE", "United Parcel Service", "https://www.tradingview.com/symbols/NYSE-UPS/"),
    ("FDX", "FedEx", "NYSE", "FedEx Corporation", "https://investors.fedex.com/stock-information/stock-quote-and-chart/default.aspx"),
    ("CPCAY", "Cathay Pacific ADR", "OTC", "Cathay Pacific’s U.S. ADR", "https://www.otcmarkets.com/stock/CPCAY/quote"),
)

COMPANIES = (
    ("UPS", "UPS", "https://about.ups.com/us/en/newsroom.html"),
    ("FedEx", "FedEx", "https://newsroom.fedex.com/"),
    ("Atlas Air", "AtlasAirWW", "https://www.atlasairworldwide.com/newsroom/press-releases/"),
    ("Cathay Cargo", "cathaypacific", "https://www.cathaycargo.com/en-us/news.html"),
)

SELECTED_RELEASES = (
    ("2026-12-03", "FedEx", "FedEx explains how its teams prepare for winter weather disruptions",
     "https://newsroom.fedex.com/newsroom/europe-english/fedex-prepares-for-the-holiday-peak-ai-and-meteorologists-help-anticipate-disruption"),
    ("2026-11-24", "Cathay Cargo", "Cathay Cargo and DSV sign three-year sustainable aviation fuel deal",
     "https://www.cathaycargo.com/en-us/news/20261124-1.html"),
    ("2026-11-21", "Atlas Air", "Atlas’s Martin Drew discusses widebody freighters and the 2027 outlook",
     "https://www.atlasairworldwide.com/2026/11/martin-drew-in-the-news-stat-times/"),
    ("2026-11-17", "UPS", "UPS agrees to acquire Australia and New Zealand healthcare logistics provider Smartways",
     "https://about.ups.com/us/en/newsroom/press-releases/our-strategy/ups-announces-agreement-to-acquire-smartways-logistics.html"),
)


def corporate_list_url():
    """Accept canonical public X List URLs and normalize the domain."""
    match = re.fullmatch(
        r"https://(?:www\.)?(?:x\.com|twitter\.com)/i/lists/([0-9]+)/?(?:\?[^\s]*)?",
        CORPORATE_X_LIST.strip(),
    )
    if CORPORATE_X_LIST.strip() and not match:
        raise ValueError("CORPORATE_X_LIST must be an HTTPS X List URL ending in /i/lists/<id>.")
    return f"https://x.com/i/lists/{match[1]}" if match else ""


def markets_page():
    list_url = corporate_list_url()
    list_option = (
        f'<option value="{escape(list_url, quote=True)}">Corporate X list</option>'
        if list_url else ""
    )
    quotes = "\n".join(
        f'<li data-security="{exchange}:{ticker}" data-name="{escape(name, quote=True)}">'
        f'<a href="{escape(url, quote=True)}"><strong>{ticker}</strong> '
        f'<span class="market-exchange">{exchange}</span><span class="market-issuer">{issuer}</span></a></li>'
        for ticker, name, exchange, issuer, url in SECURITIES
    )
    choices = "\n".join(
        f'<option value="https://x.com/{handle}">{name if name != "Cathay Cargo" else "Cathay Pacific"}</option>'
        for name, handle, _ in COMPANIES
    )
    sources = "\n".join(
        f'<li><span class="market-company">{name}</span><span class="market-source-links">'
        f'<a href="https://x.com/{handle}">@{handle}</a>'
        f'<a href="{escape(newsroom, quote=True)}" aria-label="{name} newsroom">Newsroom</a>'
        f'</span></li>'
        for name, handle, newsroom in COMPANIES
    )
    releases = "\n".join(
        '<li><div class="market-release-meta">'
        f'<time datetime="{published}">{date.fromisoformat(published).strftime("%b %d, %Y").replace(" 0", " ")}</time>'
        f'<span>{issuer}</span></div><a href="{escape(url, quote=True)}">{escape(headline)}</a></li>'
        for published, issuer, headline, url in SELECTED_RELEASES
    )
    return f'''
<link rel="stylesheet" href="assets/markets.css">
<script src="assets/markets.js" defer></script>
<div class="markets-page">
  <header class="market-page-heading">
    <h1>Markets &amp; corporate posts</h1>
  </header>

  <section class="market-section" aria-labelledby="market-quotes-heading">
    <div class="market-section-heading">
      <h2 id="market-quotes-heading">Stock quotes</h2>
      <p>Delayed quotes in U.S. dollars.</p>
    </div>
    <div class="market-quotes" id="market-quotes" hidden></div>
    <ul class="market-security-list" aria-label="Quote sources">{quotes}</ul>
    <p class="market-note">Cathay’s quote tracks the <a href="https://www.cathaypacific.com/cx/en_US/investor-relations/stock-information.html">parent company’s U.S. ADR</a>.
      <a href="https://ir.apollo.com/news-events/press-releases/detail/435/investor-group-led-by-apollo-together-with-j-f-lehman">Atlas Air Worldwide went private in 2023</a>.</p>
  </section>

  <section class="market-section" aria-labelledby="market-chart-heading">
    <div class="market-section-heading">
      <div>
        <h2 id="market-chart-heading">Relative share-price movement</h2>
        <p>Percentage change over the selected period.</p>
      </div>
      <label class="market-select" id="market-pair-control" hidden>
        Compare
        <select id="market-pair">
          <option value="NYSE:UPS,NYSE:FDX">UPS and FedEx</option>
          <option value="NYSE:UPS,OTC:CPCAY">UPS and Cathay Pacific ADR</option>
          <option value="NYSE:FDX,OTC:CPCAY">FedEx and Cathay Pacific ADR</option>
        </select>
      </label>
    </div>
    <div class="market-chart" id="market-chart" hidden></div>
    <p class="market-note" id="market-chart-status" role="status" hidden></p>
    <noscript><p class="market-note">Enable JavaScript to see the comparison chart. The quote links above open each company’s market data.</p></noscript>
  </section>

  <section class="market-section" aria-labelledby="corporate-posts-heading">
    <div class="market-section-heading">
      <h2 id="corporate-posts-heading">Corporate posts</h2>
      <form class="market-x-form" id="market-x-form" hidden>
        <label class="market-select" for="market-x-source">X timeline
          <select id="market-x-source">{list_option}{choices}</select>
        </label>
        <button type="submit">Load posts</button>
      </form>
    </div>
    <div class="market-x-feed" id="market-x-feed" hidden></div>
    <p class="market-note" id="market-x-status" role="status" hidden></p>
    <ul class="market-source-list" aria-label="Official company channels">{sources}</ul>
    <h3 class="market-release-heading">From the newsrooms</h3>
    <ul class="market-release-list">{releases}</ul>
  </section>
</div>
'''.strip()
