#!/usr/bin/env python3
"""Publish dated, neutral links to public cargo pilot hiring and fleet discussions."""

import argparse
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from news import CARRIERS, date_from_feed


SITE = Path(__file__).resolve().parents[1]
PUBLIC_DATA = SITE / "data" / "rumor-discussions.json"
USER_AGENT = "EagletoCargo/1.0 (public aviation discussion RSS reader)"
MAX_BYTES = 2 * 1024 * 1024
REDDIT_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
REDDIT_HOST = "oauth.reddit.com"
REDDIT_OUTAGE_LIMIT = timedelta(hours=48)


@dataclass(frozen=True)
class Source:
    name: str
    page: str
    feed: str = ""
    carrier: str = ""
    subreddit: str = ""


def apc(name, path, forum_id, carrier=""):
    base = "https://www.airlinepilotforums.com"
    return Source(f"Airline Pilot Central · {name}", f"{base}/{path}/",
                  f"{base}/external.php?type=RSS2&forumids={forum_id}", carrier)


SOURCES = (
    apc("Cargo", "cargo", 4),
    apc("UPS", "ups", 129, "UPS Airlines"),
    apc("FedEx", "fedex", 117, "FedEx"),
    apc("Atlas/Polar", "atlas-polar", 169, "Atlas Air"),
    apc("Kalitta", "kalitta-companies", 168, "Kalitta Air"),
    Source("FlightAware Discussions", "https://discussions.flightaware.com/latest",
           "https://discussions.flightaware.com/latest.rss"),
    Source("Reddit · r/flying", "https://www.reddit.com/r/flying/", subreddit="flying"),
    Source("Reddit · r/AirlinePilots", "https://www.reddit.com/r/AirlinePilots/", subreddit="AirlinePilots"),
    Source("Reddit · r/aviation", "https://www.reddit.com/r/aviation/", subreddit="aviation"),
    Source("Reddit · r/Atlas_Air", "https://www.reddit.com/r/Atlas_Air/", carrier="Atlas Air", subreddit="Atlas_Air"),
)

HIRING = re.compile(
    r"\b(?:hir(?:e[ds]?|ing)|recruit(?:ing|ment)|job openings?|career opportunities|"
    r"(?:pilot|first officer|fo) (?:jobs?|positions?|openings?|applications?|vacanc(?:y|ies))|"
    r"(?:new[ -]hire|training) class(?:es)?|(?:system |seat )?vacancy bid(?:s)?|"
    r"(?:staffing|pilot) (?:bid|awards?)|(?:accept\w+|open\w*) (?:new )?applications|interviews?)\b", re.IGNORECASE,
)
FLEET = re.compile(
    r"\b(?:freighters?|fleet|(?:aircraft|airplane|plane|jet) (?:orders?|deliver(?:y|ies)|retirements?|"
    r"conversions?|acquisitions?)|(?:retir\w+|order\w+|convert\w+|replac\w+|deliver\w+)\b.{0,60}"
    r"\b(?:aircraft|airplanes?|jets?|777[ -]?(?:f|8f)|747[ -]?8f|a350[ -]?f|md[ -]?11))\b",
    re.IGNORECASE,
)
FINANCIAL_REVIEW = re.compile(
    r"\b(?:bankrupt\w*|insolven\w*|chapter\s+(?:7|11)|liquidat\w*|receivership|"
    r"(?:debt|loan|payment) default|default\w* on (?:payments?|debt|loans?)|"
    r"(?:cancel\w*|los[est]+|terminat\w*)\s+(?:its |the |a |their )?(?:major |key |prime )?(?:contracts?|customers?)|"
    r"(?:mergers?|takeovers?|buyouts?)|"
    r"(?:rumou?red|secret|unannounced|pending|possible) (?:corporate |carrier |airline )?acquisitions?|"
    r"(?:financial|accounting|securities) fraud|layoffs?|furloughs?|"
    r"(?:shut(?:ting)? down|ceas\w+ operations|unable to pay|missing payroll))\b", re.IGNORECASE,
)
EXCLUDED = re.compile(
    r"\b(?:crash(?:es|ed|ing)?|accidents?|fatal(?:ity|ities)?|runway (?:excursions?|incursions?|overruns?)|"
    r"overran the runway|crew fatalities|killed|died|memorials?|missing aircraft|body recovery|"
    r"whistleblow\w*|doxx?\w*|misconduct|harass\w*|bully\w*|abus(?:e|ed|ive)|assault\w*|"
    r"sexual\w*|arrest\w*|criminal\w*|drunk|intoxicat\w*|dui|gossip|"
    r"leaked (?:private|internal|personal)|paywall bypass|"
    r"sponsored(?: post| content)?|affiliate links?|referral code|limited time offer|buy now|\bpromo code)\b",
    re.IGNORECASE,
)
ALLEGATIONS = re.compile(r"\b(?:alleg(?:ed|edly|ations?)|sue[ds]?|lawsuits?|claims? against|corrupt\w*|embezzl\w*)\b", re.IGNORECASE)
NAMED_PERSON = re.compile(
    r"\b(?:Captain|Capt\.|First Officer|Chief Pilot|Recruiter|CEO|Mr\.|Ms\.|Mrs\.)\s+"
    r"[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?\s+[A-Z][a-z]+\b",
)
AIRCRAFT_MODEL = re.compile(
    r"\b(?:MD[ -]11F?|DC[ -]10F?|A(?:300|310|330|340|350)(?:-[24569]\d{2})?F?|"
    r"(?:Boeing[ -]+|B)?(?:727|737|747|757|767|777)(?:-(?:[89]F|[1-9]\d{2}F?))?F?|"
    r"ATR[ -]?(?:42|72)(?:-\d{3})?|AN[ -]?124|IL[ -]?76)\b", re.IGNORECASE,
)
BID_NUMBER = re.compile(r"\bbid\s*(?:no\.?\s*)?#?\s*(\d{2}[-–]\d{2,3})\b", re.IGNORECASE)
MONTHS = {name[:3].lower(): name for name in (
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
)}
MONTH_AND_DAYS = (
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+"
    r"(0?[1-9]|[12]\d|3[01])(?:\s*[/–-]\s*(0?[1-9]|[12]\d|3[01]))?\b"
)
CLASS_BEFORE = re.compile(rf"\bclass(?:es)?\s+(?:(?:start(?:s|ing)?|begins?|on|for)\s+)?{MONTH_AND_DAYS}", re.IGNORECASE)
CLASS_AFTER = re.compile(rf"{MONTH_AND_DAYS}\s*(?:new[ -]hire |training )?class(?:es)?\b", re.IGNORECASE)


