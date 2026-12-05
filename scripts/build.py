"""Build the EagletoCargo publication as a portable static site."""
from datetime import date, datetime
from html import escape as e
import json
import os
from pathlib import Path
import shutil
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from careers import guides_page, hiring_page, hiring_teaser
from markets import markets_page

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
BASE = os.environ.get("SITE_URL", "").rstrip("/")
NOW = datetime.now(ZoneInfo("America/Kentucky/Louisville"))
DESKS = {"us": "U.S. carriers", "world": "International", "industry": "Industry & tech"}
NAV = [("index", "Front page"), *DESKS.items(), ("hiring", "Pilot hiring"), ("guides", "Career guides"), ("markets", "Markets & posts")]
FEATURE = "atlas-nippon-cargo-747-partnership"
PHOTOS = {
    "atlas": ("An Atlas Air 747-8F taxis at Huntsville, May 2017.", "formulanone", "Atlas_Air_N854GT_Boeing_747-8F_(34448998950).jpg", "2.0"),
    "ups": ("A UPS 747-8F on approach to Sydney, March 2025.", "Windmemories", "20250307_Boeing_747-8F_of_UPS_(N617UP)_on_final_approach_at_SYD.jpg", "4.0"),
    "fedex": ("A FedEx 777F taxis at Sydney, April 2025.", "Windmemories", "20250402_Boeing_777-F_of_FedEx_Express_(N875FD)_taxiing_at_SYD.jpg", "4.0"),
    "cathay": ("A Cathay Pacific freighter departs Hong Kong, May 2014.", "Windmemories", "A_Cathay_Pacific_Boeing_747F_(B-LJI)_taking_off_from_HKG.jpg", "4.0"),
}
DEFAULT_DESC = "Cargo airline reporting, fleet and route news, pilot hiring and career guides."
NEWS = sorted(json.loads((ROOT / "data/news.json").read_text()), key=lambda row: row["date"], reverse=True)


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
    heading = title + " | EagletoCargo" if title != "EagletoCargo" else title + " | Cargo airline news"
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(heading)}</title><meta name="description" content="{e(desc)}">
<meta property="og:title" content="{e(title)}"><meta property="og:site_name" content="EagletoCargo">
<meta property="og:description" content="{e(desc)}"><meta property="og:type" content="{'article' if pre else 'website'}">
<meta name="twitter:card" content="{'summary_large_image' if image else 'summary'}"><meta name="twitter:site" content="@EagletoCargo">{canonical}{image}
<link rel="icon" href="{pre}assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{pre}assets/site.css"><link rel="stylesheet" href="{pre}assets/careers.css"><script src="{pre}assets/site.js" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header class="mast"><div class="wrap mastrow"><a class="wordmark" href="{pre}index.html" aria-label="EagletoCargo front page"><span class="wing" aria-hidden="true"><i></i><i></i><i></i></span><span class="logotype">Eagle<em>to</em>Cargo</span></a>
<div class="mastdate"><time datetime="{NOW.date().isoformat()}">{NOW:%A, %B} {NOW.day}, {NOW.year}</time><span>Air freight news &amp; pilot careers</span></div></div></header>
<nav class="navshell" aria-label="Sections"><div class="wrap navrow"><button class="mobilemenu" type="button" aria-controls="section-links" aria-expanded="false">Sections</button><ul id="section-links" class="navlinks">{links}</ul><a class="follow" href="https://x.com/EagletoCargo"><b aria-hidden="true">𝕏</b> @EagletoCargo</a></div></nav>
<main class="wrap sitecontent" id="main">{body}</main><footer class="foot"><div class="wrap"><b>EagletoCargo</b><div class="footlinks"><a href="{pre}ups.html">UPS Watch</a><a href="{pre}about.html">Sources &amp; credits</a><a href="https://x.com/EagletoCargo">@EagletoCargo on X</a></div></div></footer></body></html>'''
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
    feature = next(row for row in NEWS if row["slug"] == FEATURE)
    ups_rows = [row for row in NEWS if row["carrier"].startswith("UPS")]
    ups = ups_rows[0]
    ups_pick = next((r for r in ups_rows[1:] if r["topic"] == "Fleet"), ups)
    selected = [r for r in NEWS if r != feature]
    tabs = "".join(f'<button type="button" data-filter="{key}" aria-pressed="{str(key == "all").lower()}">{e(label)}</button>' for key,label in [("all","All desks"),*DESKS.items()])
    refresh_file = ROOT / "data" / "refresh.json"
    refreshed = ""
    if refresh_file.exists():
        run = datetime.fromisoformat(json.loads(refresh_file.read_text())["checked"]).astimezone(NOW.tzinfo)
        refreshed = f'<p class="byline">Last feed check · {run:%b} {run.day}, {run.year} · {run:%H:%M %Z}</p>'
    return f'''
