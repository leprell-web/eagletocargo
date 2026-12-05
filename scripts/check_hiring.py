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
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DATA = Path(__file__).resolve().parents[1] / "data"
MAX_PAGE_BYTES = 5_000_000
IGNORED_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer"}
USER_AGENT = "EagletoCargoHiringMonitor/1.0 (public pilot hiring source availability)"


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


def evaluate(source, reviewed, previous):
    same_review = previous.get("reviewed") == reviewed and previous.get("url") == source["url"]
    baseline = previous.get("baseline") if same_review else None
    result = {
        "carrier": source["carrier"],
        "name": source["name"],
        "url": source["url"],
        "reviewed": reviewed,
        "baseline": baseline,
        "fingerprint": None,
    }

    try:
        parser = VisibleText()
        parser.feed(fetch_page(source["url"]))
        parser.close()
    except HTTPError as error:
        return dict(result, status="failed", message=f"HTTP {error.code}")
    except URLError as error:
        return dict(result, status="failed", message=f"Request failed: {error.reason}")
    except (OSError, ValueError, LookupError, HTTPException) as error:
        return dict(result, status="failed", message=f"Could not read source: {error}")

    text = normalize(" ".join(parser.parts))
    if not text:
        return dict(result, status="failed", message="No readable page text")

    core_text = normalize(" ".join(parser.main_parts)) or text
    fingerprint = sha256(core_text.encode("utf-8")).hexdigest()
    result["fingerprint"] = fingerprint
    for phrase in source.get("forbidden", ()):
        if normalize(phrase) in text:
            return dict(result, status="changed", message=f"Closure wording found: {phrase}")
    for phrase in source["required"]:
        if normalize(phrase) not in text:
            return dict(result, status="changed", message=f"Expected wording missing: {phrase}")
    if baseline and fingerprint != baseline:
        return dict(result, status="changed", message="Page text differs from the saved baseline")
    return dict(result, status="ok", baseline=fingerprint, message="Source matches expected wording")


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
    labels = {"ok": "Matches", "changed": "Review change", "failed": "Source unavailable"}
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