def clean(value):
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(value)).split())


def safe_link(value, source):
    try:
        parts = urlsplit(urljoin(source.page, value))
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or parts.username or parts.password or port:
        return None
    host = parts.hostname or ""
    if source.subreddit and host in {"reddit.com", "www.reddit.com", REDDIT_HOST}:
        match = re.match(rf"/r/{re.escape(source.subreddit)}/comments/([a-z0-9]+)(?:/|$)", parts.path, re.IGNORECASE)
        if match:
            return f"https://www.reddit.com/r/{source.subreddit}/comments/{match[1].lower()}/"
    if host == "www.airlinepilotforums.com":
        match = re.fullmatch(r"/(?:cargo|ups|fedex|atlas-polar|kalitta-companies)/([1-9]\d+)-[^/]+\.html", parts.path)
        if match:
            return f"https://www.airlinepilotforums.com/showthread.php?t={match[1]}"
    if host == "discussions.flightaware.com":
        match = re.fullmatch(r"/t/[^/]+/([1-9]\d+)/?", parts.path)
        if match:
            return f"https://discussions.flightaware.com/t/{match[1]}"
    return None


def carrier_for(title, source):
    found = [(match.start(), carrier) for _, carrier, pattern in CARRIERS if (match := pattern.search(title))]
    if found:
        names = {carrier for _, carrier in found}
        if source.carrier in names:
            return source.carrier
        if not source.carrier:
            return min(found)[1]
        return None
    return source.carrier or None


def hiring_subject(title, class_date=None):
    bid = BID_NUMBER.search(title)
    if bid:
        return f"pilot bid {bid[1].replace('–', '-')}"
    if class_date:
        month, first_day, last_day = class_date.groups()
        days = f"{int(first_day)}–{int(last_day)}" if last_day else str(int(first_day))
        return f"{MONTHS[month[:3].lower()]} {days} pilot class"
    if re.search(r"\binterviews?\b", title, re.IGNORECASE):
        return "pilot interviews"
    if re.search(r"\bapplications?\b", title, re.IGNORECASE):
        return "pilot applications"
    if re.search(r"\b(?:new[ -]hire|training) class(?:es)?\b", title, re.IGNORECASE):
        return "pilot classes"
    return "pilot hiring and staffing"


def fleet_subject(title):
    models = [re.sub(r"^BOEING[ -]+|^B(?=\d)", "", match.upper()) for match in AIRCRAFT_MODEL.findall(title)]
    names = list(dict.fromkeys(models))[:2]
    return f"{' and '.join(names)} fleet" if names else "freighter fleet"


