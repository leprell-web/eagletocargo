"""Build the EagletoCargo publication as a portable static site."""
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from html import escape as e
import json
import os
from pathlib import Path
import re
import shutil
from urllib.parse import quote, urlencode, urlsplit

from analytics import analytics_controls, privacy_note
from careers import guides_page, hiring_page, hiring_teaser
from carriers import directory_page
from discovery import RSS_FILE, SITEMAP_FILE, canonical_url, write_discovery
from markets import markets_page
from edition import edition_time, listing_day, published_news
from metadata import page_metadata
from rumor_desk import rumor_article_page, rumor_desk_page, rumor_features, rumor_url
from short_links import write_short_links

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
SHELL_ASSETS = {name: f"assets/{name}?v={sha256((ROOT / 'assets' / name).read_bytes()).hexdigest()[:12]}"
               for name in ("site.css", "site.js")}
BASE = os.environ.get("SITE_URL", "").rstrip("/")
CONTACT_EMAIL = "admin@eagletocargo.com"
NOW = edition_time()
DESKS = {"us": "U.S. carriers", "world": "International", "industry": "Industry & tech"}
DESK_TITLES = {"us": "U.S. cargo airline news", "world": "International cargo airline news",
               "industry": "Air freight industry and technology", "ups": "UPS Watch and UPS Airlines news"}
NAV = [("index", "Front page"), ("originals", "Originals"), *DESKS.items(), ("hiring", "Pilot hiring"), ("guides", "Career guides"), ("markets", "Markets & posts"), ("rumors", "Rumor Desk")]
PHOTOS = {
    "ana": ("An ANA Cargo Boeing 767 at Narita International Airport, June 2026.", "Liam Thompson", "JA605F.jpg", "4.0"),
    "atlas": ("An Atlas Air 747-8F taxis at Huntsville, May 2017.", "formulanone", "Atlas_Air_N854GT_Boeing_747-8F_(34448998950).jpg", "2.0"),
    "ups": ("A UPS 747-8F on approach to Sydney, March 2025.", "Windmemories", "20250307_Boeing_747-8F_of_UPS_(N617UP)_on_final_approach_at_SYD.jpg", "4.0"),
    "fedex": ("A FedEx 777F taxis at Sydney, April 2025.", "Windmemories", "20250402_Boeing_777-F_of_FedEx_Express_(N875FD)_taxiing_at_SYD.jpg", "4.0"),
    "cathay": ("A Cathay Pacific freighter departs Hong Kong, May 2014.", "Windmemories", "A_Cathay_Pacific_Boeing_747F_(B-LJI)_taking_off_from_HKG.jpg", "4.0"),
}
HOME_DESC = "Cargo airline news from U.S. and international carriers, with fleet orders, freighter routes, pilot hiring requirements and interview guides."
NEWS = sorted(published_news(json.loads((ROOT / "data/news.json").read_text()), NOW), key=listing_day, reverse=True)
CARRIER_PHOTOS = {"UPS Airlines": "ups", "Atlas Air": "atlas", "FedEx": "fedex", "Cathay Cargo": "cathay",
                  "ANA Cargo": "ana"}


RECRUITING = re.compile(
    r"\b(?:hiring|recruiting|recruitment|vacanc(?:y|ies)|job openings?|now accepting applications)\b"
    r"|\b(?:pilot|first officer|captain) applications?\b", re.IGNORECASE
)


def front_page_lead(rows, today):
    eligible = [row for row in rows if listing_day(row) <= today.isoformat()
                and row["topic"] not in {"Hiring", "Pilot hiring"}
                and not RECRUITING.search(row["title"])]
    for row in eligible:
        if row.get("lead_through", "") >= today.isoformat() and (today - date.fromisoformat(listing_day(row))).days <= 7:
            return row
    return max(eligible, key=lambda row: (listing_day(row), row["source"] == "EagletoCargo"),
               default=None)


def group_coverage(rows):
    # Each group lists reports on one verified event, preferred coverage first.
    available = {row["slug"] for row in rows}
    duplicates = set()
    for group in json.loads((ROOT / "data/coverage-groups.json").read_text()):
        present = [slug for slug in group if slug in available]
        duplicates.update(present[1:])
    return [row for row in rows if row["slug"] not in duplicates]


