"""Describe the same publication, sources and navigation readers see in the HTML."""
from html import escape
import json


# Public proof of ownership for each URL-prefix property in Google Search Console.
SEARCH_CONSOLE = {
    "https://eagletocargo.com/": "-T75KFFC8qLXF3Dm7rhKB4b6w1meEvOgfhg_GfCJeDs",
    "https://leprell-web.github.io/eagletocargo/": "JtAPu_LPGYTGoiglE7GrVFaREjm8xfG-3lriE6oZw5s",
}


def structured_data(home, url, title, description, page_type, article=None, trail=()):
    publisher_id = home + "#publisher"
    site_id = home + "#website"
    page_id = url + "#webpage"
    publisher = {
        "@type": "NewsMediaOrganization", "@id": publisher_id,
        "name": "EagletoCargo", "url": home, "logo": home + "assets/eagletocargo.png",
        "mainEntityOfPage": {"@id": home + "about.html#webpage"},
        "sameAs": ["https://x.com/EagletoCargo"],
        "publishingPrinciples": home + "about.html#standards",
        "correctionsPolicy": home + "about.html#corrections",
    }
    site = {
        "@type": "WebSite", "@id": site_id, "url": home, "name": "EagletoCargo",
        "publisher": {"@id": publisher_id}, "inLanguage": "en-US",
    }
    page = {
        "@type": page_type, "@id": page_id, "url": url, "name": title,
        "description": description, "isPartOf": {"@id": site_id}, "inLanguage": "en-US",
    }
    if page_type == "AboutPage":
        page["mainEntity"] = {"@id": publisher_id}
    graph = [publisher, site, page]
    if article:
        article_id = url + "#article"
        page["mainEntity"] = {"@id": article_id}
        graph.append({
            **article, "@id": article_id, "mainEntityOfPage": {"@id": page_id},
            "description": description, "url": url, "inLanguage": "en-US",
            "publisher": {"@id": publisher_id}, "author": {"@id": publisher_id},
        })
    if trail:
        crumbs_id = url + "#breadcrumbs"
        page["breadcrumb"] = {"@id": crumbs_id}
        items = [{"@type": "ListItem", "position": i, "name": name, "item": href}
                 for i, (name, href) in enumerate(trail, start=1)]
        graph.append({"@type": "BreadcrumbList", "@id": crumbs_id, "itemListElement": items})
    payload = json.dumps({"@context": "https://schema.org", "@graph": graph},
                         ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{payload}</script>'


def page_metadata(home, url, title, description, page_type, indexable, photo, article, trail, feed_url):
    tags = [f'<meta name="description" content="{escape(description)}">',
            '<meta name="robots" content="' + ("max-image-preview:large" if indexable else "noindex,follow") + '">',
            f'<meta property="og:title" content="{escape(title)}">',
            f'<meta property="og:description" content="{escape(description)}">',
            '<meta property="og:site_name" content="EagletoCargo">',
            '<meta property="og:locale" content="en_US">',
            f'<meta property="og:type" content="{"article" if article else "website"}">',
            '<meta name="twitter:site" content="@EagletoCargo">']
    if home in SEARCH_CONSOLE and url == home:
        tags.append(f'<meta name="google-site-verification" content="{SEARCH_CONSOLE[home]}">')
    if url:
        tags.extend([f'<link rel="canonical" href="{escape(url)}">',
                     f'<meta property="og:url" content="{escape(url)}">',
                     f'<link rel="alternate" type="application/rss+xml" title="EagletoCargo dispatches" href="{escape(feed_url)}">'])
        if indexable:
            tags.append(structured_data(home, url, title, description, page_type, article, trail))
        image_url, caption = photo or (home + "assets/eagletocargo.png", "EagletoCargo publication mark")
        tags.extend([f'<meta property="og:image" content="{escape(image_url)}">',
                     f'<meta property="og:image:alt" content="{escape(caption)}">'])
        if article:
            for field, prop in (("datePublished", "published_time"), ("dateModified", "modified_time")):
                if field in article:
                    tags.append(f'<meta property="article:{prop}" content="{escape(article[field])}">')
    tags.append(f'<meta name="twitter:card" content="{"summary_large_image" if photo and url else "summary"}">')
    return "\n".join(tags)