<div class="spotlight"><a href="ups.html"><strong>UPS Watch</strong></a><a href="{story_url(ups)}">{e(ups["title"])}</a><small>{story_date(ups)}</small></div>
<section class="lead">{photo_block("atlas",href=story_url(feature))}<div class="leadtext"><div class="slugline">Fleet report</div><h1><a href="{story_url(feature)}">{e(feature["title"])}</a></h1><p class="standfirst">{e(feature["summary"])}</p><p class="byline">{e(feature["source"])}<span>·</span>{story_date(feature)}</p><a class="textlink" href="{story_url(feature)}">Read the brief</a></div></section>
<div class="frontgrid"><section><div class="sectionhead"><h2>Latest dispatches</h2></div><div class="wiretabs" role="group" aria-label="Filter dispatches by desk">{tabs}</div>{wire_rows(selected[:30])}{refreshed}</section>
<aside><section class="asidebox"><h2>Pilot hiring</h2>{hiring_teaser()}<a href="hiring.html" class="textlink">See the full hiring tracker</a></section>
<section class="ups-pick"><h2>UPS Watch</h2>{photo_block("ups",href="ups.html")}<h3><a href="{story_url(ups_pick)}">{e(ups_pick["title"])}</a></h3><div class="ups-links"><a class="textlink" href="ups.html">All UPS coverage</a><a class="textlink" href="hiring.html#ups">UPS pilot hiring</a></div></section></aside></div>'''


def desk(key, intro, photo=None):
    is_ups = key == "ups"
    title = "UPS Watch" if is_ups else DESKS[key]
    rows = [r for r in NEWS if (r["carrier"].startswith("UPS") if is_ups else r["desk"] == key)]
    aside = f'<aside>{photo_block(photo)}</aside>' if photo else ""
    if is_ups:
        aside = f'<aside>{photo_block(photo)}<p class="byline"><a class="textlink" href="hiring.html#ups">UPS pilot hiring and application requirements</a></p></aside>'
    markup = f'<div class="sectionpage"><h1>{e(title)}</h1><p class="intro">{e(intro)}</p><div class="deskgrid"><div class="desklist">{wire_rows(rows,excerpt=True)}</div>{aside}</div></div>'
    page(key+".html",title,markup,key,desc=intro,photo=photo)


def story(row):
    deskname = DESKS[row["desk"]]
    title = e(row["title"])
    source = e(row["source"])
    summary = e(row["summary"])
    peer_rows = [r for r in NEWS if r["desk"] == row["desk"] and r != row][:3]
    is_feature = row["slug"] == FEATURE
    lead_photo = photo_block("atlas", "../") if is_feature else ""
    hiring_link = '<a class="textlink" href="../hiring.html#ups">Current UPS hiring status and requirements</a>' if row["topic"] == "Pilot hiring" and row["carrier"] == "UPS Airlines" else ""
    article_url = f"{BASE}/{story_url(row)}"
    share = (f'<a class="textlink" href="https://twitter.com/intent/tweet?{e(urlencode({"text":row["title"], "url":article_url}))}">Share on X</a>' if BASE else "")
    markup = f'''<article class="brief"><nav class="crumb" aria-label="Breadcrumb"><a href="../index.html">Front page</a> / <a href="../{row["desk"]}.html">{e(deskname)}</a></nav>
<div class="slugline">{e(row["topic"])}</div><h1 class="article-title">{title}</h1><p class="byline">{source}<span>·</span>{story_date(row)}</p>
{lead_photo}{f'<p class="articlebody">{summary}</p>' if summary else ''}
<div class="sourcebox"><a class="textlink" href="{e(row["url"])}">Read the original at {source}</a>{hiring_link}{share}</div>
<section class="related"><div class="sectionhead"><h2>More from {e(deskname)}</h2></div>{wire_rows(peer_rows,pre="../")}</section></article>'''
    carrier_photo = {"Atlas Air": "atlas", "UPS Airlines": "ups", "Cathay Cargo": "cathay", "FedEx": "fedex"}.get(row["carrier"])
    page(story_url(row), row["title"], markup, row["desk"], row["summary"] or f'{row["source"]} · {row["topic"]}', carrier_photo)


def about():
    credits = []
    for key,(caption,author,file,version) in PHOTOS.items():
        url = "https://commons.wikimedia.org/wiki/File:" + quote(file)
        credits.append(f'<li id="{key}">{e(caption)} <a href="{url}">{e(author)}, via Wikimedia Commons</a>. Resized and cropped for display under <a href="https://creativecommons.org/licenses/by-sa/{version}/">CC BY-SA {version}</a>.</li>')
    return f'''<div class="sectionpage brief"><h1>Sources &amp; credits</h1><p class="intro">EagletoCargo covers freighter fleets, routes and the cargo flight deck, with a dedicated watch on UPS Airlines.</p>
<div class="sectionhead"><h2>News and hiring</h2></div><p>Each dispatch carries its source and publication date. The news desks group carriers by home market. Our automated feed checks add linked headlines from aviation and freight publishers. The fleet report and story briefs are editorial selections. The hiring tracker uses carrier job postings and recruitment guidance, with a review date for each entry.</p>
<div class="sectionhead related"><h2>Photography</h2></div><ul class="creditlist">{"".join(credits)}</ul></div>'''


def main():
    OUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", OUT / "assets", dirs_exist_ok=True)
    (OUT / ".nojekyll").touch()
    page("index.html","EagletoCargo",home(),"index",photo="atlas")
    desk("us","Fleet, network and operating news from U.S.-based cargo carriers.","fedex")
    desk("world","Freighter operators and cargo divisions based outside the United States.","cathay")
    desk("industry","Cargo demand, new aircraft technology and developments across the industry.")
    desk("ups","Fleet deliveries, air hubs and network changes at UPS Airlines.","ups")
    page("hiring.html","Pilot hiring tracker",hiring_page(),"hiring")
    page("guides.html","Pilot career guides",guides_page(),"guides")
    page("markets.html","Markets & corporate posts",markets_page(),"markets")
    page("about.html","Sources & credits",about())
    for row in NEWS: story(row)
    print(f"Built {len(NEWS)} dispatches and 9 section pages in {OUT}")


if __name__ == "__main__":
    main()