def discussion(title, body, date_published, link, source, earliest, today):
    if not date_published or not earliest <= date_published <= today:
        return None, None
    title = clean(title)
    body = clean(body)
    carrier = carrier_for(title, source)
    url = safe_link(link, source)
    if not title or not carrier or not url:
        return None, None

    text = f"{title} {body}"
    public = {"date": date_published.isoformat(), "source": source.name, "url": url, "carrier": carrier}
    if EXCLUDED.search(text) or NAMED_PERSON.search(title):
        return None, None
    if FINANCIAL_REVIEW.search(text):
        return None, {**public, "topic": "Commercial claims"}
    if ALLEGATIONS.search(text):
        return None, None
    class_date = CLASS_BEFORE.search(title) or CLASS_AFTER.search(title)
    if HIRING.search(title) or class_date:
        topic, subject = "Hiring", hiring_subject(title, class_date)
    elif (FLEET.search(title) or any(model.upper().endswith("F") for model in AIRCRAFT_MODEL.findall(title))
          or (source.carrier and FLEET.search(body))):
        topic, subject = "Fleet", fleet_subject(title)
    else:
        return None, None
    return {**public, "title": f"{carrier} {subject} discussion", "topic": topic}, None


def rss_discussions(payload, source, earliest, today):
    if b"<!doctype" in payload.lower():
        raise ValueError("Unexpected feed document type")
    root = ET.fromstring(payload)
    if root.tag.rsplit("}", 1)[-1].lower() not in {"rss", "feed", "rdf"}:
        raise ValueError("Source did not return a public feed")
    for item in root.findall(".//{*}item") + root.findall("./{*}entry"):
        published = item.findtext("{*}pubDate") or item.findtext("{*}published") or item.findtext("{*}date") or ""
        title = item.findtext("{*}title", "")
        body = item.findtext("{*}encoded") or item.findtext("{*}content") or item.findtext("{*}description") or ""
        for link in item.findall("{*}link"):
            if link.get("rel", "alternate") == "alternate":
                value = (link.get("href") or link.text or "").strip()
                yield discussion(title, body, date_from_feed(published.strip()), value, source, earliest, today)
                break


def read_response(request, host):
    with urlopen(request, timeout=14) as response:
        response_url = urlsplit(response.geturl())
        if response_url.scheme != "https" or response_url.hostname != host:
            raise ValueError("Unexpected response host")
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Response exceeds supported size")
    return payload


