#!/usr/bin/env python3
"""Add dated cargo headlines and source links from public RSS and Atom feeds."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo


NEWS_PATH = Path(__file__).resolve().parents[1] / "data" / "news.json"
QATAR_CARGO_RSS = "https://payloadasia.com/?s=Qatar+Airways+Cargo&feed=rss2"
KOREAN_CARGO_RSS = "https://aircargoweek.com/?s=Korean+Air&feed=rss2"
FEEDS = (
    ("UPS Investor Relations", "https://investors.ups.com/news-events/press-releases/rss", "ups.com"),
    ("Atlas Air Worldwide", "https://www.atlasairworldwide.com/category/press-releases/feed/", "atlasairworldwide.com"),
    ("FedEx Investor Relations", "https://investors.fedex.com/rss/pressrelease.aspx", "fedex.com"),
    ("Cathay Group", "https://news.cathaypacific.com/feed", "cathaypacific.com"),
    ("Emirates SkyCargo", "https://www.skycargo.com/media-centre/feed/en", "skycargo.com"),
    ("Lufthansa Cargo", "https://www.mynewsdesk.com/rss/current_news/98691", "mynewsdesk.com"),
    ("The Loadstar", "https://theloadstar.com/feed/", "theloadstar.com"),
    ("Payload Asia", QATAR_CARGO_RSS, "payloadasia.com"),
    ("Air Cargo Week", KOREAN_CARGO_RSS, "aircargoweek.com"),
    ("Air Cargo News", "https://www.aircargonews.net/feed/", "aircargonews.net"),
    ("Payload Asia", "https://payloadasia.com/feed/", "payloadasia.com"),
    ("Air Cargo Week", "https://aircargoweek.com/feed/", "aircargoweek.com"),
    ("FreightWaves", "https://www.freightwaves.com/news/category/news/modes/aircargo/feed", "freightwaves.com"),
    ("IATA", "https://www.iata.org/api/rss/pressrelease", "iata.org"),
    ("Boeing", "https://investors.boeing.com/rss/pressrelease.aspx", "boeing.com"),
    ("FAA", "https://www.faa.gov/newsroom/press_releases/rss", "faa.gov"),
)
FEED_FOCUS = {
    QATAR_CARGO_RSS: "Qatar Airways Cargo",
    KOREAN_CARGO_RSS: "Korean Air Cargo",
}
SOURCE_CARRIERS = {
    "UPS Investor Relations": ("us", "UPS Airlines"),
    "Atlas Air Worldwide": ("us", "Atlas Air"),
    "FedEx Investor Relations": ("us", "FedEx"),
    "Cathay Group": ("world", "Cathay Cargo"),
    "Emirates SkyCargo": ("world", "Emirates SkyCargo"),
    "Lufthansa Cargo": ("world", "Lufthansa Cargo"),
}
MAX_FEED_BYTES = 2 * 1024 * 1024

# The UPS acronym is case-sensitive so a phrase like "ups capacity" can describe another airline.
CARRIERS = (
    ("us", "Atlas Air", r"(?i)\batlas air(?: worldwide)?\b"),
    ("us", "FedEx", r"(?i)\bfedex(?: express)?\b"),
    ("us", "UPS Airlines", r"\bUPS\b|(?i:\bunited parcel service\b)"),
    ("us", "Kalitta Air", r"(?i)\bkalitta air\b"),
    ("us", "Amerijet", r"(?i)\bamerijet\b"),
    ("us", "ABX Air", r"(?i)\babx air\b"),
    ("us", "Air Transport Services Group", r"(?i)\b(?:air transport services group|atsg)\b"),
    ("us", "Air Transport International", r"(?i)\bair transport international\b"),
    ("us", "Amazon Air", r"(?i)\bamazon air\b"),
    ("us", "National Airlines", r"\bNational Airlines\b"),
    ("us", "American Airlines Cargo", r"(?i)\bamerican airlines cargo\b"),
    ("us", "United Cargo", r"(?i)\bunited (?:cargo|airlines(?: cargo)?)\b"),
    ("us", "Western Global Airlines", r"(?i)\bwestern global (?:airlines|air)\b"),
    ("world", "Cathay Cargo", r"(?i)\b(?:cathay(?: pacific| cargo| group)?|air hong kong)\b"),
    ("world", "Emirates SkyCargo", r"(?i)\b(?:emirates(?: sky ?cargo)?|skycargo)\b"),
    ("world", "Qatar Airways Cargo", r"(?i)\bqatar airways(?: cargo)?\b"),
    ("world", "Lufthansa Cargo", r"(?i)\blufthansa(?: cargo)?\b"),
    ("world", "DHL Aviation", r"(?i)\b(?:dhl(?: express| aviation| global forwarding)?|european air transport leipzig)\b"),
    ("world", "AeroLogic", r"(?i)\baerologic\b"),
    ("world", "Air France-KLM Cargo", r"(?i)\b(?:air france[\s–-]+klm|(?:air france|klm) cargo|martinair(?: cargo)?|aravel(?: group)?)\b"),
    ("world", "IAG Cargo", r"(?i)\b(?:iag cargo|british airways(?: cargo)?|ba world cargo|iberia cargo|aer lingus cargo)\b"),
    ("world", "Swiss WorldCargo", r"(?i)\b(?:swiss world ?cargo|swiss cargo)\b"),
    ("world", "CMA CGM Air Cargo", r"(?i)\bcma cgm air cargo\b"),
    ("world", "Maersk Air Cargo", r"(?i)\bmaersk air cargo\b"),
    ("world", "Challenge Group", r"(?i)\bchallenge (?:group|airlines)\b"),
    ("world", "Nippon Cargo Airlines", r"(?i)\bnippon cargo(?: airlines)?\b"),
    ("world", "ANA Cargo", r"(?i)\b(?:ana cargo|all nippon airways(?: cargo)?)\b"),
    ("world", "Japan Airlines", r"(?i)\b(?:japan airlines|jal cargo)\b"),
    ("world", "Silk Way West Airlines", r"(?i)\bsilk way(?: west)?(?: airlines)?\b"),
    ("world", "Cargojet", r"(?i)\bcargojet\b"),
    ("world", "Cargolux", r"(?i)\bcargolux\b"),
    ("world", "My Freighter", r"\bMy Freighter\b"),
    ("world", "Air Canada Cargo", r"(?i)\bair canada(?: cargo)?\b"),
    ("world", "LATAM Cargo", r"(?i)\b(?:latam(?: airlines)? cargo|latam airlines)\b"),
    ("world", "Avianca Cargo", r"(?i)\bavianca(?: cargo)?\b"),
    ("world", "Aeroméxico Cargo", r"(?i)\baerom[ée]xico cargo\b"),
    ("world", "Turkish Cargo", r"(?i)\bturkish (?:cargo|airlines)\b"),
    ("world", "Etihad Cargo", r"(?i)\betihad(?: cargo| airways)?\b"),
    ("world", "Singapore Airlines Cargo", r"(?i)\bsingapore airlines(?: cargo)?\b"),
    ("world", "MSC Air Cargo", r"(?i)\bmsc air cargo\b"),
    ("world", "Korean Air Cargo", r"(?i)\bkorean air(?: cargo)?\b"),
    ("world", "AIRZETA", r"(?i)\b(?:air ?zeta|air incheon)\b"),
    ("world", "Air China Cargo", r"(?i)\bair china(?: cargo)?\b"),
    ("world", "China Southern Cargo", r"(?i)\bchina southern(?: airlines)?(?: cargo| air logistics)?\b"),
    ("world", "China Airlines Cargo", r"(?i)\bchina airlines(?: cargo)?\b"),
    ("world", "China Cargo Airlines", r"(?i)\bchina cargo airlines\b"),
    ("world", "China Eastern Air Logistics", r"(?i)\b(?:china )?eastern air logistics\b"),
    ("world", "China Eastern Airlines", r"(?i)\bchina eastern(?: airlines)?(?: cargo)?\b(?! air logistics)"),
    ("world", "EVA Air Cargo", r"(?i)\beva (?:air(?:ways)?(?: cargo)?|cargo)\b"),
    ("world", "SF Airlines", r"(?i)\b(?:sf airlines|sf express)\b"),
    ("world", "Ethiopian Cargo", r"(?i)\bethiopian (?:cargo(?: and logistics services)?|airlines(?: cargo)?)\b"),
    ("world", "Qantas Freight", r"(?i)\bqantas freight\b"),
    ("world", "MASkargo", r"(?i)\b(?:mas ?kargo|malaysia airlines cargo)\b"),
    ("world", "IndiGo CarGo", r"(?i)\bindigo cargo\b"),
)
CARRIERS = tuple((desk, carrier, re.compile(pattern)) for desk, carrier, pattern in CARRIERS)
CARGO_OPERATORS = {
    "ABX Air", "AIRZETA", "AeroLogic", "Air Transport International", "Air Transport Services Group",
    "Amazon Air", "Amerijet", "Atlas Air", "CMA CGM Air Cargo", "Cargojet", "Cargolux",
    "Challenge Group", "China Cargo Airlines", "FedEx", "Kalitta Air", "MSC Air Cargo", "My Freighter",
    "Maersk Air Cargo", "Nippon Cargo Airlines", "Silk Way West Airlines", "UPS Airlines",
    "Western Global Airlines",
}
AIRLINE_RESULTS = re.compile(
    r"\b(?:fleet|capacity|tonnage|earnings|quarterly results|(?:operating|quarterly) profit|revenue)\b",
    re.IGNORECASE,
)
INTEGRATED_OPERATORS = {"Amazon Air", "FedEx", "UPS Airlines"}
LUFTHANSA_NEWSROOM_HOSTS = {"lufthansa-cargo-ag.mynewsdesk.com", "lufthansa-cargo-ag-com.mynewsdesk.com"}
PROMOTIONAL_LABELS = {
    "advertisement", "advertorial", "brand content", "brand studio", "brandstudio",
    "branded content", "commercial content", "paid content", "paid partnership", "partner content",
    "partner insight", "partner insights", "partner post", "promoted content", "sponsor", "sponsored",
    "sponsored article", "sponsored content", "sponsored insight", "sponsored insights", "sponsored post",
}
CARGO = re.compile(
    r"\b(?:air[ -]?(?:cargo|freight)|freighters?|airlifts?|belly[ -]?hold|md[-–]11f?s?|"
    r"skycargo|worldcargo|qantas freight|mas ?kargo|"
    r"(?:a350|777(?:-8)?|767|747(?:-8)?)-?f|cargo (?:aviation|airlines?|aircraft|jets?|operations?|"
    r"capacity|demand|traffic|volumes?|networks?|flights?|routes?|terminals?|hubs?|tonnage|pilots?|carriers?)|"
    r"(?:electric|autonomous|hybrid-electric) cargo drones?)\b", re.IGNORECASE,
)
AIR_OPERATIONS = re.compile(
    r"\b(?:air (?:operations?|hubs?|networks?|capacity|service|routes?|shipments?)|"
    r"airline pilots?|flight crews?|aircraft (?:orders?|fleet|deliveries|mechanics?)|"
    r"(?:fedex|ups|atlas air) pilots?|"
    r"(?:operates?|launches?|adds?|resumes?) (?:\w+ ){0,3}(?:flights?|aircraft))\b", re.IGNORECASE,
)
TOPICS = (
    ("Hiring", r"\b(?:pilots?|hiring|recruitment)\b"),
    ("Fleet", r"\b(?:fleet|aircraft orders?|orders?|deliveries|retires?|conversions?|converted|md[-–]11f?s?|boeing\s+\d|airbus\s+a\d)\b"),
    ("Technology", r"\b(?:drones?|hybrid-electric|electric|autonomous|robotics|digital|technology|automation)\b"),
    ("Traffic", r"\b(?:demand|tonnage|volumes?|traffic|forecasts?|rates|yields)\b"),
    ("Routes", r"\b(?:routes?|networks?|services?|flights?|capacity|connectivity)\b"),
    ("Operations", r"\b(?:terminals?|hubs?|handling|partnerships?)\b"),
)


def canonical_url(value):
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        return ""
    query = sorted(
        (key, val) for key, val in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}
    )
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(query), ""))


def title_key(title):
    return " ".join(re.findall(r"\w+", title.casefold()))


def promotional_label(value):
    label = title_key(value.replace("_", " "))
    return label in PROMOTIONAL_LABELS or label.startswith(("sponsored by ", "paid for by ", "paid partnership with "))


def promotional_metadata(item):
    labels = []
    for category in item.findall("{*}category"):
        labels.extend((category.text or "", category.get("term", ""), category.get("label", "")))
    for element in item.findall("{*}creator") + item.findall("{*}author"):
        labels.append(element.findtext("{*}name") or (element.text or ""))
    return any(promotional_label(value) for value in labels)


def date_from_feed(value):
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError, OverflowError):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def classify(title, source, focus=None):
    mentions = [
        (match.start(), desk, carrier)
        for desk, carrier, pattern in CARRIERS
        if (match := pattern.search(title))
    ]
    if focus:
        mentions = [mention for mention in mentions if mention[2] == focus]
        if not mentions:
            return None
    source_carrier = SOURCE_CARRIERS.get(source)
    if source_carrier:
        desk, carrier = source_carrier
    elif mentions:
        _, desk, carrier = min(mentions)
    else:
        desk, carrier = "industry", "Industry"

    is_cathay_traffic = source == "Cathay Group" and "traffic figures" in title.lower()
    named_cargo = bool(mentions and re.search(r"\bcargo\b", title, re.IGNORECASE))
    cargo_operator = carrier in CARGO_OPERATORS or source == "Lufthansa Cargo"
    cargo_operations = cargo_operator and AIR_OPERATIONS.search(title)
    cargo_results = cargo_operator and carrier not in INTEGRATED_OPERATORS and AIRLINE_RESULTS.search(title)
    dhl_flight = carrier == "DHL Aviation" and re.search(r"\b(?:aircraft|aviation|flights?|flies|flown)\b", title, re.IGNORECASE)
    if not (CARGO.search(title) or named_cargo or cargo_operations or cargo_results or is_cathay_traffic or dhl_flight):
        return None
    default_topic = "Industry" if desk == "industry" else "Operations"
    topic = next((name for name, pattern in TOPICS if re.search(pattern, title, re.IGNORECASE)), default_topic)
    return desk, carrier, topic


def feed_entries(payload, source, feed_url, publisher_domain, earliest, today):
    if b"<!doctype" in payload.lower():
        raise ValueError("feed contains an XML document type")
    root = ET.fromstring(payload)
    if root.tag.rsplit("}", 1)[-1].lower() not in {"rss", "feed", "rdf"}:
        raise ValueError("response is neither RSS nor Atom")

    for item in root.findall(".//{*}item") + root.findall("./{*}entry"):
        title_node = item.find("{*}title")
        if title_node is None or promotional_metadata(item):
            continue
        title = unescape("".join(title_node.itertext()))
        title = " ".join(re.sub(r"<[^>]+>", " ", title).split())
        tags = classify(title, source, focus=FEED_FOCUS.get(feed_url))
        if not tags or not 8 <= len(title) <= 250:
            continue

        raw_date = (item.findtext("{*}pubDate") or item.findtext("{*}published")
                    or item.findtext("{*}date") or "")
        published = date_from_feed(raw_date.strip())
        if not published or not earliest <= published <= today:
            continue

        link = next((node for node in item.findall("{*}link")
                     if node.get("rel", "alternate") == "alternate" and (node.get("href") or node.text)), None)
        if link is None:
            continue
        try:
            original_link = (link.get("href") or link.text).strip()
            if not original_link or any(char.isspace() for char in original_link):
                continue
            url = canonical_url(urljoin(feed_url, original_link))
            parts = urlsplit(url)
            hostname = parts.hostname or ""
        except ValueError:
            continue
        if hostname != publisher_domain and not hostname.endswith(f".{publisher_domain}"):
            continue
        if any(promotional_label(unquote(segment)) for segment in parts.path.split("/")[:-1]):
            continue
        if source == "Lufthansa Cargo" and not (
            hostname in LUFTHANSA_NEWSROOM_HOSTS
            or (hostname in {"mynewsdesk.com", "www.mynewsdesk.com"}
                and parts.path.startswith("/lufthansa-cargo-ag/"))
        ):
            continue

        desk, carrier, topic = tags
        slug_base = re.sub(r"\W+", "-", title.casefold(), flags=re.ASCII).strip("-")[:70].rstrip("-")
        if not slug_base:
            continue
        slug = f"{slug_base}-{sha256(url.encode()).hexdigest()[:8]}"
        # Publisher article copy and images are deliberately omitted from automatic listings.
        yield {
            "slug": slug, "title": title, "desk": desk, "carrier": carrier, "topic": topic,
            "date": published.isoformat(), "source": source, "url": url, "summary": "",
        }


def fetch_feed(feed, earliest, today):
    source, feed_url, publisher_domain = feed
    request = Request(feed_url, headers={
        "User-Agent": "EagletoCargo/1.0 (cargo news RSS reader)",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.1",
    })
    with urlopen(request, timeout=20) as response:
        payload = response.read(MAX_FEED_BYTES + 1)
    if len(payload) > MAX_FEED_BYTES:
        raise ValueError("feed exceeds 2 MB")
    return list(feed_entries(payload, source, feed_url, publisher_domain, earliest, today))


def merge_articles(existing, incoming):
    def url_key(url):
        parts = urlsplit(canonical_url(url))
        host = (parts.hostname or "").removeprefix("www.")
        path = parts.path.rstrip("/")
        if host in {"emirates.com", "skycargo.com"} and path.startswith("/media-centre/"):
            host = "skycargo.com"
            path = re.sub(r"^/media-centre/en(?:-us)?/", "/media-centre/", path)
        return host, path, parts.query

    urls = {
        url_key(url)
        for article in existing
        for url in (article["url"], *article.get("alternate_urls", ()))
    }
    title_publications = defaultdict(list)
    for article in existing:
        title_publications[title_key(article["title"])].append((date.fromisoformat(article["date"]), article["source"]))
    slugs = {article["slug"] for article in existing}
    combined = list(existing)
    for article in incoming:
        url = url_key(article["url"])
        title = title_key(article["title"])
        published = date.fromisoformat(article["date"])
        source = article["source"]
        slug = article["slug"]
        syndicated_headline = any(
            published == prior_date or (source != prior_source and abs(published - prior_date).days <= 2)
            for prior_date, prior_source in title_publications[title]
        )
        if url in urls or slug in slugs or syndicated_headline:
            continue
        urls.add(url)
        title_publications[title].append((published, source))
        slugs.add(slug)
        combined.append(article)
    return sorted(combined, key=lambda article: (article["date"], article["slug"]), reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=NEWS_PATH, help="article JSON file")
    parser.add_argument("--max-age-days", type=int, default=30, help="maximum age of newly imported stories")
    parser.add_argument("--as-of", type=date.fromisoformat, help="cutoff date for imports (YYYY-MM-DD)")
    args = parser.parse_args()
    if args.max_age_days < 0:
        parser.error("--max-age-days must be nonnegative")

    existing = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else []
    if not isinstance(existing, list):
        parser.error("article JSON must be a list")
    today = args.as_of or datetime.now(ZoneInfo("America/Kentucky/Louisville")).date()
    earliest = today - timedelta(days=args.max_age_days)
    results = []
    successful = 0
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        pending = [(feed, pool.submit(fetch_feed, feed, earliest, today)) for feed in FEEDS]
        for (source, feed_url, _), future in pending:
            focus = FEED_FOCUS.get(feed_url)
            label = f"{source} ({focus})" if focus else source
            try:
                articles = future.result()
            except (OSError, ValueError, ET.ParseError) as error:
                print(f"{label}: {error}", file=sys.stderr)
                continue
            successful += 1
            results.extend(articles)
            print(f"{label}: {len(articles)} matching stories")

    if not successful:
        print("No feeds could be read. Preserved the existing news data.", file=sys.stderr)
        return 1

    combined = merge_articles(existing, results)
    if combined != existing:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(f".{args.output.name}.tmp")
        temporary.write_text(json.dumps(combined, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    print(f"Added {len(combined) - len(existing)} stories. {len(combined)} total.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
