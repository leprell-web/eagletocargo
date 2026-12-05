"""Build the EagletoCargo publication as a portable static site."""
from datetime import date, datetime
from html import escape as e
import json
import os
from pathlib import Path
import re
import shutil
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from careers import guides_page, hiring_page, hiring_teaser
from carriers import directory_page
from markets import markets_page
from rumor_desk import rumor_article_page, rumor_desk_page, rumor_features, rumor_url

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
BASE = os.environ.get("SITE_URL", "").rstrip("/")
NOW = datetime.now(ZoneInfo("America/Kentucky/Louisville"))
DESKS = {"us": "U.S. carriers", "world": "International", "industry": "Industry & tech"}
NAV = [("index", "Front page"), *DESKS.items(), ("hiring", "Pilot hiring"), ("guides", "Career guides"), ("markets", "Markets & posts"), ("rumors", "Rumor Desk")]
PHOTOS = {
    "atlas": ("An Atlas Air 747-8F taxis at Huntsville, May 2017.", "formulanone", "Atlas_Air_N854GT_Boeing_747-8F_(34448998950).jpg", "2.0"),
    "ups": ("A UPS 747-8F on approach to Sydney, March 2025.", "Windmemories", "20250307_Boeing_747-8F_of_UPS_(N617UP)_on_final_approach_at_SYD.jpg", "4.0"),
    "fedex": ("A FedEx 777F taxis at Sydney, April 2025.", "Windmemories", "20250402_Boeing_777-F_of_FedEx_Express_(N875FD)_taxiing_at_SYD.jpg", "4.0"),
    "cathay": ("A Cathay Pacific freighter departs Hong Kong, May 2014.", "Windmemories", "A_Cathay_Pacific_Boeing_747F_(B-LJI)_taking_off_from_HKG.jpg", "4.0"),
}
DEFAULT_DESC = "Cargo airline reporting, fleet and route news, pilot hiring and career guides."
NEWS = sorted(json.loads((ROOT / "data/news.json").read_text()), key=lambda row: row["date"], reverse=True)
CARRIER_PHOTOS = {"UPS Airlines": "ups", "Atlas Air": "atlas", "FedEx": "fedex", "Cathay Cargo": "cathay"}


RECRUITING = re.compile(
    r"\b(?:hiring|recruiting|recruitment|vacanc(?:y|ies)|job openings?|now accepting applications)\b"
    r"|\b(?:pilot|first officer|captain) applications?\b", re.IGNORECASE
)


def front_page_lead(rows, today):
    eligible = [row for row in rows if row["date"] <= today.isoformat()
                and row["topic"] not in {"Hiring", "Pilot hiring"}
                and not RECRUITING.search(row["title"])]
    for row in eligible:
        if row.get("lead_through", "") >= today.isoformat() and (today - date.fromisoformat(row["date"])).days <= 7:
            return row
    return next(iter(eligible), None)


LEAD = front_page_lead(NEWS, NOW.date())


def format_date(iso, short=False):
    day = date.fromisoformat(iso)
    return f"{day:%b} {day.day}" + ("" if short and day.year == NOW.year else f", {day.year}")


def story_url(row):
    return "stories/" + quote(row["slug"], safe="") + ".html"


def story_date(row, short=False):
    return f'<time datetime="{e(row["date"])}">{format_date(row["date"], short)}</time>'


