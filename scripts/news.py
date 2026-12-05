#!/usr/bin/env python3
"""Add dated cargo headlines and source links from public RSS and Atom feeds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo


NEWS_PATH = Path(__file__).resolve().parents[1] / "data" / "news.json"
FEEDS = (
    ("UPS Investor Relations", "https://investors.ups.com/news-events/press-releases/rss", "ups.com"),
    ("Atlas Air Worldwide", "https://www.atlasairworldwide.com/category/press-releases/feed/", "atlasairworldwide.com"),
    ("FedEx Investor Relations", "https://investors.fedex.com/rss/pressrelease.aspx", "fedex.com"),
    ("Cathay Group", "https://news.cathaypacific.com/feed", "cathaypacific.com"),
    ("The Loadstar", "https://theloadstar.com/feed/", "theloadstar.com"),
    ("IATA", "https://www.iata.org/api/rss/pressrelease", "iata.org"),
    ("Boeing", "https://investors.boeing.com/rss/pressrelease.aspx", "boeing.com"),
    ("FAA", "https://www.faa.gov/newsroom/press_releases/rss", "faa.gov"),
)
SOURCE_CARRIERS = {
    "UPS Investor Relations": ("us", "UPS Airlines"),
    "Atlas Air Worldwide": ("us", "Atlas Air"),
    "FedEx Investor Relations": ("us", "FedEx"),
    "Cathay Group": ("world", "Cathay Cargo"),
}
MAX_FEED_BYTES = 2 * 1024 * 1024

# The UPS acronym is case-sensitive so a phrase like "ups capacity" can describe another airline.
CARRIERS = (
    ("us", "Atlas Air", r"(?i)\batlas air(?: worldwide)?\b"),
    ("us", "FedEx", r"(?i)\bfedex(?: express)?\b"),
    ("us", "UPS Airlines", r"\bUPS\b|(?i:\bunited parcel service\b)"),
    ("us", "Kalitta Air", r"(?i)\bkalitta air\b"),
    ("us", "Amerijet", r"(?i)\bamerijet\b"),
    ("us", "ABX Air", r"(?i)\b(?:abx air|air transport services group|atsg)\b"),
    ("us", "Amazon Air", r"(?i)\bamazon air\b"),
    ("us", "Western Global Airlines", r"(?i)\bwestern global (?:airlines|air)\b"),
    ("world", "Cathay Cargo", r"(?i)\b(?:cathay(?: pacific| cargo| group)?|air hong kong)\b"),
    ("world", "Emirates SkyCargo", r"(?i)\bemirates(?: sky ?cargo)?\b"),
    ("world", "Qatar Airways Cargo", r"(?i)\bqatar airways(?: cargo)?\b"),
    ("world", "Lufthansa Cargo", r"(?i)\blufthansa(?: cargo)?\b"),
    ("world", "DHL Aviation", r"(?i)\bdhl(?: express| aviation)?\b"),
    ("world", "Air France-KLM Cargo", r"(?i)\b(?:air france[-– ]klm|klm cargo|air france cargo)\b"),
    ("world", "Nippon Cargo Airlines", r"(?i)\bnippon cargo(?: airlines)?\b"),
    ("world", "Japan Airlines", r"(?i)\b(?:japan airlines|jal cargo)\b"),
    ("world", "Silk Way West Airlines", r"(?i)\bsilk way(?: west)?(?: airlines)?\b"),
    ("world", "Cargojet", r"(?i)\bcargojet\b"),
    ("world", "Cargolux", r"(?i)\bcargolux\b"),
    ("world", "Air Canada Cargo", r"(?i)\bair canada(?: cargo)?\b"),
    ("world", "Turkish Cargo", r"(?i)\bturkish (?:cargo|airlines)\b"),
    ("world", "Etihad Cargo", r"(?i)\betihad(?: cargo| airways)?\b"),
    ("world", "Singapore Airlines Cargo", r"(?i)\bsingapore airlines(?: cargo)?\b"),
    ("world", "MSC Air Cargo", r"(?i)\bmsc air cargo\b"),
)
CARRIERS = tuple((desk, carrier, re.compile(pattern)) for desk, carrier, pattern in CARRIERS)
CARGO = re.compile(
    r"\b(?:air[ -]?(?:cargo|freight)|airfreight|freighters?|bellyhold|md[-–]11f?s?|"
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


def date_from_feed(value):
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError, OverflowError):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def classify(title, source):
    mentions = [
        (match.start(), desk, carrier)
        for desk, carrier, pattern in CARRIERS
        if (match := pattern.search(title))
    ]
    source_carrier = SOURCE_CARRIERS.get(source)
    is_cathay_traffic = source == "Cathay Group" and "traffic figures" in title.lower()
    related_operations = (mentions or source_carrier) and AIR_OPERATIONS.search(title)
    if not CARGO.search(title) and not related_operations and not is_cathay_traffic:
        return None
    desk, carrier = source_carrier or ("industry", "Industry")
    if mentions and not source_carrier:
        _, desk, carrier = min(mentions)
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
        if title_node is None:
            continue
        title = unescape("".join(title_node.itertext()))
        title = " ".join(re.sub(r"<[^>]+>", " ", title).split())
        tags = classify(title, source)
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
            hostname = urlsplit(url).hostname or ""
        except ValueError:
            continue
        if hostname != publisher_domain and not hostname.endswith(f".{publisher_domain}"):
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
    def url_key(article):
        parts = urlsplit(canonical_url(article["url"]))
        return (parts.hostname or "").removeprefix("www."), parts.path.rstrip("/"), parts.query

    urls = {url_key(article) for article in existing}
    titles = {(title_key(article["title"]), article["date"]) for article in existing}
    slugs = {article["slug"] for article in existing}
    combined = list(existing)
    for article in incoming:
        url = url_key(article)
        title = title_key(article["title"]), article["date"]
        slug = article["slug"]
        if url in urls or title in titles or slug in slugs:
            continue
        urls.add(url)
        titles.add(title)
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
        for (source, _, _), future in pending:
            try:
                articles = future.result()
            except (OSError, ValueError, ET.ParseError) as error:
                print(f"{source}: {error}", file=sys.stderr)
                continue
            successful += 1
            results.extend(articles)
            print(f"{source}: {len(articles)} matching stories")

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
