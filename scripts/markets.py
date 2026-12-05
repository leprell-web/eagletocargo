"""Render the market comparison and company updates page."""

from datetime import date
from html import escape
import json
from pathlib import Path
import re


# Set this to the URL of a public X List containing official carrier accounts.
CORPORATE_X_LIST = ""

SECURITIES = (
    ("UPS", "UPS", "NYSE", "United Parcel Service", "https://www.tradingview.com/symbols/NYSE-UPS/"),
    ("FDX", "FedEx", "NYSE", "FedEx Corporation", "https://investors.fedex.com/stock-information/stock-quote-and-chart/default.aspx"),
    ("CPCAY", "Cathay Pacific ADR", "OTC", "Cathay Pacific Airways ADR", "https://www.tradingview.com/symbols/OTC-CPCAY/"),
    ("DHLGY", "DHL Group ADR", "OTC", "DHL Group ADR", "https://www.tradingview.com/symbols/OTC-DHLGY/"),
    ("DLAKY", "Lufthansa ADR", "OTC", "Deutsche Lufthansa ADR", "https://www.tradingview.com/symbols/OTC-DLAKY/"),
    ("ICAGY", "IAG ADR", "OTC", "International Airlines Group ADR", "https://www.tradingview.com/symbols/OTC-ICAGY/"),
)

LOCAL_SECURITIES = (
    ("Cathay Pacific", "HKEX:00293", "HKD", "https://www.tradingview.com/symbols/HKEX-293/"),
    ("DHL Group", "XETR:DHL", "EUR", "https://www.tradingview.com/symbols/XETR-DHL/"),
    ("Deutsche Lufthansa", "XETR:LHA", "EUR", "https://www.tradingview.com/symbols/XETR-LHA/"),
    ("Korean Air", "KRX:003490", "KRW", "https://www.tradingview.com/symbols/KRX-003490/"),
    ("Turkish Airlines", "BIST:THYAO", "TRY", "https://www.tradingview.com/symbols/BIST-THYAO/"),
)

COMPANY_GROUPS = (
    ("us", "U.S. carriers", (
        ("UPS", "UPS", "https://about.ups.com/us/en/newsroom.html"),
        ("FedEx", "FedEx", "https://newsroom.fedex.com/"),
        ("Atlas Air", "AtlasAirWW", "https://www.atlasairworldwide.com/newsroom/press-releases/"),
    )),
    ("middle-east", "Middle East and Türkiye", (
        ("Emirates SkyCargo", "emirates", "https://www.skycargo.com/media-centre/en/"),
        ("Qatar Airways Cargo", "qatarairways", "https://www.qrcargo.com/s/about-us/press-releases"),
        ("Turkish Cargo", "TurkishAirlines", "https://www.turkishcargo.com/en/news"),
    )),
    ("europe", "Europe", (
        ("Lufthansa Cargo", "Lufthansa_Cargo", "https://www.lufthansa-cargo.com/en/ci/newsroom"),
        ("DHL Group", "DHLGlobal", "https://group.dhl.com/en/media-relations/press-releases.html"),
        ("Cargolux", "Cargolux_Intl", "https://www.cargolux.com/media/media-releases/"),
        ("IAG Cargo", "", "https://www.iagcargo.com/en/press/"),
    )),
    ("east-asia", "East Asia", (
        ("Cathay Cargo", "cathaypacific", "https://www.cathaycargo.com/en-us/news.html"),
        ("Korean Air Cargo", "KoreanAir_KE", "https://cargo.koreanair.com/en/cargo-news"),
    )),
)

SELECTED_POSTS = (
    {
        "date": "2026-12-02",
        "source": "@AtlasAirWW",
        "title": "Atlas shares photos of its 747 on a flight from Baku to Perth",
        "url": "https://x.com/AtlasAirWW/status/2128127162314014962",
    },
    {
        "date": "2026-11-28",
        "source": "@AtlasAirWW",
        "title": "Atlas shares photos of a 747 freighter in Auckland",
        "url": "https://x.com/AtlasAirWW/status/2126677646243217704",
    },
)