def reddit_session():
    token = os.environ.get("REDDIT_ACCESS_TOKEN", "").strip()
    client_id = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("REDDIT_REFRESH_TOKEN", "").strip()
    agent = os.environ.get("REDDIT_USER_AGENT", "").strip()
    if not (token or (client_id and secret)):
        return None, "Reddit API access required"
    if not agent:
        return None, "Reddit API user agent required"
    if not token:
        fields = {"grant_type": "client_credentials"}
        if refresh_token:
            fields = {"grant_type": "refresh_token", "refresh_token": refresh_token}
        request = Request(REDDIT_TOKEN_URL, data=urlencode(fields).encode(), headers={
            "User-Agent": agent, "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        })
        basic = b64encode(f"{client_id}:{secret}".encode()).decode()
        request.add_unredirected_header("Authorization", f"Basic {basic}")
        try:
            data = json.loads(read_response(request, "www.reddit.com"))
            token = data.get("access_token", "") if isinstance(data, dict) else ""
        except (OSError, ValueError):
            return None, "Reddit OAuth request unavailable"
    if not isinstance(token, str) or not token or re.search(r"\s", token):
        return None, "Reddit OAuth token unavailable"
    return (token, agent), ""


def reddit_discussions(payload, source, earliest, today):
    data = json.loads(payload)
    listing = data.get("data", {}) if isinstance(data, dict) else {}
    posts = listing.get("children") if isinstance(listing, dict) else None
    if not isinstance(posts, list):
        raise ValueError("Unexpected Reddit listing")
    for record in posts:
        post = record.get("data") if isinstance(record, dict) and record.get("kind") == "t3" else None
        if not isinstance(post, dict) or post.get("stickied") or post.get("over_18") or post.get("removed_by_category"):
            continue
        if post.get("selftext") in ("[deleted]", "[removed]") or post.get("author") == "[deleted]":
            continue
        if str(post.get("subreddit", "")).casefold() != source.subreddit.casefold():
            continue
        try:
            published = datetime.fromtimestamp(post["created_utc"], timezone.utc).date()
        except (KeyError, OSError, OverflowError, TypeError, ValueError):
            continue
        title, body, link = (post.get(field, "") for field in ("title", "selftext", "permalink"))
        if all(isinstance(value, str) for value in (title, body, link)):
            yield discussion(title, body, published, link, source, earliest, today)


def poll(source, credentials, reddit_status, earliest, today):
    if source.subreddit and not credentials:
        return [], [], reddit_status
    try:
        if source.subreddit:
            token, agent = credentials
            request = Request(f"https://{REDDIT_HOST}/r/{source.subreddit}/new?limit=25&raw_json=1",
                              headers={"User-Agent": agent, "Accept": "application/json"})
            request.add_unredirected_header("Authorization", f"Bearer {token}")
            payload = read_response(request, REDDIT_HOST)
            records = list(reddit_discussions(payload, source, earliest, today))
        else:
            request = Request(source.feed, headers={"User-Agent": USER_AGENT,
                              "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
            payload = read_response(request, urlsplit(source.feed).hostname)
            records = list(rss_discussions(payload, source, earliest, today))
    except HTTPError as error:
        return [], [], f"Source returned HTTP {error.code}"
    except (OSError, ValueError, ET.ParseError):
        return [], [], "Source could not be read"
    return [row for row, _ in records if row], [row for _, row in records if row], ""


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", prefix=f".{path.name}.", delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load_state(path):
    if not path.exists():
        return {"sources": [], "discussions": []}
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or any(not isinstance(value.get(key), list) for key in ("sources", "discussions")):
        raise ValueError("Expected a discussion state object")
    return value


def prior_reddit_available(prior_source, now):
    previous = prior_source.get("last_success_at", "")
    try:
        age = now - datetime.fromisoformat(previous.replace("Z", "+00:00"))
        return timedelta(0) <= age <= REDDIT_OUTAGE_LIMIT
    except (AttributeError, TypeError, ValueError):
        return False


def collect(prior, now, earliest, today, limit):
    stamp = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    previous_sources = {row["name"]: row for row in prior["sources"]}
    source_status = []
    accepted = {}
    review = {}
    credentials, reddit_status = reddit_session()
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = [(source, pool.submit(poll, source, credentials, reddit_status, earliest, today)) for source in SOURCES]
        for source, future in pending:
            public, flagged, issue = future.result()
            previous = previous_sources.get(source.name, {})
            status = {"name": source.name, "url": source.page, "checked_at": stamp,
                      "status": "unavailable" if issue else "ok"}
            if issue and not source.subreddit:
                status["detail"] = issue
            if source.subreddit:
                last_success = previous.get("last_success_at") if issue else stamp
                if last_success:
                    status["last_success_at"] = last_success
            source_status.append(status)

            preserve = not source.subreddit or (bool(issue) and prior_reddit_available(previous, now))
            if preserve:
                for row in prior["discussions"]:
                    if row["source"] == source.name and (issue or earliest.isoformat() <= row["date"] <= today.isoformat()):
                        accepted.setdefault(row["url"], row)
            for row in public:
                accepted.setdefault(row["url"], row)
            for row in flagged:
                review.setdefault(row["url"], row)
            if issue:
                print(f"{source.name}: {issue}")
            else:
                print(f"{source.name}: {len(public)} eligible public threads")

    for link in review:
        accepted.pop(link, None)
    ordered = sorted(accepted.values(), key=lambda row: (row["date"], row["url"]), reverse=True)
    candidates = sorted(review.values(), key=lambda row: (row["date"], row["url"]), reverse=True)
    return {"checked_at": stamp, "sources": source_status, "discussions": ordered[:limit]}, candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PUBLIC_DATA)
    parser.add_argument("--review-file", type=Path, help="write private review links outside the site repository")
    parser.add_argument("--max-age-days", type=int, default=35)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    if args.max_age_days < 0 or args.limit < 1:
        parser.error("--max-age-days must be nonnegative and --limit must be positive")
    if args.review_file and (
        args.review_file.resolve().is_relative_to(SITE.resolve())
        or args.review_file.resolve() == args.output.resolve()
    ):
        parser.error("--review-file must be outside the site repository and distinct from --output")
    try:
        prior = load_state(args.output)
    except (OSError, ValueError):
        parser.error("could not load the prior public discussion state")

    now = datetime.now(timezone.utc)
    today = args.as_of or now.astimezone(ZoneInfo("America/Kentucky/Louisville")).date()
    published, candidates = collect(prior, now, today - timedelta(days=args.max_age_days), today, args.limit)
    write_json(args.output, published)
    if args.review_file:
        write_json(args.review_file, {"checked_at": published["checked_at"], "candidates": candidates})
    print(f"Published {len(published['discussions'])} public links; {len(candidates)} candidates require editorial review.")


if __name__ == "__main__":
    main()