FRONT_NEWS = group_coverage(NEWS)
LEAD = front_page_lead(FRONT_NEWS, NOW.date())


def format_date(iso, short=False):
    day = date.fromisoformat(iso)
    return f"{day:%b} {day.day}" + ("" if short and day.year == NOW.year else f", {day.year}")


def editorial_time(iso):
    if len(iso) == 10:
        label = format_date(iso)
    else:
        stamp = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(NOW.tzinfo)
        hour = stamp.strftime("%I").lstrip("0")
        label = f'{format_date(stamp.date().isoformat())}, {hour}:{stamp:%M %p %Z}'
    return f'<time datetime="{e(iso)}">{label}</time>'


def story_url(row):
    return "stories/" + quote(row["slug"], safe="") + ".html"


def reading_url(row, pre=""):
    return pre + story_url(row) if row["summary"].strip() else row["url"]


def share_on_x(title, article_url, label="Share on X"):
    if not article_url:
        return ""
    campaign = urlencode({"utm_source": "x", "utm_medium": "social", "utm_campaign": "eagletocargo"})
    intent = urlencode({"text": title, "url": f"{article_url}?{campaign}"})
    return f'<a class="textlink" href="https://twitter.com/intent/tweet?{e(intent)}">{e(label)}</a>'


def story_date(row, short=False):
    day = listing_day(row)
    return f'<time datetime="{e(day)}">{format_date(day, short)}</time>'


def page(file, title, body, active=None, *, desc, photo=None, preview_image=None, page_type="WebPage",
         indexable=True, article=None, trail=(), browser_title=None):
    pre = "../" if "/" in file else ""
    home_link = (pre or "./") if BASE else pre + "index.html"
    links = []
    for key, label in NAV:
        href = home_link if key == "index" else f"{pre}{key}.html"
        current = ' aria-current="page"' if file == key + ".html" else (' aria-current="location"' if key == active else '')
        links.append(f'<li><a href="{href}"{current}>{e(label)}</a></li>')
    url = canonical_url(BASE, file)
    home_url = canonical_url(BASE, "index.html")
    image = (f"{BASE}/assets/{photo}.jpg", PHOTOS[photo][0]) if photo and BASE else preview_image
    metadata = page_metadata(home_url, url, title, desc, page_type, indexable, image,
                             article, trail, f"{BASE}/{RSS_FILE}")
    discovery_links = (f'<a href="{pre}{RSS_FILE}">RSS feed</a><a href="{pre}{SITEMAP_FILE}">Sitemap</a>' if BASE else "")
    careers_css = f'<link rel="stylesheet" href="{pre}assets/careers.css">' if active in {"index", "hiring", "guides"} else ""
    section_css = f'<link rel="stylesheet" href="{pre}assets/rumors.css">' if active == "rumors" else ""
    analytics_head, preferences, consent = analytics_controls(home_url, pre)
    heading = (browser_title or title) + " | EagletoCargo" if title != "EagletoCargo" else title + " | Cargo airline news"
    html = f'''<!doctype html>
<html lang="en-US"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(heading)}</title>{metadata}
<link rel="icon" href="{pre}assets/favicon.svg" type="image/svg+xml" sizes="any"><link rel="stylesheet" href="{pre}{SHELL_ASSETS['site.css']}">{careers_css}{section_css}{analytics_head}<script src="{pre}{SHELL_ASSETS['site.js']}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header class="mast"><div class="wrap mastrow"><a class="wordmark" href="{home_link}" aria-label="EagletoCargo front page"><span class="wing" aria-hidden="true"><i></i><i></i><i></i></span><span class="logotype">Eagle<em>to</em>Cargo</span></a>
<div class="mastdate"><time datetime="{NOW.date().isoformat()}">{NOW:%A, %B} {NOW.day}, {NOW.year}</time><span>Air freight news &amp; pilot careers</span></div></div></header>
<nav class="navshell" aria-label="Sections"><div class="wrap navrow"><button class="mobilemenu" type="button" aria-controls="section-links" aria-expanded="false">Sections</button><div class="mobile-quick"><a href="{pre}originals.html">Originals</a><a href="{pre}hiring.html">Pilot hiring</a></div><ul id="section-links" class="navlinks">{"".join(links)}</ul><a class="follow" href="https://x.com/EagletoCargo"><b aria-hidden="true">𝕏</b> @EagletoCargo</a></div></nav>
<main class="wrap sitecontent" id="main">{body}</main><footer class="foot"><div class="wrap"><b>EagletoCargo</b><div class="footlinks"><a href="{pre}carriers.html">Carrier directory</a><a href="{pre}ups.html">UPS Watch</a><a href="{pre}about.html">About &amp; sources</a><a href="mailto:{CONTACT_EMAIL}">Contact us</a>{discovery_links}<a href="https://x.com/EagletoCargo">@EagletoCargo on X</a>{preferences}</div></div></footer>{consent}</body></html>'''
    dest = OUT / file
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(html, encoding="utf-8")
    return file if indexable else None


