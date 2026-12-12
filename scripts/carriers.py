"""Render the cargo carrier directory."""

from dataclasses import dataclass
from html import escape as e


@dataclass(frozen=True)
class Carrier:
    key: str
    url: str
    detail: str
    hiring: str = ""
    name: str = ""


REGIONS = (
    ("us", "U.S.", (
        Carrier("UPS Airlines", "https://www.aircargo.ups.com/", "Louisville, Kentucky", "ups"),
        Carrier("FedEx", "https://www.fedex.com/en-us/shipping/freight/air-freight/international.html",
                "Memphis, Tennessee", "fedex"),
        Carrier("Atlas Air", "https://www.atlasair.com/cargo-services/overview/",
                "U.S. cargo charter and aircraft leasing", "atlas"),
        Carrier("Kalitta Air", "https://www.kalittaair.com/services/cargo-services",
                "Michigan-based cargo charter", "kalitta"),
        Carrier("United Cargo", "https://www.unitedcargo.com/en/us/", "United Airlines’ belly cargo network"),
    )),
    ("international", "Canada", (
        Carrier("Air Canada Cargo", "https://www.aircanada.com/cargo/", "Air Canada’s freighter and belly cargo network"),
        Carrier("Cargojet", "https://cargojet.com/", "Canadian overnight cargo airline"),
    )),
    ("asia-pacific", "Asia-Pacific", (
        Carrier("Air China Cargo", "https://www.airchinacargo.com/",
                "Freighter operator and Air China’s cargo partner"),
        Carrier("Cathay Cargo", "https://www.cathaycargo.com/en-us/home.html", "Hong Kong", "cathay"),
        Carrier("China Airlines Cargo", "https://cargo.china-airlines.com/", "Taiwan", "china-airlines"),
        Carrier("China Cargo Airlines", "https://www.iata.org/en/about/members/airline-list/china-cargo-airlines-/297/",
                "Shanghai freighter airline under China Eastern Air Logistics"),
        Carrier("China Eastern Airlines", "https://www.iata.org/en/about/members/airline-list/china-eastern/58/",
                "Shanghai passenger airline with belly cargo capacity"),
        Carrier("China Southern Cargo", "https://cargo.csair.com/", "Guangzhou, China"),
        Carrier("EVA Air Cargo", "https://www.brcargo.com/", "Taiwan"),
        Carrier("Korean Air Cargo", "https://cargo.koreanair.com/en", "South Korea"),
        Carrier("Singapore Airlines Cargo", "https://www.iata.org/en/about/members/airline-list/singapore-airlines/177/",
                "Singapore"),
    )),
    ("europe", "Europe", (
        Carrier("AeroLogic", "https://aerologic.aero/about-us/",
                "Leipzig-based Lufthansa Cargo and DHL Express joint venture", "aerologic"),
        Carrier("Air France-KLM Cargo", "https://www.airfranceklm.com/en/our-strengths/cargo",
                "Air France, KLM and Martinair cargo network", name="Air France–KLM Martinair Cargo"),
        Carrier("Cargolux", "https://www.cargolux.com/", "Luxembourg", "cargolux"),
        Carrier("CMA CGM Air Cargo", "https://cmacgm-group.com/en/group-and-vision/our-activities/air-freight",
                "French container shipping group’s air cargo operation", "cma-cgm"),
        Carrier("DHL Aviation", "https://www.dhl.com/us-en/home/aviation-cargo.html",
                "DHL Express’s international airline network"),
        Carrier("IAG Cargo", "https://www.iagcargo.com/en/network/",
                "Cargo network for British Airways and other IAG airlines"),
        Carrier("Lufthansa Cargo", "https://www.lufthansa-cargo.com/en/", "Germany"),
    )),
    ("middle-east", "Middle East and Türkiye", (
        Carrier("Emirates SkyCargo", "https://www.skycargo.com/", "Dubai, UAE", "emirates"),
        Carrier("Etihad Cargo", "https://www.etihadcargo.com/en", "Abu Dhabi, UAE"),
        Carrier("Qatar Airways Cargo", "https://www.qrcargo.com/s/", "Doha, Qatar", "qatar-airways"),
        Carrier("Turkish Cargo", "https://www.turkishcargo.com/", "Istanbul, Türkiye", "turkish-airlines"),
    )),
    ("africa", "Africa", (
        Carrier("Ethiopian Cargo", "https://cargo.ethiopianairlines.com/", "Addis Ababa, Ethiopia"),
    )),
    ("latin-america", "Latin America", (
        Carrier("Avianca Cargo", "https://www.aviancacargo.com/", "Colombia"),
        Carrier("LATAM Cargo", "https://web.latamcargo.com/en/", "LATAM’s South American cargo network"),
    )),
)


def _carrier_row(carrier, latest, reading_url):
    name = carrier.name or carrier.key
    links = []
    if latest:
        links.append(f'<a href="{e(reading_url(latest))}" aria-label="Latest dispatch for {e(name)}: '
                     f'{e(latest["title"])}">Latest dispatch</a>')
    if carrier.hiring:
        links.append(f'<a href="hiring.html#{e(carrier.hiring)}" '
                     f'aria-label="Pilot hiring at {e(name)}">Pilot hiring</a>')
    shortcuts = f'<div class="directory-links">{"".join(links)}</div>' if links else ""
    return (f'<li><a class="directory-carrier" href="{e(carrier.url)}">{e(name)}</a>'
            f'<p class="directory-detail">{e(carrier.detail)}</p>{shortcuts}</li>')


def directory_page(news, reading_url):
    """Link each carrier's newest dispatch to its article or original publisher."""
    latest = {}
    for row in sorted(news, key=lambda item: item["date"], reverse=True):
        latest.setdefault(row["carrier"], row)

    jumps = []
    groups = []
    for region_id, region_name, carriers in REGIONS:
        jumps.append(f'<a href="#{region_id}">{e(region_name)}</a>')
        rows = "".join(_carrier_row(carrier, latest.get(carrier.key), reading_url) for carrier in carriers)
        groups.append(f'<section class="directory-group" id="{region_id}" aria-labelledby="{region_id}-title">'
                      f'<h2 id="{region_id}-title">{e(region_name)}</h2><ul class="directory-list">{rows}</ul></section>')

    return ('<div class="sectionpage"><h1>Carrier directory</h1>'
            '<p class="intro">Airlines and cargo networks by home region, with links to recent coverage and pilot hiring.</p>'
            f'<nav class="directory-jump" aria-label="Carrier regions">{"".join(jumps)}</nav>'
            f'<div class="directory-grid">{"".join(groups)}</div></div>')