NEWS_PATH = Path(__file__).resolve().parents[1] / "data" / "news.json"
CARRIER_NEWSROOMS = {
    "UPS Airlines": ("https://about.ups.com/us/en/newsroom/", "https://investors.ups.com/news-events/press-releases/"),
    "FedEx": ("https://newsroom.fedex.com/", "https://investors.fedex.com/news-and-events/investor-news/"),
    "Atlas Air": ("https://www.atlasairworldwide.com/",),
    "Cathay Cargo": ("https://news.cathaypacific.com/", "https://www.cathaycargo.com/en-us/news/"),
    "Emirates SkyCargo": ("https://www.emirates.com/media-centre/", "https://www.skycargo.com/media-centre/"),
    "Qatar Airways Cargo": ("https://www.qrcargo.com/s/about-us/press-releases/", "https://www.qatarairways.com/press-releases/"),
    "Turkish Cargo": ("https://www.turkishcargo.com/en/news/",),
    "Lufthansa Cargo": (
        "https://newsroom.lufthansagroup.com/",
        "https://www.lufthansa-cargo.com/",
        "https://lufthansa-cargo-ag.mynewsdesk.com/",
        "https://lufthansa-cargo-ag-com.mynewsdesk.com/",
        "https://www.mynewsdesk.com/lufthansa-cargo-ag/",
        "https://mynewsdesk.com/lufthansa-cargo-ag/",
    ),
    "DHL Group": ("https://group.dhl.com/en/media-relations/press-releases/",),
    "DHL Express": ("https://group.dhl.com/en/media-relations/press-releases/",),
    "DHL Aviation": ("https://group.dhl.com/en/media-relations/press-releases/",),
    "Cargolux": ("https://www.cargolux.com/media/media-releases/",),
    "IAG Cargo": ("https://www.iagcargo.com/en/press/",),
    "Korean Air Cargo": ("https://cargo.koreanair.com/", "https://news.koreanair.com/", "https://www.koreanair.com/contents/footer/about-us/newsroom/"),
}


def recent_releases():
    rows = json.loads(NEWS_PATH.read_text(encoding="utf-8"))
    releases = sorted(
        (row for row in rows if row["url"].startswith(CARRIER_NEWSROOMS.get(row["carrier"], ()))),
        key=lambda row: row["date"],
        reverse=True,
    )
    newest_by_carrier = {}
    remaining = []
    for row in releases:
        carrier = row["carrier"]
        if carrier in newest_by_carrier:
            remaining.append(row)
        else:
            newest_by_carrier[carrier] = row
    selected = (list(newest_by_carrier.values()) + remaining)[:4]
    return sorted(selected, key=lambda row: row["date"], reverse=True)


def corporate_list_url():
    """Accept canonical public X List URLs and normalize the domain."""
    match = re.fullmatch(
        r"https://(?:www\.)?(?:x\.com|twitter\.com)/i/lists/([0-9]+)/?(?:\?[^\s]*)?",
        CORPORATE_X_LIST.strip(),
    )
    if CORPORATE_X_LIST.strip() and not match:
        raise ValueError("CORPORATE_X_LIST must be an HTTPS X List URL ending in /i/lists/<id>.")
    return f"https://x.com/i/lists/{match[1]}" if match else ""


def render_updates(rows):
    return "\n".join(
        '<li><div class="market-release-meta">'
        f'<time datetime="{row["date"]}">{date.fromisoformat(row["date"]).strftime("%b %d, %Y").replace(" 0", " ")}</time>'
        f'<span>{escape(row["source"])}</span></div>'
        f'<a href="{escape(row["url"], quote=True)}">{escape(row["title"])}</a></li>'
        for row in rows
    )


def comparison_options(selected):
    return "\n".join(
        f'<option value="{exchange}:{ticker}"{" selected" if ticker == selected else ""}>{escape(name)}</option>'
        for ticker, name, exchange, _, _ in SECURITIES
    )


def render_carrier_sources(region, carriers):
    links = []
    for name, handle, newsroom in carriers:
        x_link = f'<a href="https://x.com/{handle}">@{handle}</a>' if handle else ""
        links.append(
            f'<li><span class="market-company">{escape(name)}</span><span class="market-source-links">'
            f'{x_link}<a href="{escape(newsroom, quote=True)}" aria-label="{escape(name, quote=True)} newsroom">Newsroom</a>'
            '</span></li>'
        )
    return (
        f'<div class="market-source-group"><h4>{escape(region)}</h4>'
        f'<ul class="market-source-list">{"".join(links)}</ul></div>'
    )