PHOTO_HEIGHTS = {"ana": 967, "atlas": 966, "cathay": 966, "fedex": 966, "ups": 968}
PHOTO_SIZES = {
    "lead": "(max-width: 730px) 92vw, (max-width: 1390px) 50vw, 690px",
    "story": "(max-width: 920px) 92vw, 840px",
    "desk": "(max-width: 730px) min(92vw, 420px), (max-width: 1390px) 35vw, 470px",
}


def photo_block(key, pre="", href=None, placement="desk"):
    caption, author, _, _ = PHOTOS[key]
    srcset = ", ".join(f"{pre}assets/{key}-{w}.webp {w}w" for w in (480, 768, 960, 1450))
    loading = 'fetchpriority="high"' if placement in {"lead", "story"} else 'loading="lazy"'
    img = (f'<picture><source type="image/webp" srcset="{srcset}" sizes="{PHOTO_SIZES[placement]}">'
           f'<img src="{pre}assets/{key}.jpg" alt="{e(caption)}" width="1450" height="{PHOTO_HEIGHTS[key]}" {loading}></picture>')
    if href:
        img = f'<a class="photoframe" href="{e(href)}">{img}</a>'
    return f'<figure>{img}<figcaption>{e(caption)} <a href="{pre}about.html#{key}">{e(author)}</a></figcaption></figure>'


def illustration_block(art, pre="", href=None, *, lazy=False):
    loading = 'loading="lazy"' if lazy else 'fetchpriority="high"'
    img = (f'<img src="{pre}assets/{e(art["file"])}" width="{int(art["width"])}" '
           f'height="{int(art["height"])}" alt="{e(art["alt"])}" {loading}>')
    placement = "article-illustration"
    if href:
        img = f'<a class="photoframe" href="{e(href)}">{img}</a>'
        placement = "lead-illustration"
    return f'<figure class="{placement}">{img}<figcaption>{e(art["caption"])}</figcaption></figure>'


def illustration_preview(art):
    return (canonical_url(BASE, "assets/" + art["file"]), art["alt"]) if art and BASE else None


def wire_item(row, pre="", excerpt=False, heading="h3"):
    summary = f'<p class="excerpt">{e(row["summary"])}</p>' if excerpt and row["summary"] else ""
    attribution = e(row["source"])
    if row["summary"].strip() and row["source"] != "EagletoCargo":
        attribution = f'<a href="{e(row["url"])}">{attribution}</a>'
    return f'<article class="wire-item" data-newsdesk="{row["desk"]}"><div><{heading}><a href="{e(reading_url(row, pre))}">{e(row["title"])}</a></{heading}>{summary}<p>{attribution} · {e(row["topic"])}</p></div>{story_date(row, True)}</article>'


def wire_rows(rows, **options):
    return "".join(wire_item(row, **options) for row in rows)


