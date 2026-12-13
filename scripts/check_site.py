"""Check the generated publication before uploading it to Pages."""

import argparse
from collections import Counter, defaultdict
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

from analytics import STREAMS, loader_path
from discovery import dispatch_guid
from edition import edition_time, published_news
from short_links import short_links_for


ROOT = Path(__file__).resolve().parents[1]
LOCAL_BASE = "https://local.invalid"
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ARTICLE_TYPES = {"Article", "NewsArticle", "AnalysisNewsArticle", "BlogPosting", "Report"}
REQUIRED_META = {
    "description", "og:title", "og:description", "og:type", "og:site_name", "og:locale",
    "twitter:card", "twitter:site",
}
IMAGE_META = {"og:image", "og:image:secure_url", "twitter:image"}
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_URL = re.compile(r'''(?:url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*?))\s*\)|@import\s+(?:"([^"]+)"|'([^']+)'))''', re.IGNORECASE)


def css_urls(text):
    for match in CSS_URL.finditer(CSS_COMMENT.sub("", text)):
        yield next(value for value in match.groups() if value is not None)


def srcset_urls(text):
    # A data URL can contain commas before its descriptor. The browser separates
    # the URL from descriptors at whitespace, or at a trailing candidate comma.
    while text := text.lstrip(", \t\n\r\f"):
        url, *remaining = text.split(None, 1)
        yield url.rstrip(",")
        text = remaining[0] if remaining else ""
        if not url.endswith(","):
            text = text.partition(",")[2]


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.ids = Counter()
        self.anchors = set()
        self.headings = []
        self.title = []
        self.language = ""
        self.metadata = defaultdict(list)
        self.canonicals = []
        self.feeds = []
        self.references = []
        self.json_ld = []
        self.refreshes = []
        self.script_count = 0
        self.analytics_loaders = []
        self.capture = None
        self.buffer = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        line = self.getpos()[0]
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append((int(tag[1]), line))
        if tag == "html":
            self.language = attrs.get("lang") or ""
        if attrs.get("id"):
            self.ids[attrs["id"]] += 1
        if tag == "a" and attrs.get("name"):
            self.anchors.add(attrs["name"])
        if tag == "meta":
            key = (attrs.get("name") or attrs.get("property") or "").lower()
            value = attrs.get("content") or ""
            self.metadata[key].append(value)
            if (attrs.get("http-equiv") or "").lower() == "refresh":
                self.refreshes.append(value)
            if key in IMAGE_META:
                self.references.append((line, f"meta {key}", value, "image"))
        if tag == "link":
            rel = set((attrs.get("rel") or "").lower().split())
            if "canonical" in rel:
                self.canonicals.append(attrs.get("href") or "")
            if "alternate" in rel and attrs.get("type") in {"application/rss+xml", "application/atom+xml"}:
                self.feeds.append(attrs.get("href") or "")
        if tag == "script":
            self.script_count += 1
            if "data-measurement-id" in attrs:
                self.analytics_loaders.append(attrs)
        if tag == "base":
            self.references.append((line, "base href", attrs.get("href") or "", "base"))
        if tag == "title" or tag == "style" or (tag == "script" and attrs.get("type") == "application/ld+json"):
            self.capture = tag
            self.buffer = []
        for attribute in ("href", "src", "action", "poster"):
            if attribute not in attrs or tag == "base":
                continue
            kind = "asset"
            if tag in {"a", "area"}:
                kind = "link"
            elif tag in {"img", "image", "source"} or attribute == "poster":
                kind = "image"
            self.references.append((line, f"{tag} {attribute}", attrs[attribute] or "", kind))
        for value in srcset_urls(attrs.get("srcset") or ""):
            self.references.append((line, f"{tag} srcset", value, "image"))
        for value in css_urls(attrs.get("style") or ""):
            self.references.append((line, f"{tag} inline CSS", value, "css"))

    def handle_data(self, data):
        if self.capture:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if self.capture != tag:
            return
        value = "".join(self.buffer).strip()
        if tag == "title":
            self.title.append(value)
        elif tag == "script":
            self.json_ld.append(value)
        else:
            for url in css_urls(value):
                self.references.append((self.getpos()[0], "style URL", url, "css"))
        self.capture = None

    def robot_tokens(self, key="robots"):
        return {word.lower() for value in self.metadata[key] for word in re.split(r"[,\s]+", value) if word}


