"""First-party consent controls for the publication's Google Analytics stream."""
from functools import lru_cache
from hashlib import sha256
from html import escape
from pathlib import Path


# Measurement IDs identify a public web stream and appear in the rendered page.
STREAMS = dict.fromkeys((
    "https://eagletocargo.com/",
    "https://leprell-web.github.io/eagletocargo/",
), "G-1R812Z0LWX")


@lru_cache(maxsize=1)
def loader_path():
    asset = "assets/analytics.js"
    version = sha256((Path(__file__).resolve().parents[1] / asset).read_bytes()).hexdigest()[:12]
    return f"{asset}?v={version}"


def analytics_controls(home, prefix):
    measurement_id = STREAMS.get(home)
    if not measurement_id:
        return "", "", ""
    assets = escape(prefix) + "assets/"
    head = (f'<link rel="stylesheet" href="{assets}analytics.css">'
            f'<script defer src="{escape(prefix)}{loader_path()}" data-measurement-id="{escape(measurement_id)}" '
            f'data-site-url="{escape(home)}"></script>')
    settings = ('<button type="button" class="analytics-preferences" data-analytics-open '
                'aria-controls="analytics-consent" aria-expanded="false" hidden>Analytics preferences</button>')
    consent = f'''<section id="analytics-consent" class="analytics-consent" data-analytics-consent hidden aria-labelledby="analytics-consent-title">
<div><h2 id="analytics-consent-title" data-analytics-title tabindex="-1">Audience analytics</h2>
<p>Allow Google Analytics cookies to count your visit and show us which stories bring readers here. <a href="{prefix}about.html#analytics-privacy">Privacy details</a></p></div>
<div class="analytics-actions"><button type="button" data-analytics-choice="allow">Allow</button>
<button type="button" data-analytics-choice="decline">Decline</button></div></section>
<p class="analytics-status" data-analytics-status role="status" aria-atomic="true"></p>'''
    return head, settings, consent


def privacy_note(home):
    if home not in STREAMS:
        return ""
    return '''<div class="sectionhead related"><h2 id="analytics-privacy">Audience analytics and privacy</h2></div>
<p>With your permission, EagletoCargo uses Google Analytics to measure visits, the first story opened on a visit, and how readers found it. Google receives information about the page, browser, device and referring site. First-party cookies help identify repeat visits. Links shared on X carry a campaign label so we can see which stories draw readers from those posts.</p>
<p>You can change your choice using Analytics preferences in the footer. Your selection applies in this browser. Our markets widgets and hiring correction form are separate services provided by TradingView, X and Google Forms. <a href="https://policies.google.com/technologies/partner-sites">How Google uses data from sites that use its services</a>.</p>'''