def home():
    feature = LEAD
    ups_rows = [row for row in FRONT_NEWS if row["carrier"].startswith("UPS")]
    ups_panel = wire_rows([row for row in ups_rows if row != feature][:2])
    lead = ""
    if feature:
        art = feature.get("illustration")
        lead_image = feature.get("photo") or CARRIER_PHOTOS.get(feature["carrier"])
        feature_url = reading_url(feature)
        picture = ""
        if art:
            picture = illustration_block(art, href=feature_url)
        elif lead_image:
            picture = photo_block(lead_image, href=feature_url, placement="lead")
        summary = f'<p class="standfirst">{e(feature["summary"])}</p>' if feature["summary"] else ""
        read_label = "Read the article" if feature["source"] == "EagletoCargo" else "Read the brief"
        action = (f'<a class="textlink" href="{e(feature_url)}">{read_label}</a>' if summary else
                  f'<a class="textlink" href="{e(feature["url"])}">Read at {e(feature["source"])}</a>')
        lead = f'''<section class="lead{' lead-copy' if not picture else ''}">{picture}<div class="leadtext"><div class="slugline">{e(feature["topic"])}</div><h1><a href="{e(feature_url)}">{e(feature["title"])}</a></h1>{summary}<p class="byline">{e(feature["source"])}<span>·</span>{story_date(feature)}</p>{action}</div></section>'''
    selected = [r for r in FRONT_NEWS if r != feature]
    tabs = "".join(f'<button type="button" data-filter="{key}" aria-pressed="{str(key == "all").lower()}">{e(label)}</button>' for key,label in [("all","All desks"),*DESKS.items()])
    refresh_file = ROOT / "data" / "refresh.json"
    refreshed = ""
    if refresh_file.exists():
        run = datetime.fromisoformat(json.loads(refresh_file.read_text())["checked"]).astimezone(NOW.tzinfo)
        refreshed = f'<p class="byline">Last feed check · {run:%b} {run.day}, {run.year} · {run:%H:%M %Z}</p>'
    return f'''
{lead or '<h1 class="article-title">Cargo airline news</h1>'}
<div class="frontgrid"><section id="latest-dispatches"><div class="sectionhead"><h2>Latest dispatches</h2><a href="carriers.html">Carrier directory</a></div><div class="wiretabs" role="group" aria-label="Filter dispatches by desk">{tabs}</div>{wire_rows(selected[:30])}{refreshed}</section>
<aside><section class="asidebox"><h2>Pilot hiring</h2>{hiring_teaser()}<a href="hiring.html" class="textlink">See the full hiring tracker</a></section>
<section class="ups-pick"><h2>UPS Watch</h2>{ups_panel}<div class="ups-links"><a class="textlink" href="ups.html">All UPS coverage</a><a class="textlink" href="hiring.html#ups">UPS pilot hiring</a></div></section></aside></div>'''


def desk(key, intro, photo=None):
    is_ups = key == "ups"
    title = "UPS Watch" if is_ups else DESKS[key]
    rows = group_coverage([r for r in NEWS if (r["carrier"].startswith("UPS") if is_ups else r["desk"] == key)])
    aside = f'<aside>{photo_block(photo)}</aside>' if photo else ""
    if key == "us":
        industry = group_coverage([row for row in NEWS if row["desk"] == "industry"])
        latest_tech = next((row for row in industry if row["topic"] == "Technology"), None)
        picks = industry[:3]
        if latest_tech and latest_tech not in picks:
            picks.append(latest_tech)
        aside = f'<aside>{photo_block(photo)}<section class="related"><div class="sectionhead"><h2>Industry &amp; tech</h2></div>{wire_rows(picks)}<a class="textlink" href="industry.html">All industry coverage</a></section></aside>'
    if is_ups:
        aside = f'<aside>{photo_block(photo)}<p class="byline"><a class="textlink" href="hiring.html#ups">UPS pilot hiring and application requirements</a></p></aside>'
    directory = {"us": ("us", "Browse U.S. carriers"), "world": ("international", "Browse international carriers")}.get(key)
    directory_link = f' <a class="textlink" href="carriers.html#{directory[0]}">{directory[1]}</a>' if directory else ""
    markup = f'<div class="sectionpage"><h1>{e(title)}</h1><p class="intro">{e(intro)}{directory_link}</p><div class="deskgrid"><div class="desklist">{wire_rows(rows, excerpt=True, heading="h2")}</div>{aside}</div></div>'
    return page(key + ".html", DESK_TITLES[key], markup, key, desc=intro, photo=photo, page_type="CollectionPage")


