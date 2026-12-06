"""Render editorial questions and publicly linked cargo aviation discussions."""

from datetime import date, datetime, timezone
from html import escape as e
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit


DATA = Path(__file__).resolve().parents[1] / "data"
TIP_LINK = ('<p class="rumor-note rumor-tip"><a href="mailto:rumor@eagletocargo.com" '
            'aria-label="Heard a rumor? Email the Rumor Desk">Heard a rumor?</a></p>')


def _read(filename, default):
    path = DATA / filename
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def rumor_features():
    rows = _read("rumor-features.json", [])
    if isinstance(rows, dict):
        rows = rows.get("features", [])
    return sorted(rows, key=lambda row: row["date"], reverse=True)


def rumor_url(row):
    return f'rumors/{quote(row["slug"], safe="")}.html'


def _time(iso):
    day = date.fromisoformat(iso[:10])
    return f'<time datetime="{day.isoformat()}">{day:%b} {day.day}, {day.year}</time>'


def _check_time(iso):
    stamp = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    return (f'<time datetime="{e(iso)}">{stamp:%b} {stamp.day}, {stamp.year}, '
            f'{stamp:%H:%M} UTC</time>')


def _external_link(url, label, rel=""):
    parts = urlsplit(url)
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username:
        return e(label)
    relation = f' rel="{rel}"' if rel else ""
    return f'<a href="{e(url)}"{relation}>{e(label)}</a>'


def _paragraphs(value):
    paragraphs = [value] if isinstance(value, str) else value
    return "".join(f"<p>{e(paragraph)}</p>" for paragraph in paragraphs)


def _feature_meta(row):
    status = row.get("status", row.get("genre", "Open question"))
    scope = " · ".join(row[key] for key in ("carrier", "topic") if row.get(key))
    scope_note = f"<span>{e(scope)}</span>" if scope else ""
    return (f'<div class="rumor-meta"><span class="rumor-status">{e(status)}</span>'
            f'{scope_note}{_time(row["date"])}</div>')


def _feature_rows(rows):
    if not rows:
        return '<p class="rumor-note">There are no editorial questions on the desk yet.</p>'
    entries = []
    for row in rows:
        entries.append(
            f'<li class="rumor-feature">{_feature_meta(row)}'
            f'<h3><a href="{e(rumor_url(row))}">{e(row["title"])}</a></h3>'
            f'<p>{e(row["summary"])}</p></li>'
        )
    return f'<ul class="rumor-list">{"".join(entries)}</ul>'


def _discussion_rows(rows):
    if not rows:
        return '<p class="rumor-note">No public threads are listed. Visit the boards or communities to browse discussions.</p>'

    entries = []
    for row in sorted(rows, key=lambda item: item["date"], reverse=True):
        context = " · ".join(row[key] for key in ("carrier", "topic", "source", "selection") if row.get(key))
        link = _external_link(row["url"], row["title"], rel="ugc nofollow")
        entries.append(
            f'<li class="rumor-thread"><h3>{link}</h3>'
            f'<div class="rumor-meta"><span>{e(context)}</span>{_time(row["date"])}</div></li>'
        )
    return f'<ul class="rumor-list">{"".join(entries)}</ul>'


def _source_panels(data):
    latest_check = data.get("checked_at")
    checks = []
    communities = []
    for source in data.get("sources", []):
        url = urlsplit(source["url"])
        community = re.fullmatch(r"/(r/[A-Za-z0-9_]+)/?", url.path) if url.hostname in {"reddit.com", "www.reddit.com"} else None
        if community and source["status"] != "ok":
            link = _external_link(source["url"], f"{community[1]} community")
            communities.append(f"<li><p>{link}</p></li>")
            continue

        status = {"ok": "Reached", "unavailable": "Unavailable"}.get(source["status"], "Waiting for a check")
        label = f"{source['name']} community" if community else source["name"]
        name = _external_link(source["url"], label)
        date_checked = source.get("checked_at")
        checked = f" · {_check_time(date_checked)}" if date_checked else ""
        detail = None if community else source.get("detail") or source.get("limit")
        detail_note = f'<p class="rumor-note">{e(detail)}</p>' if detail else ""
        checks.append(f'<li><p>{name}</p><p class="rumor-note">{status}{checked}</p>{detail_note}</li>')

    scanned = f'<p class="rumor-note">Last scan {_check_time(latest_check)}</p>' if latest_check and checks else ""
    checked_sources = (
        f'{scanned}<ul class="rumor-list rumor-source-status">{"".join(checks)}</ul>'
        '<p class="rumor-note">Links open the discussion boards. Feed and index checks can miss recent, '
        'private, or unindexed threads.</p>'
        if checks else '<p class="rumor-note">Public-source checks are pending.</p>'
    )
    reddit = (
        '<section class="rumor-block rumor-monitor" aria-labelledby="rumor-communities">'
        '<div class="sectionhead"><h2 id="rumor-communities">Reddit communities</h2></div>'
        '<p class="rumor-note">Browse these communities on Reddit. Automatic checks are currently unavailable for the communities below.</p>'
        f'<ul class="rumor-list rumor-source-status">{"".join(communities)}</ul></section>'
        if communities else ""
    )
    return ('<aside><section class="rumor-block rumor-monitor" aria-labelledby="rumor-checks">'
            '<div class="sectionhead"><h2 id="rumor-checks">Source checks</h2></div>'
            f'{checked_sources}</section>{reddit}</aside>')