def markets_page():
    list_url = corporate_list_url()
    list_option = (
        f'<option value="{escape(list_url, quote=True)}">Corporate X list</option>'
        if list_url else ""
    )
    quotes = "\n".join(
        f'<li data-security="{exchange}:{ticker}" data-name="{escape(name, quote=True)}">'
        f'<a href="{escape(url, quote=True)}"><strong>{ticker}</strong> '
        f'<span class="market-exchange">{exchange} · USD</span><span class="market-issuer">{escape(issuer)}</span></a></li>'
        for ticker, name, exchange, issuer, url in SECURITIES
    )
    local_quotes = "\n".join(
        f'<li><a href="{escape(url, quote=True)}">{escape(name)}</a> '
        f'<span class="market-exchange">{exchange_symbol} · {currency}</span></li>'
        for name, exchange_symbol, currency, url in LOCAL_SECURITIES
    )
    regions = "\n".join(
        f'<option value="{key}" data-region="{key}">{escape(region)}</option>'
        for key, region, _ in COMPANY_GROUPS
    )
    choices = "\n".join(
        f'<optgroup label="{escape(region, quote=True)} accounts">' + "".join(
            f'<option value="https://x.com/{handle}" data-carrier-region="{key}">{escape(name)}</option>'
            for name, handle, _ in carriers if handle
        ) + '</optgroup>'
        for key, region, carriers in COMPANY_GROUPS
    )
    sources = "\n".join(render_carrier_sources(region, carriers) for _, region, carriers in COMPANY_GROUPS)
    releases = render_updates(recent_releases())
    release_section = (
        f'<h3 class="market-release-heading">From the newsrooms</h3>\n'
        f'    <ul class="market-release-list">{releases}</ul>'
        if releases else ""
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
    <div class="market-quotes" id="market-quotes" role="region" aria-label="Scrollable U.S. dollar quotes" tabindex="0" hidden></div>
    <ul class="market-security-list" aria-label="U.S. dollar quote sources">{quotes}</ul>
    <p class="market-note">The quotes cover entire companies, including their cargo businesses. ADRs are depositary receipts traded in U.S. dollars.</p>
    <h3 class="market-release-heading">Local market quotes</h3>
    <ul class="market-local-list">{local_quotes}</ul>
    <p class="market-note"><a href="https://ir.apollo.com/news-events/press-releases/detail/435/investor-group-led-by-apollo-together-with-j-f-lehman">Atlas Air Worldwide</a> is privately held.
      <a href="https://www.emirates.com/english/about-us/financial-transparency/annual-reports/">Emirates</a> and
      <a href="https://www.almeezan.qa/ClarificationsNoteDetails.aspx?id=16411&amp;language=ar">Qatar Airways</a> are wholly government-owned. These companies have no publicly traded shares.</p>
  </section>

  <section class="market-section" aria-labelledby="market-chart-heading">
    <div class="market-section-heading">
      <div>
        <h2 id="market-chart-heading">Relative share-price movement</h2>
        <p>Percentage change in U.S. dollar prices over the selected period, excluding dividends. Exchange rates can affect ADR returns.</p>
      </div>
      <div class="market-pair-controls" id="market-pair-control" hidden>
        <label class="market-select">Compare <select id="market-primary">{comparison_options("UPS")}</select></label>
        <label class="market-select">With <select id="market-peer">{comparison_options("FDX")}</select></label>
      </div>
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
          <select id="market-x-source">
            <optgroup label="Regions">{regions}</optgroup>
            {list_option}
            {choices}
          </select>
        </label>
        <button type="submit">Load posts</button>
      </form>
    </div>
    <div class="market-x-feed" id="market-x-feed" hidden></div>
    <p class="market-note" id="market-x-status" role="status" hidden></p>
    <h3 class="market-release-heading">Official channels</h3>
    <p class="market-note">Some cargo divisions use their airline’s corporate X account. <a href="carriers.html">Browse the full carrier directory</a>.</p>
    <div class="market-source-groups">{sources}</div>
    <h3 class="market-release-heading">Selected posts</h3>
    <ul class="market-release-list">{render_updates(SELECTED_POSTS)}</ul>
    {release_section}
  </section>
</div>
'''.strip()
