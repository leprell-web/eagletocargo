"""Check public hiring sources without changing editorial hiring records."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen


DATA = Path(__file__).resolve().parents[1] / "data"
MAX_PAGE_BYTES = 5_000_000
IGNORED_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer"}
USER_AGENT = "EagletoCargoHiringMonitor/1.0 (public pilot hiring source availability)"
ACCESS_ERROR_TEXT = (
    "access denied",
    "request blocked",
    "verify that you are human",
    "verify you are a human",
    "enable javascript to continue",
    "checking your browser",
)


def normalize(text):
    text = unicodedata.normalize("NFKC", text).replace("’", "'").casefold()
    return " ".join(text.split())


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.main_parts = []
        self.ignored_tag = None
        self.ignored_depth = 0
        self.main_depth = 0

    def handle_starttag(self, tag, attrs):
        if self.ignored_tag:
            if tag == self.ignored_tag:
                self.ignored_depth += 1
        elif tag in IGNORED_TAGS:
            self.ignored_tag = tag
            self.ignored_depth = 1
        elif tag == "main":
            self.main_depth += 1

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag == self.ignored_tag:
            self.ignored_depth -= 1
            if not self.ignored_depth:
                self.ignored_tag = None
        elif tag == "main" and self.main_depth and not self.ignored_tag:
            self.main_depth -= 1

    def handle_data(self, text):
        if not self.ignored_tag and text.strip():
            self.parts.append(text)
            if self.main_depth:
                self.main_parts.append(text)


def fetch_page(url):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urlopen(request, timeout=15) as response:
        payload = response.read(MAX_PAGE_BYTES + 1)
        if len(payload) > MAX_PAGE_BYTES:
            raise ValueError("Source exceeded the page size limit")
        return payload.decode(response.headers.get_content_charset() or "utf-8", errors="replace")


def fetch_rendered_text(source):
    """Read a public career listing that renders its content in the browser."""
    try:
        from playwright.sync_api import Error, expect, sync_playwright
    except ImportError as error:
        raise ValueError("Playwright and Chromium are needed for this career page") from error

    options = source["rendered"]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.environ.get("HIRING_BROWSER_CHANNEL"))
            page = browser.new_page(locale="en-US", timezone_id="America/Kentucky/Louisville")
            page.set_default_timeout(12_000)
            response = page.goto(source["url"], wait_until="domcontentloaded")
            if response and response.status >= 400:
                raise ValueError(f"HTTP {response.status}")

            content = page.frame_locator(options["frame"]).first if "frame" in options else page
            listing = content.locator(options.get("selector", "body")).first
            if listing_ready := options.get("listing_ready"):
                content.locator(listing_ready).first.wait_for(state="attached")
                if not listing.count():
                    return "The job board displayed other listings but did not show the tracked position."
            if placeholder := options.get("loading_text"):
                expect(listing).not_to_contain_text(placeholder, timeout=12_000)
            if detail_control := options.get("detail_control"):
                try:
                    content.locator(detail_control).first.wait_for(state="attached", timeout=15_000)
                except Error:
                    visible = listing.inner_text()
                    if any(normalize(phrase) in normalize(visible) for phrase in source.get("forbidden", ())):
                        return visible
                    raise ValueError("The hiring portal did not display the specific requisition")
            try:
                expect(listing).to_contain_text(source["required"][0], ignore_case=True, timeout=9_000)
            except AssertionError:
                # A changed listing can legitimately lose the expected wording.
                pass
            if options.get("read_inactive_panel"):
                return listing.text_content() or ""
            return listing.inner_text()
    except (Error, AssertionError) as error:
        raise ValueError(f"Chromium could not read the career page ({str(error).splitlines()[0]})") from error


def fetch_application(source):
    """Verify a rendered application form without entering any information."""
    try:
        from playwright.sync_api import Error, TimeoutError, sync_playwright
    except ImportError as error:
        raise ValueError("Playwright and its Chromium browser are needed for this application check") from error

    expected = [normalize(phrase) for phrase in source["required"]]
    closure = [normalize(phrase) for phrase in source.get("forbidden", ())]
    wait_for_state = """([expected, closure]) => {
        const text = document.body?.innerText.toLowerCase().replace(/\\s+/g, ' ') ?? '';
        return expected.every((phrase) => text.includes(phrase)) ||
            closure.some((phrase) => text.includes(phrase));
    }"""
    controls = 'input:not([type="hidden"]):visible, select:visible, textarea:visible'

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.environ.get("HIRING_BROWSER_CHANNEL"))
            context = browser.new_context(locale="en-US", timezone_id="America/Kentucky/Louisville")
            page = context.new_page()
            page.set_default_timeout(12_000)
            page.goto(source["url"], wait_until="domcontentloaded")
            try:
                page.wait_for_function(wait_for_state, arg=[expected, closure])
            except TimeoutError:
                page.goto(source["application_from"], wait_until="domcontentloaded")
                name = re.compile(r"^apply now$", re.I)
                apply_button = page.get_by_role("link", name=name).or_(page.get_by_role("button", name=name)).first
                try:
                    apply_button.click()
                    page = context.pages[-1]
                    page.wait_for_function(wait_for_state, arg=[expected, closure])
                except TimeoutError:
                    pass

            visible = normalize(page.locator("body").inner_text())
            if all(phrase in visible for phrase in expected):
                page.locator(controls).first.wait_for(state="visible")

            destination = urlsplit(page.url)
            application = urlsplit(source["url"])
            on_application_page = (
                destination.netloc == application.netloc
                and destination.path == application.path
                and parse_qs(destination.query) == parse_qs(application.query)
            )
            return visible, on_application_page
    except Error as error:
        raise ValueError(f"Chromium could not verify the application form ({str(error).splitlines()[0]})") from error


def evaluate(source, reviewed, previous):
    checked_at = datetime.now(timezone.utc).isoformat()
    definition = sha256(json.dumps(source, sort_keys=True).encode("utf-8")).hexdigest()
    same_review = previous.get("reviewed") == reviewed and previous.get("url") == source["url"]
    same_definition = same_review and previous.get("definition") == definition
    baseline = previous.get("baseline") if same_definition else None
    application = bool(source.get("application_from"))
    result = {
        "carrier": source["carrier"],
        "name": source["name"],
        "url": source["url"],
        "reviewed": reviewed,
        "definition": definition,
        "baseline": baseline,
        "fingerprint": None,
        "last_good_at": previous.get("last_good_at") if same_definition else None,
        "change_detected_at": previous.get("change_detected_at") if same_definition else None,
    }
    if application:
        preserve_proof = same_definition or (same_review and "definition" not in previous)
        result["application_proof"] = previous.get("application_proof") if preserve_proof else None

    try:
        if application:
            text, on_application_page = fetch_application(source)
            core_text = "\n".join(normalize(phrase) for phrase in source["required"])
        elif "rendered" in source:
            text = normalize(fetch_rendered_text(source))
            core_text = text
        else:
            parser = VisibleText()
            parser.feed(fetch_page(source["url"]))
            parser.close()
            text = normalize(" ".join(parser.parts))
            core_text = normalize(" ".join(parser.main_parts)) or text
    except HTTPError as error:
        return dict(result, status="failed", message=f"HTTP {error.code}")
    except URLError as error:
        return dict(result, status="failed", message=f"Request failed: {error.reason}")
    except (OSError, ValueError, LookupError, HTTPException) as error:
        return dict(result, status="failed", message=f"Could not read source: {error}")

    if not text:
        return dict(result, status="failed", message="No readable page text")

    fingerprint = sha256(core_text.encode("utf-8")).hexdigest()
    result["fingerprint"] = fingerprint
    for phrase in source.get("forbidden", ()):
        if normalize(phrase) in text:
            if application:
                if not on_application_page:
                    return dict(result, status="failed", message="The jobs page displayed closure wording, but the exact application could not be verified")
                result["application_proof"] = {"status": "closed", "checked_at": checked_at}
                return dict(result, status="closed", message=f"Rendered closure wording: {phrase}")
            return change_result(result, checked_at, f"Closure wording found: {phrase}")
    for phrase in source["required"]:
        if normalize(phrase) not in text:
            if application:
                return dict(result, status="failed", message=f"Application form could not be verified ({phrase} missing)")
            if any(error in text for error in ACCESS_ERROR_TEXT):
                return dict(result, status="failed", message="Source displayed an access or browser verification page")
            return change_result(result, checked_at, f"Expected wording missing: {phrase}")
    if application:
        result["application_proof"] = {"status": "open", "checked_at": checked_at}
        return dict(result, status="ok", baseline=fingerprint, last_good_at=checked_at, message="Rendered role and application form verified")
    if baseline and fingerprint != baseline:
        return change_result(result, checked_at, "Page text differs from the saved baseline")
    return dict(result, status="ok", baseline=fingerprint, last_good_at=checked_at, change_detected_at=None, message="Source matches expected wording")


def change_result(result, checked_at, message):
    return dict(result, status="changed", change_detected_at=result["change_detected_at"] or checked_at, message=message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def previous_sources(path):
    if not path or not path.exists():
        return {}, None
    try:
        sources = read_json(path)["sources"]
        if not isinstance(sources, dict) or not all(isinstance(row, dict) for row in sources.values()):
            raise ValueError("Unexpected source data")
        return sources, None
    except (OSError, ValueError, KeyError, TypeError):
        return {}, "Previous report could not be read. The monitor started a new baseline."


def write_summary(report, message):
    labels = {"ok": "Matches", "changed": "Review change", "failed": "Source unavailable", "closed": "Application closed"}
    lines = ["## Pilot hiring source checks", ""]
    if message:
        lines.extend([message, ""])
    lines.extend(["| Source | Result | Detail |", "| --- | --- | --- |"])
    for row in report["sources"].values():
        detail = " ".join(row["message"].split()).replace("|", "\\|")
        lines.append(f'| [{row["name"]}]({row["url"]}) | {labels[row["status"]]} | {detail} |')
    lines.append("")
    summary = "\n".join(lines)
    print(summary)
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_path).open("a", encoding="utf-8") as handle:
            handle.write(summary + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, help="Optional previous run report")
    parser.add_argument("--report", type=Path, required=True, help="JSON report for the site build and next run")
    arguments = parser.parse_args()

    sources = read_json(DATA / "hiring-checks.json")
    checked_dates = {carrier["id"]: carrier["checked"] for carrier in read_json(DATA / "hiring.json")}
    prior, message = previous_sources(arguments.previous)

    with ThreadPoolExecutor(max_workers=4) as executor:
        pending = {
            source["id"]: executor.submit(
                evaluate, source, checked_dates[source["carrier"]], prior.get(source["id"], {})
            )
            for source in sources
        }
        outcomes = {source_id: future.result() for source_id, future in pending.items()}

    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "sources": outcomes}
    arguments.report.parent.mkdir(parents=True, exist_ok=True)
    arguments.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    write_summary(report, message)


if __name__ == "__main__":
    main()