def originals_page(features):
    originals = [row for row in NEWS if row["source"] == "EagletoCargo"]
    series = (
        ("safety-briefings", "Safety Briefings", [r for r in originals if r["topic"] == "Safety Briefing"], story_url),
        ("features", "Cargo features", [r for r in originals if r["topic"] != "Safety Briefing"], story_url),
        ("rumor-desk", "Rumor Desk analysis", features, rumor_url),
    )
    sections = []
    for anchor, label, rows, url_for in series:
        if not rows:
            continue
        cards = []
        for row in rows:
            art = row.get("illustration")
            image = ""
            if art:
                asset = Path(art["file"])
                width, height = int(art["width"]), int(art["height"])
                thumbnail = asset.with_name(f"{asset.stem}-480.jpg")
                if (ROOT / "assets" / thumbnail).is_file():
                    asset = thumbnail
                    width, height = 480, round(480 * height / width)
                image = (f'<img src="assets/{e(asset.as_posix())}" alt="" width="{width}" '
                         f'height="{height}" loading="lazy">')
            elif photo := row.get("photo"):
                image = (f'<img src="assets/{e(photo)}-480.webp" alt="" width="480" '
                         f'height="{round(480 * PHOTO_HEIGHTS[photo] / 1450)}" loading="lazy">')
            cards.append(f'<article class="original-card"><a href="{e(url_for(row))}">{image}'
                         f'<h3>{e(row["title"])}</h3></a><p>{e(row["summary"])}</p>{story_date(row)}</article>')
        sections.append(f'<section id="{anchor}" class="original-series"><h2>{label}</h2>'
                        f'<div class="original-grid">{"".join(cards)}</div></section>')
    intro = "Safety Briefings, stories from the cargo ramp, and a pilot’s take on the freight business."
    body = f'<div class="sectionpage"><h1>EagletoCargo originals</h1><p class="intro">{intro}</p>{"".join(sections)}</div>'
    return page("originals.html", "Cargo pilot Safety Briefings and original stories", body, "originals",
                desc=intro, page_type="CollectionPage")


def related_groups(rows):
    # Keep the newest candidates at each level of specificity. Four are enough
    # to present three related stories after excluding the current permalink.
    groups = defaultdict(list)
    for row in rows:
        for key in related_keys(row):
            if len(groups[key]) < 4:
                groups[key].append(row)
    return groups


def related_keys(row):
    desk, carrier, topic = row["desk"], row["carrier"], row["topic"]
    return ((desk, carrier, topic), (desk, carrier, None), (desk, None, topic), (desk, None, None))


def related_stories(row, groups):
    seen = {row["slug"]}
    for key in related_keys(row):
        for other in groups[key]:
            if other["slug"] not in seen:
                yield other
                seen.add(other["slug"])
                if len(seen) == 4:
                    return


