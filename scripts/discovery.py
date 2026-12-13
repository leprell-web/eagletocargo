"""Canonical URLs and search and feed discovery for the static publication."""

from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape
from itertools import chain
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit, urlunsplit
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as escape_xml

from edition import listing_day


RSS_FILE = "feed.xml"
SITEMAP_FILE = "sitemap.xml"
# Keep the identifiers existing subscribers saw before the custom-domain move.
RSS_GUID_BASES = {"https://eagletocargo.com/": "https://leprell-web.github.io/eagletocargo/"}
RSS_LIMIT = 30
SITEMAP_URL_LIMIT = 50_000
SITEMAP_INDEX_LIMIT = 50_000
SITEMAP_BYTE_LIMIT = 52_428_800
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
ATOM_NS = "http://www.w3.org/2005/Atom"
DC_NS = "http://purl.org/dc/elements/1.1/"
XML_HEADER = b'<?xml version="1.0" encoding="UTF-8"?>\n'
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
SITEMAP_SHARD = re.compile(r"sitemap-[1-9]\d*\.xml\Z")
GENERATED_ROBOTS = re.compile(r"Sitemap: https?://[^\s]+/sitemap\.xml\n?\Z")


def _encoded_path(value):
    pieces = [unquote(piece, errors="strict") for piece in value.strip("/").split("/")]
    if any(piece in {".", ".."} or "\\" in piece for piece in pieces):
        raise ValueError("Discovery URLs cannot contain relative path segments or backslashes")
    return "/".join(quote(piece, safe="") for piece in pieces)


def canonical_url(site_url, page_path="index.html"):
    """Map a site-relative output path to an absolute URL, preserving any project prefix."""
    if not site_url:
        return None

    base = urlsplit(site_url)
    if (base.scheme not in {"http", "https"} or not base.hostname or base.username is not None
            or base.password is not None or base.query or base.fragment or any(c.isspace() for c in base.netloc)):
        raise ValueError("SITE_URL must be an absolute HTTP(S) site address without credentials, a query or a fragment")
    host = base.hostname.encode("idna").decode("ascii")
    if ":" in host:
        host = f"[{host}]"
    if base.port is not None:
        host = f"{host}:{base.port}"

    page = str(page_path)
    if page.startswith("//") or "://" in page or "?" in page or "#" in page:
        raise ValueError("The output page path must be local to the site")
    path = _encoded_path(page)
    is_directory = not path or page.endswith("/")
    if path == "index.html" or path.endswith("/index.html"):
        path = path.removesuffix("index.html").rstrip("/")
        is_directory = True
    joined = "/".join(part for part in (_encoded_path(base.path), path) if part)
    return urlunsplit((base.scheme, host, f"/{joined}" + ("/" if joined and is_directory else ""), "", ""))


def dispatch_guid(site_url, page_path):
    base = canonical_url(site_url)
    return canonical_url(RSS_GUID_BASES.get(base, base), page_path)


def _xml_documents(root_tag, entry_tag, locations, count_limit, modified=None):
    header = XML_HEADER + f'<{root_tag} xmlns="{SITEMAP_NS}">\n'.encode()
    footer = f"</{root_tag}>\n".encode()
    fixed_size = len(header) + len(footer)
    contents = bytearray(header)
    count = 0
    for location in locations:
        if len(location) >= 2048:
            raise ValueError("A sitemap location exceeds the 2,048-character protocol limit")
        stamp = modified.get(location) if modified else None
        lastmod = f"<lastmod>{stamp}</lastmod>" if stamp else ""
        entry = f"  <{entry_tag}><loc>{escape_xml(location)}</loc>{lastmod}</{entry_tag}>\n".encode("utf-8")
        if fixed_size + len(entry) > SITEMAP_BYTE_LIMIT:
            raise ValueError("A sitemap location cannot fit in a single sitemap document")
        if count == count_limit or len(contents) + len(entry) + len(footer) > SITEMAP_BYTE_LIMIT:
            yield contents + footer
            contents = bytearray(header)
            count = 0
        contents.extend(entry)
        count += 1
    yield contents + footer


def _write_sitemap(output, base, pages, article_dates):
    locations = dict.fromkeys(canonical_url(base, path) for path in pages)
    if not locations:
        (output / SITEMAP_FILE).unlink(missing_ok=True)
        _remove_stale_shards(output)
        return False
    # Date precision is sufficient for crawlers. Section pages have no independently tracked change date.
    modified = {canonical_url(base, path): datetime.fromisoformat(stamp.replace("Z", "+00:00")).date().isoformat()
                for path, stamp in article_dates.items()}
    documents = _xml_documents("urlset", "url", locations, SITEMAP_URL_LIMIT, modified)
    first = next(documents)
    second = next(documents, None)
    names = set()
    if second is not None:
        for number, document in enumerate(chain((first, second), documents), start=1):
            name = f"sitemap-{number}.xml"
            (output / name).write_bytes(document)
            names.add(name)
        shard_locations = (canonical_url(base, f"sitemap-{number}.xml") for number in range(1, len(names) + 1))
        index = _xml_documents("sitemapindex", "sitemap", shard_locations, SITEMAP_INDEX_LIMIT)
        first = next(index)
        if next(index, None) is not None:
            raise ValueError("The archive requires more than one top-level sitemap index")
    (output / SITEMAP_FILE).write_bytes(first)
    _remove_stale_shards(output, names)
    return True