def page(file, title, body, active=None, desc=DEFAULT_DESC, photo=None):
    pre = "../" if "/" in file else ""
    links = "".join(f'<li><a href="{pre}{key}.html"' + (' aria-current="page"' if key == active else '') + f'>{e(label)}</a></li>' for key, label in NAV)
    canonical = f'<link rel="canonical" href="{e(BASE)}/{file}"><meta property="og:url" content="{e(BASE)}/{file}">' if BASE else ""
    image = f'<meta property="og:image" content="{e(BASE)}/assets/{photo}.jpg"><meta property="og:image:alt" content="{e(PHOTOS[photo][0])}">' if photo and BASE else ""
    section_css = f'<link rel="stylesheet" href="{pre}assets/rumors.css">' if active == "rumors" else ""
    heading = title + " | EagletoCargo" if title != "EagletoCargo" else title + " | Cargo airline news"
    html = f'''<!doctype html>
<html lang="en-US"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(heading)}</title><meta name="description" content="{e(desc)}">
<meta property="og:title" content="{e(title)}"><meta property="og:site_name" content="EagletoCargo">
<meta property="og:description" content="{e(desc)}"><meta property="og:type" content="{'article' if pre else 'website'}">
<meta name="twitter:card" content="{'summary_large_image' if image else 'summary'}"><meta name="twitter:site" content="@EagletoCargo">{canonical}{image}
<link rel="icon" href="{pre}assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{pre}assets/site.css"><link rel="stylesheet" href="{pre}assets/careers.css">{section_css}<script src="{pre}assets/site.js" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header class="mast"><div class="wrap mastrow"><a class="wordmark" href="{pre}index.html" aria-label="EagletoCargo front page"><span class="wing" aria-hidden="true"><i></i><i></i><i></i></span><span class="logotype">Eagle<em>to</em>Cargo</span></a>
<div class="mastdate"><time datetime="{NOW.date().isoformat()}">{NOW:%A, %B} {NOW.day}, {NOW.year}</time><span>Air freight news &amp; pilot careers</span></div></div></header>
<nav class="navshell" aria-label="Sections"><div class="wrap navrow"><button class="mobilemenu" type="button" aria-controls="section-links" aria-expanded="false">Sections</button><ul id="section-links" class="navlinks">{links}</ul><a class="follow" href="https://x.com/EagletoCargo"><b aria-hidden="true">𝕏</b> @EagletoCargo</a></div></nav>
<main class="wrap sitecontent" id="main">{body}</main><footer class="foot"><div class="wrap"><b>EagletoCargo</b><div class="footlinks"><a href="{pre}carriers.html">Carrier directory</a><a href="{pre}ups.html">UPS Watch</a><a href="{pre}about.html">Sources &amp; credits</a><a href="https://x.com/EagletoCargo">@EagletoCargo on X</a></div></div></footer></body></html>'''
    dest = OUT / file
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(html, encoding="utf-8")


def photo_block(key, pre="", href=None):
    caption, author, _, _ = PHOTOS[key]
    img = f'<img src="{pre}assets/{key}.jpg" alt="{e(caption)}" width="1450" height="967">'
    if href:
        img = f'<a class="photoframe" href="{e(href)}">{img}</a>'
    return f'<figure>{img}<figcaption>{e(caption)} <a href="{pre}about.html#{key}">{e(author)}</a></figcaption></figure>'


def wire_item(row, pre="", excerpt=False):
    summary = f'<p class="excerpt">{e(row["summary"])}</p>' if excerpt and row["summary"] else ""
    return f'<article class="wire-item" data-newsdesk="{row["desk"]}"><div><h3><a href="{pre}{story_url(row)}">{e(row["title"])}</a></h3>{summary}<p>{e(row["source"])} · {e(row["topic"])}</p></div>{story_date(row, True)}</article>'


def wire_rows(rows, **options):
    return "".join(wire_item(row, **options) for row in rows)