def story(row, groups):
    deskname = DESKS[row["desk"]]
    title = e(row["title"])
    source = e(row["source"])
    summary = row["summary"].strip()
    path = story_url(row)
    peer_rows = related_stories(row, groups)
    # Only describe an article image when that image is also in the story.
    art = row.get("illustration")
    sections = row.get("sections", [])
    art_section = art.get("section") if art else None
    carrier_photo = None
    lead_photo = ""
    if art:
        if not any(section["heading"] == art_section for section in sections):
            lead_photo = illustration_block(art, "../")
    elif carrier_photo := row.get("photo"):
        lead_photo = photo_block(carrier_photo, "../", placement="story")
    preview_image = illustration_preview(art)
    original = row["source"] == "EagletoCargo"
    parent_file = row["desk"] + ".html"
    active = row["desk"]
    related_title = f"More from {deskname}"
    if original:
        active = "originals"
        safety = row["topic"] == "Safety Briefing"
        deskname = "Safety Briefings" if safety else "Cargo features"
        parent_file = "originals.html"
        peers = [r for r in NEWS if r["source"] == "EagletoCargo" and r["slug"] != row["slug"]]
        peers.sort(key=lambda r: (r["topic"] == "Safety Briefing") != safety)
        peer_rows = peers[:3]
        related_title = "More EagletoCargo originals"
    sources = row.get("sources", [])
    hiring_link = ""
    if row["topic"] in {"Pilot hiring", "Pilot staffing"}:
        carrier_id = {"UPS Airlines": "ups", "FedEx": "fedex", "Atlas Air": "atlas"}.get(row["carrier"])
        if carrier_id:
            hiring_link = f'<a class="textlink" href="../hiring.html#{carrier_id}">Current {e(row["carrier"])} hiring status and requirements</a>'
    article_url = canonical_url(BASE, path)
    share = share_on_x(row["title"], article_url)
    article = None
    byline = f'<p class="byline">Headline from {source}<span>·</span>{story_date(row)}</p>'
    if summary:
        published = row.get("published_at")
        edition = f'<span>·</span>Published {editorial_time(published)}' if published else ""
        updated = row.get("updated_at")
        if updated:
            edition += f'<span>·</span>Updated {editorial_time(updated)}'
        credit = "By" if original else "Brief by"
        byline = f'<p class="byline">{credit} <a rel="author" href="../about.html#publisher">EagletoCargo</a>{edition}</p>'
        article = {"@type": "NewsArticle", "headline": row["title"], "articleSection": deskname}
        if not original:
            byline += f'<p class="byline">{e(row.get("source_date_label", "Source dated"))} {story_date(row)}<span>·</span>{source}</p>'
            article.update(isBasedOn=row["url"], citation=row["url"])
        if sources:
            article["citation"] = [item["url"] for item in sources]
        if published:
            article["datePublished"] = published
        if updated:
            article["dateModified"] = updated
        if preview_image:
            article["image"] = preview_image[0]
        elif carrier_photo and BASE:
            article["image"] = f"{BASE}/assets/{carrier_photo}.jpg"
    paragraphs = [summary, *row.get("body", [])] if summary else []
    deck = ""
    if original and summary:
        deck = f'<p class="standfirst article-deck">{e(summary)}</p>'
        paragraphs = row.get("body", [])
    copy = "".join(f'<p class="articlebody">{e(p)}</p>' for p in paragraphs)
    for section in sections:
        copy += f'<h2 class="article-subhead">{e(section["heading"])}</h2>'
        if section["heading"] == art_section:
            copy += illustration_block(art, "../", lazy=True)
        copy += "".join(f'<p class="articlebody">{e(p)}</p>' for p in section["paragraphs"])
        if link := section.get("reader_link"):
            copy += f'<p class="articlebody"><a class="textlink" href="{e(link["url"])}">{e(link["label"])}</a></p>'
    if sources:
        citations = "".join(f'<li><a href="{e(item["url"])}">{e(item["label"])}</a></li>' for item in sources)
        copy += f'<section class="article-sources"><h2>Sources</h2><ul>{citations}</ul></section>'
    source_link = "" if original else f'<a class="textlink" href="{e(row["url"])}">Read the original at {source}</a>'
    parent_url = canonical_url(BASE, parent_file)
    if original:
        fragment = "#safety-briefings" if safety else "#features"
        parent_file += fragment
        if parent_url:
            parent_url += fragment
    trail = [("Front page", canonical_url(BASE, "index.html")), (deskname, parent_url),
             (row["title"], article_url)]
    front = "../" if BASE else "../index.html"
    markup = f'''<article class="brief"><nav class="crumb" aria-label="Breadcrumb"><a href="{front}">Front page</a> / <a href="../{parent_file}">{e(deskname)}</a></nav>
<div class="slugline">{e(row["topic"])}</div><h1 class="article-title">{title}</h1>{deck}{byline}
{lead_photo}{copy}
<div class="sourcebox">{source_link}{hiring_link}{share}</div>
<section class="related"><div class="sectionhead"><h2>{e(related_title)}</h2></div>{wire_rows(peer_rows,pre="../")}</section></article>'''
    return page(path, row["title"], markup, active, desc=summary or f'{row["title"]} — a linked headline from {row["source"]}.',
                photo=carrier_photo, preview_image=preview_image, indexable=bool(summary), article=article,
                trail=trail, browser_title=row.get("browser_title"))