def _remove_stale_shards(output, keep=()):
    for entry in output.glob("sitemap-*.xml"):
        if SITEMAP_SHARD.fullmatch(entry.name) and entry.name not in keep and entry.is_file():
            entry.unlink()


def _xml_text(value):
    return INVALID_XML_TEXT.sub("", str(value or "")).strip()


def _original_url(value):
    url = _xml_text(value)
    try:
        source = urlsplit(url)
    except ValueError:
        return ""
    return url if (source.scheme in {"http", "https"} and source.hostname and source.username is None
                   and source.password is None and not any(c.isspace() for c in url)) else ""


def _publication_dates(value):
    try:
        published = datetime.fromisoformat(_xml_text(value).replace("Z", "+00:00"))
    except ValueError:
        return None, None
    offset = published.utcoffset()
    if offset is None:
        return published.date(), None
    rfc_date = published.astimezone(timezone.utc) if offset.total_seconds() % 60 else published
    return published.date(), format_datetime(rfc_date)


def _feed_items(base, dispatches, today):
    eligible = []
    for path, dispatch in dispatches:
        title = _xml_text(dispatch.get("title"))
        source = _xml_text(dispatch.get("source"))
        original = _original_url(dispatch.get("url"))
        if not title or not source or not original:
            continue
        try:
            source_date = date.fromisoformat(dispatch.get("date", ""))
            day = date.fromisoformat(listing_day(dispatch))
        except (TypeError, ValueError):
            continue
        if source_date <= today and day <= today:
            link = canonical_url(base, path)
            eligible.append((day, link, path, title, source, original, dispatch))
    seen = set()
    for item in sorted(eligible, key=lambda item: item[0], reverse=True):
        link = item[1]
        if link in seen:
            continue
        seen.add(link)
        yield item
        if len(seen) == RSS_LIMIT:
            break


def _write_feed(output, base, dispatches, today):
    ET.register_namespace("atom", ATOM_NS)
    ET.register_namespace("dc", DC_NS)
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "EagletoCargo dispatches"
    ET.SubElement(channel, "link").text = canonical_url(base)
    ET.SubElement(channel, "description").text = "Cargo airline reporting, fleet and route news, and pilot hiring."
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, f"{{{ATOM_NS}}}link", {
        "href": canonical_url(base, RSS_FILE), "rel": "self", "type": "application/rss+xml",
    })
    for day, link, path, title, source, original, dispatch in _feed_items(base, dispatches, today):
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = title
        ET.SubElement(item, "link").text = link
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = dispatch_guid(base, path)
        summary = _xml_text(dispatch.get("summary"))
        publication_date, pub_date = _publication_dates(dispatch.get("published_at")) if summary else (day, None)
        if pub_date:
            ET.SubElement(item, "pubDate").text = pub_date
        if publication_date:
            ET.SubElement(item, f"{{{DC_NS}}}date").text = publication_date.isoformat()
        if source == "EagletoCargo" and summary:
            description = escape(summary)
        else:
            source_label = _xml_text(dispatch.get("source_date_label")) or "Source dated"
            attribution = f'<a href="{escape(original, quote=True)}">{escape(source)}</a> · {escape(source_label)} {dispatch["date"]}'
            description = f"{escape(summary)}<br>{attribution}" if summary else f"Read the original at {attribution}"
        ET.SubElement(item, "description").text = description
    ET.ElementTree(root).write(output / RSS_FILE, encoding="utf-8", xml_declaration=True)


def _update_robots(output, sitemap=None):
    robots = output / "robots.txt"
    existing = robots.read_text(encoding="utf-8") if robots.is_file() else ""
    if GENERATED_ROBOTS.fullmatch(existing):
        if sitemap is None:
            robots.unlink()
        existing = ""
    if sitemap is not None:
        directive = f"Sitemap: {sitemap}"
        if directive not in existing.splitlines():
            prefix = existing.rstrip("\r\n") + "\n" if existing else ""
            robots.write_text(f"{prefix}{directive}\n", encoding="utf-8")


def write_discovery(output, site_url, indexable_files, dispatches, *, today=None, article_dates=None):
    """Write discovery files for explicitly indexed paths and dated, attributed dispatches."""
    output = Path(output)
    base = canonical_url(site_url)
    if base is None:
        (output / SITEMAP_FILE).unlink(missing_ok=True)
        (output / RSS_FILE).unlink(missing_ok=True)
        _remove_stale_shards(output)
        _update_robots(output)
        return

    output.mkdir(parents=True, exist_ok=True)
    has_sitemap = _write_sitemap(output, base, indexable_files, article_dates or {})
    _write_feed(output, base, dispatches, today or date.today())
    root_sitemap = canonical_url(base, SITEMAP_FILE) if has_sitemap and urlsplit(base).path == "/" else None
    _update_robots(output, root_sitemap)