def schema_nodes(raw):
    def reject_constant(value):
        raise ValueError(f"invalid JSON value {value}")

    tree = json.loads(raw, parse_constant=reject_constant)
    if not isinstance(tree, dict) or tree.get("@context") not in ("https://schema.org", "http://schema.org", "https://schema.org/"):
        raise ValueError("expected a JSON-LD object with a schema.org context")
    nodes = tree.get("@graph", [tree])
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("JSON-LD @graph must be a nonempty list")
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("JSON-LD graph node must be an object")
        types = node.get("@type")
        if isinstance(types, str):
            types = [types]
        if not isinstance(types, list) or not types or not all(isinstance(kind, str) and kind for kind in types):
            raise ValueError("each JSON-LD graph node must declare a schema type")
        for kind in types:
            yield kind.rsplit("/", 1)[-1], node


class SiteCheck:
    def __init__(self, dist, base):
        self.dist = dist.resolve()
        self.base = base.rstrip("/")
        self.location = urlsplit(self.base or LOCAL_BASE)
        self.prefix = unquote(self.location.path)
        self.pages = {}
        self.page_links = defaultdict(set)
        self.errors = []
        self.internal_links = 0

    def error(self, source, detail):
        self.errors.append(f"{source}: {detail}")

    def public_url(self, file):
        suffix = file[:-len("index.html")] if file == "index.html" or file.endswith("/index.html") else file
        return (self.base or LOCAL_BASE) + "/" + quote(suffix, safe="/")

    def internal_file(self, url):
        path = unquote(url.path)
        if self.prefix and path != self.prefix and not path.startswith(self.prefix + "/"):
            return None
        path = path[len(self.prefix):]
        target = (self.dist / path.lstrip("/")).resolve()
        if not target.is_relative_to(self.dist):
            return None
        if target.is_dir():
            target /= "index.html"
        return target

    def check_reference(self, file, line, attribute, value, kind):
        source = f"{file}:{line}"
        value = value.strip()
        if kind == "base":
            self.error(source, "a base element would make relative links nonportable")
            return
        if not value and kind != "link":
            self.error(source, f"empty {attribute}")
            return
        if any(ord(character) < 32 for character in value) or "\\" in value:
            self.error(source, f"invalid character in {attribute}: {value!r}")
            return
        try:
            original = urlsplit(value)
            target_url = urlsplit(urljoin(self.public_url(file), value))
        except ValueError:
            self.error(source, f"invalid {attribute}: {value!r}")
            return
        if original.scheme in {"mailto", "tel"} and kind == "link":
            return
        if original.scheme == "data" and kind in {"css", "image"} and re.match(r"^data:image/", value, re.IGNORECASE):
            return
        if target_url.scheme not in {"https", "http"}:
            self.error(source, f"disallowed scheme in {attribute}: {value!r}")
            return
        if target_url.username is not None or target_url.password is not None:
            self.error(source, f"credentials are not allowed in {attribute}")
            return
        if not target_url.netloc:
            self.error(source, f"invalid web URL in {attribute}: {value!r}")
            return
        if target_url.netloc.lower() != self.location.netloc.lower():
            return
        target = self.internal_file(target_url)
        if target is None:
            if original.netloc and kind == "link":
                return  # An explicitly absolute link may point to a sibling site on GitHub Pages.
            self.error(source, f"{attribute} leaves the deployment path: {value!r}")
            return
        if not target.is_file() or (target_url.path.endswith("/") and target.name != "index.html"):
            self.error(source, f"missing {attribute} target: {value!r}")
            return
        self.internal_links += 1
        relative = target.relative_to(self.dist).as_posix()
        if kind == "link" and relative in self.pages:
            self.page_links[file].add(relative)
        fragment = unquote(target_url.fragment).partition(":~:")[0]
        if fragment and relative in self.pages:
            document = self.pages[relative]
            if fragment not in document.ids and fragment not in document.anchors and fragment.lower() != "top":
                self.error(source, f"missing fragment #{fragment} in {relative}")

    def check_document(self, file, page, source_only):
        if page.refreshes:
            self.error(file, "unexpected HTML refresh on an editorial page")
        h1_count = sum(level == 1 for level, _ in page.headings)
        if h1_count != 1:
            self.error(file, f"expected one h1, found {h1_count}")
        previous = 0
        for level, line in page.headings:
            if level > previous + 1:
                self.error(f"{file}:{line}", f"h{level} skips a heading level")
            previous = level
        if len(page.title) != 1 or not page.title[0] or not page.language.strip():
            self.error(file, "expected one nonempty title and an html lang attribute")
        for identifier, count in page.ids.items():
            if count > 1:
                self.error(file, f"duplicate id {identifier!r}")
        stream = STREAMS.get(self.public_url("index.html"))
        if stream:
            if not re.fullmatch(r"G-[A-Z0-9]+", stream):
                self.error(file, "invalid GA4 measurement ID")
            expected_loader = urljoin(self.public_url("index.html"), loader_path())
            valid_loaders = [loader for loader in page.analytics_loaders
                             if loader["data-measurement-id"] == stream
                             and loader.get("data-site-url") == self.public_url("index.html")
                             and urljoin(self.public_url(file), loader.get("src", "")) == expected_loader
                             and "defer" in loader]
            if len(valid_loaders) != 1 or len(page.analytics_loaders) != 1 or "analytics-consent" not in page.ids:
                self.error(file, "expected one first-party Analytics loader and reader preference controls")
        elif page.analytics_loaders:
            self.error(file, "an Analytics loader is configured outside a registered publication")
        required = REQUIRED_META | ({"og:url"} if self.base else set())
        for key in sorted(required):
            values = page.metadata[key]
            if len(values) != 1 or not values[0].strip():
                self.error(file, f"expected one nonempty {key} meta tag")
        if self.base:
            expected = self.public_url(file)
            if page.canonicals != [expected] or page.metadata["og:url"] != [expected]:
                self.error(file, f"canonical and og:url must both be {expected}")
            if len(page.feeds) != 1 or urljoin(expected, page.feeds[0]) != self.public_url("feed.xml"):
                self.error(file, "expected RSS feed autodiscovery for feed.xml")
        elif page.canonicals or page.metadata["og:url"] or page.feeds:
            self.error(file, "discovery URLs require a production SITE_URL")

        robots = page.robot_tokens()
        googlebot = page.robot_tokens("googlebot")
        noindex = bool({"noindex", "none"} & (robots | googlebot))
        if source_only and (not {"noindex", "follow"} <= robots or {"nofollow", "none", "index"} & (robots | googlebot)):
            self.error(file, "source-only dispatch must have robots noindex,follow")
        if not source_only and noindex:
            self.error(file, "editorial page is unexpectedly noindex")

        nodes = []
        for raw in page.json_ld:
            try:
                nodes.extend(schema_nodes(raw))
            except ValueError as error:
                self.error(file, f"invalid JSON-LD: {error}")
        types = {kind for kind, _ in nodes}
        if self.base and not source_only and not types:
            self.error(file, "indexable page has no JSON-LD")
        if source_only and types & ARTICLE_TYPES:
            self.error(file, "source-only dispatch includes article structured data")
        if "JobPosting" in types:
            self.error(file, "hiring coverage must not use JobPosting structured data")
        if file == "hiring.html" and (types & ARTICLE_TYPES or (self.base and "CollectionPage" not in types)):
            self.error(file, "the hiring tracker must use CollectionPage, without article markup")
        if self.base and file.startswith("stories/") and not source_only and "NewsArticle" not in types:
            self.error(file, "editorial dispatch has no NewsArticle structured data")
        if self.base and file.startswith("rumors/") and ("Article" not in types or "NewsArticle" in types):
            self.error(file, "Rumor Desk feature must use Article structured data")
        if self.base and file == "index.html" and (
            "WebSite" not in types or not {"WebPage", "CollectionPage"} & types
            or not {"Organization", "NewsMediaOrganization"} & types
        ):
            self.error(file, "the front page needs WebSite, Organization and WebPage structured data")
        reported_type = "article" if types & ARTICLE_TYPES else "website"
        if self.base and page.metadata["og:type"] != [reported_type]:
            self.error(file, f"og:type must be {reported_type} for this page")
        for kind, node in nodes:
            if self.base and (kind.endswith("Page") or kind in ARTICLE_TYPES) and node.get("url") != self.public_url(file):
                self.error(file, f"{kind} structured data URL does not match this page's canonical")
            for field in ("logo", "image", "publishingPrinciples", "correctionsPolicy"):
                values = node.get(field, [])
                if isinstance(values, str):
                    values = [values]
                if isinstance(values, list):
                    for value in values:
                        if isinstance(value, str):
                            self.check_reference(file, 1, f"JSON-LD {field}", value, "asset")

    def check_short_link(self, file, page, target):
        if page.refreshes != [f"0; url={target}"]:
            self.error(file, "expected an immediate refresh to the tracked article URL")
        anchors = [value for _, attribute, value, _ in page.references if attribute == "a href"]
        if anchors != [target]:
            self.error(file, "expected a direct fallback anchor to the same tracked article URL")
        if page.robot_tokens() != {"noindex", "follow"} or "index" in page.robot_tokens("googlebot"):
            self.error(file, "short link must have robots noindex,follow")
        if page.script_count or page.canonicals or page.feeds:
            self.error(file, "short link must not load scripts or declare an editorial canonical or feed")

    def sitemap_urls(self, file="sitemap.xml", allow_index=True):
        try:
            root = ET.parse(self.dist / file).getroot()
        except (ET.ParseError, OSError) as error:
            self.error(file, f"could not read sitemap: {error}")
            return []
        if allow_index and root.tag == f"{SITEMAP_NS}sitemapindex":
            urls = []
            for entry in root.findall(f"{SITEMAP_NS}sitemap/{SITEMAP_NS}loc"):
                location = (entry.text or "").strip()
                match = re.fullmatch(re.escape(self.base) + r"/(sitemap-\d+\.xml)", location)
                if not match:
                    self.error(file, f"invalid sitemap chunk URL: {location!r}")
                    continue
                urls.extend(self.sitemap_urls(match[1], allow_index=False))
            return urls
        if root.tag != f"{SITEMAP_NS}urlset":
            self.error(file, "expected a sitemap urlset")
            return []
        return [(entry.findtext(f"{SITEMAP_NS}loc") or "").strip() for entry in root.findall(f"{SITEMAP_NS}url")]

    def check_discovery(self, indexable, stories):
        urls = Counter(self.sitemap_urls())
        for missing in sorted(indexable - urls.keys()):
            self.error("sitemap.xml", f"missing indexable URL {missing}")
        for extra in sorted(urls.keys() - indexable):
            self.error("sitemap.xml", f"unexpected URL {extra!r}")
        for duplicate in sorted(url for url, count in urls.items() if count > 1):
            self.error("sitemap.xml", f"duplicate URL {duplicate}")
        robots = self.dist / "robots.txt"
        if not self.prefix:
            if not robots.is_file() or f"Sitemap: {self.public_url('sitemap.xml')}" not in robots.read_text(encoding="utf-8").splitlines():
                self.error("robots.txt", "missing absolute Sitemap directive for the host-root edition")
        try:
            feed = ET.parse(self.dist / "feed.xml").getroot()
        except (ET.ParseError, OSError) as error:
            self.error("feed.xml", f"could not read RSS feed: {error}")
            return
        channel = feed.find("channel") if feed.tag == "rss" else None
        if channel is None or channel.findtext("link") != self.public_url("index.html"):
            self.error("feed.xml", "expected an RSS channel linked to the canonical front page")
            return
        rss_paths = set(stories) | {file for file in self.pages if file.startswith("rumors/")}
        expected = {self.public_url(file): dispatch_guid(self.base, file) for file in rss_paths}
        seen = set()
        for item in channel.findall("item"):
            link = item.findtext("link") or ""
            guid = item.find("guid")
            if link not in expected or guid is None or guid.text != expected[link] or guid.get("isPermaLink", "true") != "true":
                self.error("feed.xml", f"item needs its canonical link and stable dispatch GUID: {link!r}")
            if link in seen:
                self.error("feed.xml", f"duplicate item URL {link!r}")
            if not (item.findtext("title") or "").strip():
                self.error("feed.xml", f"missing item title for {link!r}")
            seen.add(link)
        if expected and not seen:
            self.error("feed.xml", "no dispatches in RSS channel")

    def run(self, news_file):
        with news_file.open(encoding="utf-8") as file:
            news = published_news(json.load(file), edition_time())
        short_links = short_links_for(news)
        stories = {f"stories/{quote(row['slug'], safe='')}.html": bool((row.get("summary") or "").strip()) for row in news}
        if len(stories) != len(news):
            self.error(news_file, "more than one dispatch uses the same permalink")
        for path in sorted(self.dist.rglob("*.html")):
            self.pages[path.relative_to(self.dist).as_posix()] = Document(path.read_text(encoding="utf-8"))
        if "index.html" not in self.pages:
            self.error(self.dist, "missing built front page index.html")
        if "404.html" not in self.pages:
            self.error(self.dist, "missing not-found page")
        for file in sorted(stories.keys() - self.pages.keys()):
            self.error(file, "dispatch present in news data is missing from the edition")
        for file in sorted(short_links.keys() - self.pages.keys()):
            self.error(file, "configured short link is missing from the edition")
        for file, page in self.pages.items():
            if file.startswith("stories/") and file not in stories:
                self.error(file, "dispatch is absent from current news data; check for stale build files")
            if file in short_links:
                self.check_short_link(file, page, short_links[file])
            elif file == "404.html":
                if "noindex" not in page.robot_tokens() or page.refreshes or page.canonicals:
                    self.error(file, "the not-found page must stay out of search and must not redirect")
                if any(not value.startswith("/") for _, _, value, _ in page.references):
                    self.error(file, "not-found page links must work from any depth")
            else:
                self.check_document(file, page, stories.get(file) is False)
            for reference in page.references:
                self.check_reference(file, *reference)
        for file in sorted(self.dist.rglob("*.css")):
            for value in css_urls(file.read_text(encoding="utf-8")):
                self.check_reference(file.relative_to(self.dist).as_posix(), 1, "CSS URL", value, "css")
        if self.base:
            indexable = {self.public_url(file) for file in self.pages
                         if file != "404.html" and file not in short_links and stories.get(file) is not False}
            self.check_discovery(indexable, stories)
        elif any((self.dist / file).is_file() for file in ("sitemap.xml", "feed.xml")):
            self.error(self.dist, "discovery files are present in a build without SITE_URL")

        reachable = {"index.html"}
        pending = ["index.html"]
        while pending:
            destination = pending.pop()
            unseen = self.page_links[destination] - reachable
            reachable.update(unseen)
            pending.extend(unseen)
        # Headline-only permalinks survive for shared links and RSS subscribers.
        # The on-site listings now point those readers straight to the publisher.
        source_only = {file for file, has_copy in stories.items() if not has_copy}
        for file in sorted(self.pages.keys() - reachable - short_links.keys() - source_only - {"404.html"}):
            self.error(file, "page cannot be reached through internal links from the front page")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.environ.get("SITE_URL", ""), help="deployment URL (defaults to SITE_URL)")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist", help="generated site directory")
    parser.add_argument("--news-data", type=Path, default=ROOT / "data" / "news.json", help="news data used for the edition")
    arguments = parser.parse_args()
    try:
        site = SiteCheck(arguments.dist, arguments.base_url)
        if site.location.scheme not in {"http", "https"} or not site.location.hostname or any(
            (site.location.query, site.location.fragment, site.location.username, site.location.password)
        ):
            parser.error("base URL must be an absolute HTTP(S) URL without credentials, query or fragment")
        site.run(arguments.news_data)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Could not validate site: {error}\n")
    if site.errors:
        print("\n".join(site.errors), file=sys.stderr)
        print(f"Site validation failed with {len(site.errors)} problem(s).", file=sys.stderr)
        return 1
    print(f"Validated {len(site.pages)} pages and {site.internal_links} internal references.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