def about():
    credits = []
    for key,(caption,author,file,version) in PHOTOS.items():
        url = "https://commons.wikimedia.org/wiki/File:" + quote(file)
        credits.append(f'<li id="{key}">{e(caption)} <a href="{url}">{e(author)}, via Wikimedia Commons</a>. Resized and cropped for display under <a href="https://creativecommons.org/licenses/by-sa/{version}/">CC BY-SA {version}</a>.</li>')
    return f'''<div class="sectionpage brief"><h1>About EagletoCargo</h1>
<p class="intro" id="publisher">EagletoCargo is an independent publication edited by a cargo pilot. It follows the airlines that move freight and the people who fly for them.</p>
<p>In the <a href="originals.html#safety-briefings">Safety Briefings</a>, I start with a question a crew might face on an ordinary trip. The Miami runway overruns raised one worth asking before landing. If the approach starts coming apart, what will the other pilot see, and when will they speak up? Each briefing links to the reports behind it.</p>
<div class="sectionhead"><h2 id="standards">How we cover cargo aviation</h2></div>
<p>The <a href="us.html">U.S.</a> and <a href="world.html">international</a> desks follow carriers by home market. We also cover freighter technology, regulation and cargo demand. Major developments from any desk can lead the front page. <a href="ups.html">UPS Watch</a> has a dedicated archive.</p>
<p>Our scheduled feed checks collect headlines from airline newsrooms, industry publications and public agencies. A linked headline names the original publisher and takes readers to its coverage. An EagletoCargo brief adds our own summary and a link to the underlying source. On a brief, “Published” is the date the piece first appeared here. The source date tells you when the underlying report appeared or when we checked a listing.</p>
<p>On the <a href="rumors.html">Rumor Desk</a>, we distinguish reader tips and forum discussions from announcements. A fleet comparison identifies the evidence for each option and what would settle the question.</p>
<div class="sectionhead related"><h2>Pilot hiring sources</h2></div>
<p>The <a href="hiring.html">hiring tracker</a> identifies the role, links to the carrier or pilot union, and gives the date we checked its status. A vacancy in a bid, an advertised opening and a published hiring target measure different things. We publish a planned hire count when a source gives a number and a timeframe.</p>
<div class="sectionhead related"><h2 id="corrections">Corrections and contact</h2></div>
<p>Use the <a href="hiring.html#report-correction">hiring correction form</a> to flag a closed listing, a changed minimum or an incorrect hiring figure. Include the carrier, the detail that changed and a source if you have one.</p>
<p>For general questions or news corrections, email <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a> or contact <a href="https://x.com/EagletoCargo">@EagletoCargo on X</a>. Include the story link with a correction. We check the underlying source and correct the original page so shared links still reach it.</p>
{privacy_note(canonical_url(BASE))}
<div class="sectionhead related"><h2>Photography</h2></div><ul class="creditlist">{"".join(credits)}</ul></div>'''


def analysis_page(feature):
    path = rumor_url(feature)
    front = "../" if BASE else "../index.html"
    body = rumor_article_page(feature, front)
    url = canonical_url(BASE, path)
    share = share_on_x(f'Rumor Desk | {feature["title"]}', url, "Share this question on X")
    if share:
        body += f'<p class="rumor-share">{share}</p>'
    sources = [*feature.get("sources", [])]
    for section in [*feature.get("body", []), *feature.get("sections", []), *feature.get("options", [])]:
        sources.extend(section.get("sources", []))
    article = {"@type": "Article", "genre": feature.get("genre", "Analysis"), "articleSection": "Rumor Desk",
               "headline": feature["title"], "datePublished": feature.get("published_at", feature["date"])}
    art = feature.get("illustration")
    preview_image = None
    if BASE and art:
        article["image"] = canonical_url(BASE, "assets/" + art["file"])
        preview_image = (article["image"], art["alt"])
    if feature.get("updated"):
        article["dateModified"] = feature["updated"]
    if sources:
        article["citation"] = list(dict.fromkeys(source["url"] for source in sources))
    trail = [("Front page", canonical_url(BASE)), ("Rumor Desk", canonical_url(BASE, "rumors.html")), (feature["title"], url)]
    return page(path, feature["title"], body, "rumors", desc=feature["summary"],
                preview_image=preview_image, article=article, trail=trail)