def home():
    feature = LEAD
    ups_rows = [row for row in NEWS if row["carrier"].startswith("UPS")]
    ups_panel = wire_rows([row for row in ups_rows if row != feature][:2])
    lead = ""
    if feature:
        lead_image = CARRIER_PHOTOS.get(feature["carrier"])
        picture = photo_block(lead_image, href=story_url(feature)) if lead_image else ""
        summary = f'<p class="standfirst">{e(feature["summary"])}</p>' if feature["summary"] else ""
        action = (f'<a class="textlink" href="{story_url(feature)}">Read the brief</a>' if summary else
                  f'<a class="textlink" href="{e(feature["url"])}">Read at {e(feature["source"])}</a>')
        lead = f'''<section class="lead{' lead-copy' if not picture else ''}">{picture}<div class="leadtext"><div class="slugline">{e(feature["topic"])}</div><h1><a href="{story_url(feature)}">{e(feature["title"])}</a></h1>{summary}<p class="byline">{e(feature["source"])}<span>·</span>{story_date(feature)}</p>{action}</div></section>'''
    selected = [r for r in NEWS if r != feature]
    tabs = "".join(f'<button type="button" data-filter="{key}" aria-pressed="{str(key == "all").lower()}">{e(label)}</button>' for key,label in [("all","All desks"),*DESKS.items()])
    refresh_file = ROOT / "data" / "refresh.json"
    refreshed = ""
    if refresh_file.exists():
        run = datetime.fromisoformat(json.loads(refresh_file.read_text())["checked"]).astimezone(NOW.tzinfo)
        refreshed = f'<p class="byline">Last feed check · {run:%b} {run.day}, {run.year} · {run:%H:%M %Z}</p>'
    return f'''
{lead or '<h1 class="article-title">Cargo airline news</h1>'}
<div class="frontgrid"><section><div class="sectionhead"><h2>Latest dispatches</h2><a href="carriers.html">Carrier directory</a></div><div class="wiretabs" role="group" aria-label="Filter dispatches by desk">{tabs}</div>{wire_rows(selected[:30])}{refreshed}</section>
<aside><section class="asidebox"><h2>Pilot hiring</h2>{hiring_teaser()}<a href="hiring.html" class="textlink">See the full hiring tracker</a></section>
<section class="ups-pick"><h2>UPS Watch</h2>{ups_panel}<div class="ups-links"><a class="textlink" href="ups.html">All UPS coverage</a><a class="textlink" href="hiring.html#ups">UPS pilot hiring</a></div></section></aside></div>'''


def desk(key, intro, photo=None):
    is_ups = key == "ups"
    title = "UPS Watch" if is_ups else DESKS[key]
    rows = [r for r in NEWS if (r["carrier"].startswith("UPS") if is_ups else r["desk"] == key)]
    aside = f'<aside>{photo_block(photo)}</aside>' if photo else ""
    if key == "us":
        industry = [row for row in NEWS if row["desk"] == "industry"]
        latest_tech = next((row for row in industry if row["topic"] == "Technology"), None)
        picks = industry[:3]
        if latest_tech and latest_tech not in picks:
            picks.append(latest_tech)
        aside = f'<aside>{photo_block(photo)}<section class="related"><div class="sectionhead"><h2>Industry &amp; tech</h2></div>{wire_rows(picks)}<a class="textlink" href="industry.html">All industry coverage</a></section></aside>'
    if is_ups:
        aside = f'<aside>{photo_block(photo)}<p class="byline"><a class="textlink" href="hiring.html#ups">UPS pilot hiring and application requirements</a></p></aside>'
    directory = {"us": ("us", "Browse U.S. carriers"), "world": ("international", "Browse international carriers")}.get(key)
    directory_link = f' <a class="textlink" href="carriers.html#{directory[0]}">{directory[1]}</a>' if directory else ""
    markup = f'<div class="sectionpage"><h1>{e(title)}</h1><p class="intro">{e(intro)}{directory_link}</p><div class="deskgrid"><div class="desklist">{wire_rows(rows,excerpt=True)}</div>{aside}</div></div>'
    page(key+".html",title,markup,key,desc=intro,photo=photo)


def story(row):
    deskname = DESKS[row["desk"]]
    title = e(row["title"])
    source = e(row["source"])
    summary = e(row["summary"])
    peer_rows = [r for r in NEWS if r["desk"] == row["desk"] and r != row][:3]
    carrier_photo = CARRIER_PHOTOS.get(row["carrier"])
    lead_photo = photo_block(carrier_photo, "../") if carrier_photo and row == LEAD else ""
    hiring_link = ""
    if row["topic"] in {"Pilot hiring", "Pilot staffing"}:
        carrier_id = {"UPS Airlines": "ups", "FedEx": "fedex", "Atlas Air": "atlas"}.get(row["carrier"])
        if carrier_id:
            hiring_link = f'<a class="textlink" href="../hiring.html#{carrier_id}">Current {e(row["carrier"])} hiring status and requirements</a>'
    article_url = f"{BASE}/{story_url(row)}"
    share = (f'<a class="textlink" href="https://twitter.com/intent/tweet?{e(urlencode({"text":row["title"], "url":article_url}))}">Share on X</a>' if BASE else "")
    markup = f'''<article class="brief"><nav class="crumb" aria-label="Breadcrumb"><a href="../index.html">Front page</a> / <a href="../{row["desk"]}.html">{e(deskname)}</a></nav>
<div class="slugline">{e(row["topic"])}</div><h1 class="article-title">{title}</h1><p class="byline">{source}<span>·</span>{story_date(row)}</p>
{lead_photo}{f'<p class="articlebody">{summary}</p>' if summary else ''}
<div class="sourcebox"><a class="textlink" href="{e(row["url"])}">Read the original at {source}</a>{hiring_link}{share}</div>
<section class="related"><div class="sectionhead"><h2>More from {e(deskname)}</h2></div>{wire_rows(peer_rows,pre="../")}</section></article>'''
    page(story_url(row), row["title"], markup, row["desk"], row["summary"] or f'{row["source"]} · {row["topic"]}', carrier_photo)