def rumor_desk_page():
    """Return the rumors index body."""
    discussions = _read("rumor-discussions.json", {})
    current = {row["url"].rstrip("/"): row for row in discussions.get("discussions", [])}
    for row in _read("rumor-links.json", []):
        current[row["url"].rstrip("/")] = dict(row, selection="Editor’s selection")
    return ('''<div class="sectionpage rumor-desk"><h1>Rumor Desk</h1>
<p class="intro">Open questions about cargo aviation and a watch on what pilots and aviation communities are discussing.</p>
<div class="rumor-layout">
  <div>
    <section class="rumor-block"><div class="sectionhead"><h2>Open questions</h2></div>'''
            f'{_feature_rows(rumor_features())}{TIP_LINK}</section>'
            '''<section class="rumor-block rumor-discussions"><div class="sectionhead"><h2>Public discussions</h2></div>
<p class="rumor-note">These links open third-party conversations. Treat claims in those threads as unverified.</p>
<p class="rumor-note">For bankruptcy or restructuring tips, editors check company statements and court filings before publishing a claim.</p>'''
            f'{_discussion_rows(current.values())}</section></div>'
            f'{_source_panels(discussions)}</div></div>')


def _citations(sources):
    if not sources:
        return ""
    links = "".join(
        f'<li>{_external_link(item["url"], item["label"])}</li>' for item in sources
    )
    return f'<ul class="rumor-citations">{links}</ul>'


def _comparison(options):
    if not options:
        return ""

    entries = []
    for option in options:
        entries.append(
            f'<section class="rumor-option"><h3>{e(option["name"])}</h3>'
            f'<dl><dt>Operational advantages</dt><dd>{_paragraphs(option["advantages"])}</dd>'
            f'<dt>Tradeoffs</dt><dd>{_paragraphs(option["tradeoffs"])}</dd></dl>'
            f'{_citations(option.get("sources", []))}</section>'
        )
    return ('<section class="rumor-block"><div class="sectionhead"><h2>Aircraft options</h2></div>'
            f'<div class="rumor-options">{"".join(entries)}</div></section>')


def _analysis_section(section):
    table = section.get("table")
    comparison = ""
    if table:
        headers = "".join(f'<th scope="col">{e(label)}</th>' for label in table["columns"])
        rows = []
        for label, *values in table["rows"]:
            cells = "".join(f"<td>{e(value)}</td>" for value in values)
            rows.append(f'<tr><th scope="row">{e(label)}</th>{cells}</tr>')
        comparison = (f'<table class="rumor-table"><caption>{e(table["caption"])}</caption>'
                      f'<thead><tr>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table>')
    return (f'<section class="rumor-block rumor-prose"><div class="sectionhead"><h2>{e(section["heading"])}</h2></div>'
            f'{comparison}{_paragraphs(section["paragraphs"])}{_citations(section.get("sources", []))}</section>')


def _editorial_body(blocks):
    markup = []
    for block in blocks:
        heading = block.get("heading")
        title = f'<div class="sectionhead"><h2>{e(heading)}</h2></div>' if heading else ""
        links = " · ".join(_external_link(item["url"], item["label"]) for item in block.get("sources", []))
        citations = f'<div class="rumor-note"><p>{links}</p></div>' if links else ""
        markup.append(f'<div class="rumor-prose">{title}{_paragraphs(block["paragraphs"])}{citations}</div>')
    return "".join(markup)


def rumor_article_page(row, front="../index.html"):
    """Return the body of a permanent editorial rumors article."""
    genre = row.get("genre", "Analysis")
    lede = f'<div class="rumor-prose">{_paragraphs(row["lede"])}</div>' if row.get("lede") else ""
    body = (_editorial_body(row["body"]) if "body" in row
            else f'<div class="rumor-prose">{_paragraphs(row.get("context", []))}</div>')
    watch = row.get("what_to_watch")
    updated = row.get("updated")
    updated_note = f'<p class="rumor-note">Updated {_time(updated)}</p>' if updated else ""
    art = row.get("illustration")
    figure = (f'<figure class="rumor-illustration"><img src="../assets/{e(art["file"])}" '
              f'width="{int(art["width"])}" height="{int(art["height"])}" alt="{e(art["alt"])}">'
              f'<figcaption>{e(art["caption"])}</figcaption></figure>') if art else ""
    sections = "".join(_analysis_section(section) for section in row.get("sections", []))
    watch_section = (
        '<section class="rumor-block rumor-prose"><div class="sectionhead"><h2>What to watch</h2></div>'
        f'{_paragraphs(watch)}</section>' if watch else ""
    )
    citations = _citations(row.get("sources", []))
    sources_section = (
        '<section class="rumor-block rumor-sources" id="sources"><div class="sectionhead"><h2>Sources</h2></div>'
        f'{citations}</section>' if citations else ""
    )
    return (f'''<article class="sectionpage rumor-article">
<nav class="crumb" aria-label="Breadcrumb"><a href="{e(front)}">Front page</a> / <a href="../rumors.html">Rumor Desk</a></nav>'''
            f'{_feature_meta(row)}<h1 class="article-title">{e(row["title"])}</h1>'
            f'<p class="byline">{e(genre)} by <a rel="author" href="../about.html#publisher">EagletoCargo</a></p>'
            f'<p class="intro">{e(row["summary"])}</p>{updated_note}'
            f'{lede}{figure}{body}{sections}'
            f'{_comparison(row.get("options", []))}{watch_section}{sources_section}{TIP_LINK}</article>')