def write_not_found():
    # GitHub Pages serves this file at the missing URL, including nested paths.
    root = e(urlsplit(BASE).path.rstrip("/") + "/")
    html = f'''<!doctype html>
<html lang="en-US"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,follow"><title>Page not found | EagletoCargo</title>
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{root}{SHELL_ASSETS['site.css']}"></head>
<body><header class="mast"><div class="wrap mastrow"><a class="wordmark" href="{root}" aria-label="EagletoCargo front page"><span class="logotype">Eagle<em>to</em>Cargo</span></a></div></header>
<main class="wrap sitecontent"><div class="sectionpage brief"><h1>Page not found</h1>
<p>Looking for a story? Browse <a href="{root}originals.html">EagletoCargo originals</a> or check the <a href="{root}">latest cargo news</a>.</p>
<p>For openings and application links, visit the <a href="{root}hiring.html">pilot hiring tracker</a>.</p></div></main></body></html>'''
    (OUT / "404.html").write_text(html, encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", OUT / "assets", dirs_exist_ok=True)
    (OUT / ".nojekyll").touch()
    write_not_found()
    home_art = LEAD.get("illustration") if LEAD else None
    home_photo = None
    if LEAD and not home_art:
        home_photo = LEAD.get("photo") or CARRIER_PHOTOS.get(LEAD["carrier"])
    features = rumor_features()
    indexable = [
        page("index.html", "EagletoCargo", home(), "index", desc=HOME_DESC, page_type="CollectionPage",
             photo=home_photo, preview_image=illustration_preview(home_art)),
        originals_page(features),
        desk("us", "Fleet, network and operating news from U.S. cargo carriers, including FedEx, UPS Airlines and Atlas Air.", "fedex"),
        desk("world", "Freighter fleets, cargo routes and airline news from international operators including Emirates SkyCargo, Cathay Cargo and Lufthansa Cargo.", "cathay"),
        desk("industry", "Air freight demand, freighter technology, trade and regulation across the cargo airline industry."),
        desk("ups", "Fleet deliveries, pilot staffing, air hubs and network changes at UPS Airlines.", "ups"),
        page("carriers.html", "Cargo airline directory", directory_page(NEWS, reading_url), page_type="CollectionPage",
             desc="Find U.S. and international cargo airlines, the markets they serve, their official sites and recent EagletoCargo coverage."),
        page("hiring.html", "Cargo airline pilot hiring tracker", hiring_page(), "hiring", page_type="CollectionPage",
             desc="Check cargo pilot openings, reported hiring plans, application links and published first officer requirements by carrier. Each profile gives its source and verification date."),
        page("guides.html", "Pilot resumes and airline interviews", guides_page(), "guides",
             desc="Prepare a cargo pilot resume and logbook, practice technical and behavioral interviews, and find independent airline interview preparation resources."),
        page("markets.html", "Cargo airline stocks and corporate posts", markets_page(), "markets",
             desc="Compare publicly traded cargo carriers and their parent companies, track relative share price changes, and read company releases and official posts."),
        page("rumors.html", "Cargo airline Rumor Desk", rumor_desk_page(), "rumors", page_type="CollectionPage",
             desc="Follow open questions about cargo fleets and pilot hiring, with links to public discussions and sourced analysis of the evidence."),
        page("about.html", "About EagletoCargo, sources and corrections", about(), page_type="AboutPage",
             desc="How EagletoCargo selects cargo news, checks pilot hiring claims, labels rumors and handles corrections. Contact the publication or find a photo credit."),
    ]
    indexable.extend(analysis_page(feature) for feature in features)
    groups = related_groups(NEWS)
    for row in NEWS:
        path = story(row, groups)
        if path:
            indexable.append(path)
    write_short_links(OUT, NEWS)
    dispatches = [(story_url(row), row) for row in NEWS]
    for feature in features:
        path = rumor_url(feature)
        dispatches.append((path, {**feature, "source": "EagletoCargo", "url": canonical_url(BASE, path),
                                  "published_at": feature.get("published_at", feature["date"]),
                                  "updated_at": feature.get("updated")}))
    changed = {path: row.get("updated_at") or row["published_at"] for path, row in dispatches
               if row.get("summary") and (row.get("updated_at") or row.get("published_at"))}
    write_discovery(OUT, BASE, indexable, dispatches, today=NOW.date(), article_dates=changed)
    print(f"Built {len(NEWS)} dispatches, {len(features)} rumor features and 12 section pages in {OUT}")


if __name__ == "__main__":
    main()