def about():
    credits = []
    for key,(caption,author,file,version) in PHOTOS.items():
        url = "https://commons.wikimedia.org/wiki/File:" + quote(file)
        credits.append(f'<li id="{key}">{e(caption)} <a href="{url}">{e(author)}, via Wikimedia Commons</a>. Resized and cropped for display under <a href="https://creativecommons.org/licenses/by-sa/{version}/">CC BY-SA {version}</a>.</li>')
    return f'''<div class="sectionpage brief"><h1>Sources &amp; credits</h1><p class="intro">EagletoCargo covers freighter fleets, routes and the cargo flight deck, with a dedicated watch on UPS Airlines.</p>
<div class="sectionhead"><h2>News and hiring</h2></div><p>Each dispatch carries its source and publication date. The U.S. and international desks group carriers by home market. The hourly feeds include Emirates SkyCargo, Lufthansa Cargo, industry publications and regulatory sources. The <a href="carriers.html">carrier directory</a> links to coverage by airline. Editors can select a lead from any desk. Pilot application notices appear in the dispatches and hiring tracker.</p>
<p>The hiring tracker links to airline postings, recruiting instructions and dated carrier or pilot-union reports. Each entry shows when its status was checked. A forward hiring target carries its own source and timeframe.</p>
<div class="sectionhead related"><h2>Photography</h2></div><ul class="creditlist">{"".join(credits)}</ul></div>'''


def main():
    OUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", OUT / "assets", dirs_exist_ok=True)
    (OUT / ".nojekyll").touch()
    page("index.html","EagletoCargo",home(),"index",photo=CARRIER_PHOTOS.get(LEAD["carrier"]) if LEAD else None)
    desk("us","Fleet, network and operating news from U.S.-based cargo carriers.","fedex")
    desk("world","Freighter operators and cargo divisions based outside the United States.","cathay")
    desk("industry","Cargo demand, new aircraft technology and developments across the industry.")
    desk("ups","Fleet deliveries, air hubs and network changes at UPS Airlines.","ups")
    page("carriers.html", "Carrier directory", directory_page(NEWS, story_url))
    page("hiring.html","Pilot hiring tracker",hiring_page(),"hiring")
    page("guides.html","Pilot career guides",guides_page(),"guides")
    page("markets.html","Markets & corporate posts",markets_page(),"markets")
    page("rumors.html", "Rumor Desk", rumor_desk_page(), "rumors", desc="Public cargo airline discussions and sourced analysis of open fleet and pilot hiring questions.")
    features = rumor_features()
    for feature in features:
        path = rumor_url(feature)
        body = rumor_article_page(feature)
        if BASE:
            share = urlencode({"text": f'Rumor Desk | {feature["title"]}', "url": f"{BASE}/{path}"})
            body += f'<p class="rumor-share"><a class="textlink" href="https://twitter.com/intent/tweet?{e(share)}">Share this question on X</a></p>'
        page(path, feature["title"] + " | Rumor Desk", body, "rumors", desc=feature["summary"])
    page("about.html","Sources & credits",about())
    for row in NEWS: story(row)
    print(f"Built {len(NEWS)} dispatches, {len(features)} rumor features and 11 section pages in {OUT}")


if __name__ == "__main__":
    main()
