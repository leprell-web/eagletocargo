"""Static pilot hiring and interview pages."""

from datetime import date, datetime
from html import escape
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo


HIRING_DATA = Path(__file__).resolve().parents[1] / "data" / "hiring.json"
MAX_STATUS_AGE = 7
LOUISVILLE = ZoneInfo("America/Kentucky/Louisville")


def _records():
    today = datetime.now(LOUISVILLE).date()
    with HIRING_DATA.open(encoding="utf-8") as source:
        carriers = json.load(source)

    report = _source_results()
    flagged_carriers = {
        result["carrier"] for result in (report or {}).values() if result["status"] != "ok"
    }
    for carrier in carriers:
        if application_check := carrier.get("application_check"):
            _apply_application_check(carrier, (report or {}).get(application_check), report is None)

        age = (today - date.fromisoformat(carrier["checked"])).days
        if age > MAX_STATUS_AGE:
            carrier.update(status="unknown", label="Needs recheck")
        elif not application_check and (report is None or carrier["id"] in flagged_carriers):
            carrier.update(status="unknown", label="Source needs recheck")
    return carriers


def _source_results():
    report_path = os.environ.get("HIRING_CHECK_REPORT")
    if not report_path:
        return {}
    try:
        records = json.loads(Path(report_path).read_text(encoding="utf-8"))["sources"]
        for record in records.values():
            if not isinstance(record["carrier"], str) or not isinstance(record["status"], str):
                raise ValueError("Invalid status report")
        return records
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _apply_application_check(carrier, result, monitor_unavailable):
    if result and result.get("reviewed") == carrier["checked"]:
        proof = result.get("application_proof")
        if proof and proof.get("status") in {"open", "closed"}:
            verification_date = datetime.fromisoformat(proof["checked_at"]).astimezone(LOUISVILLE).date()
            if verification_date >= date.fromisoformat(carrier["checked"]):
                carrier["checked"] = verification_date.isoformat()
                if proof["status"] == "closed":
                    carrier.update(
                        status="closed",
                        label="First Officer posting closed",
                        update="UPS’s public application page marked the Louisville First Officer requisition R26031861 closed when checked.",
                        apply="Check UPS Airline Careers for the next First Officer posting and use the job-alert signup there.",
                    )
                    carrier["links"] = [
                        (label, url) for label, url in carrier["links"] if label != "Apply for First Officer"
                    ]
                else:
                    carrier.update(status="open", label="First Officer hiring")

        monitor_unavailable = result["status"] == "failed"

    if monitor_unavailable:
        carrier["status_note"] = "Automated recheck unavailable."


def _date_label(iso_date):
    day = date.fromisoformat(iso_date)
    return f'<time datetime="{iso_date}">{day:%b} {day.day}, {day.year}</time>'


def _status(color, label):
    return (
        f'<span class="careers-status careers-status--{escape(color)}">'
        f'<span aria-hidden="true"></span>{escape(label)}</span>'
    )


def _summary_row(carrier):
    note = _status_note(carrier)
    return f"""
        <tr>
          <th scope="row"><a href="#{escape(carrier['id'])}">{escape(carrier['name'])}</a></th>
          <td>{_status(carrier['status'], carrier['label'])}{note}</td>
          <td>{escape(carrier['hiring_plan'] or 'Unannounced')}</td>
          <td>{_date_label(carrier['checked'])}</td>
        </tr>"""


def _status_note(carrier):
    note = carrier.get("status_note")
    return f'<p class="careers-note">{escape(note)}</p>' if note else ""


def _carrier_detail(carrier):
    sources = "".join(
        f'<li><a href="{escape(url)}">{escape(label)}</a></li>'
        for label, url in carrier["links"]
    )
    slug = escape(carrier["id"])
    return f"""
      <article class="careers-detail" id="{slug}" aria-labelledby="{slug}-heading">
        <header>
          <h3 id="{slug}-heading">{escape(carrier['name'])}</h3>
          <p class="careers-meta">{escape(carrier['base'])} · Checked {_date_label(carrier['checked'])}</p>
          <p class="careers-meta">{_status(carrier['status'], carrier['label'])}</p>
          {_status_note(carrier)}
        </header>
        <div>
          <p>{escape(carrier['update'])}</p>
          <h4>Published requirements</h4>
          <p>{escape(carrier['requirements'])}</p>
          <h4>How to apply</h4>
          <p>{escape(carrier['apply'])}</p>
          <ul class="careers-source-links" aria-label="Official sources">{sources}</ul>
        </div>
      </article>"""


def hiring_teaser():
    """Return a compact list for the homepage's pilot hiring column."""
    teaser_carriers = {"ups", "fedex", "atlas", "cathay"}
    rows = "".join(
        f'<li><a href="hiring.html#{escape(carrier["id"])}">{escape(carrier["name"])}</a>'
        f'{_status(carrier["status"], carrier["label"])}</li>'
        for carrier in _records()
        if carrier["id"] in teaser_carriers
    )
    return f'<ul class="careers-teaser" aria-label="Pilot hiring status">{rows}</ul>'


def hiring_page():
    """Return the pilot hiring tracker and carrier details."""
    carriers = _records()
    rows = "".join(_summary_row(carrier) for carrier in carriers)
    us_carriers = "".join(_carrier_detail(carrier) for carrier in carriers if carrier["region"] == "U.S.")
    international = "".join(
        _carrier_detail(carrier) for carrier in carriers if carrier["region"] == "International"
    )
    return f"""
    <div class="careers-page">
      <header class="careers-intro">
        <h1>Pilot hiring tracker</h1>
        <p>Direct-entry flight deck openings, published minimums and application links for U.S. and international cargo operators.</p>
        <nav class="careers-jumps" aria-label="Pilot hiring page sections">
          <a href="#us-carriers">U.S. carriers</a>
          <a href="#international-carriers">International carriers</a>
          <a href="guides.html">Résumés &amp; interviews</a>
        </nav>
      </header>
      <section class="careers-overview" aria-labelledby="hiring-overview">
        <h2 id="hiring-overview">At a glance</h2>
        <ul class="careers-legend" aria-label="Status key">
          <li>{_status('open', 'Open requisition')}</li>
          <li>{_status('limited', 'Pool or programme')}</li>
          <li>{_status('closed', 'Confirmed closed or filled')}</li>
          <li>{_status('unknown', 'No listing or unconfirmed')}</li>
        </ul>
        <div class="careers-table-wrap" tabindex="0" role="region" aria-label="Pilot hiring comparison table">
          <table class="careers-table">
            <thead>
              <tr>
                <th scope="col">Carrier</th>
                <th scope="col">Status</th>
                <th scope="col">Planned hires</th>
                <th scope="col">Checked</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
        </div>
        <p class="careers-note">Statuses reflect the public sources linked below. A check expires after a week without confirmation. When an automated application recheck is unavailable, the last verified result is shown until it expires. “Unannounced” means a current intake figure could not be confirmed from a public source.</p>
      </section>
      <section class="careers-region" aria-labelledby="us-carriers">
        <h2 id="us-carriers">U.S. carriers</h2>{us_carriers}
      </section>
      <section class="careers-region" aria-labelledby="international-carriers">
        <h2 id="international-carriers">International carriers</h2>{international}
      </section>
    </div>"""


def guides_page():
    """Return original résumé and interview preparation guidance."""
    return """
    <div class="careers-page careers-guide">
      <header class="careers-intro">
        <h1>Résumés &amp; interviews</h1>
        <p>Get your flight time and employment history in order, then prepare for the interview formats each carrier publishes.</p>
        <nav class="careers-jumps" aria-label="Pilot guides page sections">
          <a href="#pilot-resume">Pilot résumé</a>
          <a href="#interview-prep">Interview practice</a>
          <a href="#carrier-formats">Carrier formats</a>
          <a href="hiring.html">Hiring tracker</a>
        </nav>
      </header>

      <section aria-labelledby="pilot-resume">
        <h2 id="pilot-resume">Build a résumé from your logbook</h2>
        <p>Lead with the qualifications a recruiter will check first. Give your name and contact information, then list your certificate or licence, relevant ratings and medical class. Put the flight-time summary near the top and add the date through which the hours are current.</p>
        <ol class="careers-steps">
          <li><strong>Use the carrier’s definitions.</strong> Reconcile your totals with your logbook. Separate total time, pilot in command (PIC), multiengine, turbine and recent time wherever the application asks for them. Categories can overlap. For example, FedEx counts PIC for its minimums as captain or aircraft commander of record.</li>
          <li><strong>Show aircraft, seat and dates.</strong> List employers in reverse chronological order. For each one, show the aircraft, seat and month/year range. If you held a check airman, instructor or special assignment, give it a line and name what you were responsible for.</li>
          <li><strong>Reconcile the application and résumé.</strong> Match dates and hours across the résumé, airline portal and logbook. Keep a separate complete work history for the application, including any school or employment gaps it asks about. For U.S. roles, review your FAA Pilot Records Database entry if you’re eligible, and follow the airline’s instructions for granting access.</li>
          <li><strong>Open the exported PDF.</strong> Verify that it is readable on a phone, the text can be selected and the contact information is correct. Check the carrier’s file list before submitting supporting records through its application portal.</li>
        </ol>
        <div class="careers-example">
          <h3>Example flight-time entry</h3>
          <p class="careers-note">Illustrative hours and dates. Use your own verified time.</p>
          <p><strong>FAA ATP (AMEL) · B737 type rating · FAA First Class medical</strong><br>
          As of Nov. 30, 2026 · 4,240 total · 1,210 PIC · 3,180 multiengine turbine · 510 last 12 months</p>
          <p><strong>B737 First Officer, Example Air</strong> · May 2023–present<br>
          Fly domestic and international Part 121 trips. Assigned to mentor new first officers on company procedures.</p>
        </div>
        <ul class="careers-source-links" aria-label="Official résumé resources">
          <li><a href="https://careers.fedex.com/career-areas/pilot/">FedEx minimums and flight-time FAQ</a></li>
          <li><a href="https://careers.cathaypacific.com/en/careers/application-hints">Cathay’s CV and interview advice</a></li>
          <li><a href="https://prd.faa.gov/">FAA Pilot Records Database</a></li>
        </ul>
      </section>

      <section aria-labelledby="interview-prep">
        <h2 id="interview-prep">Practice by interview format</h2>
        <dl class="careers-practice">
          <div>
            <dt>Recruiter screen</dt>
            <dd>Prepare a short summary of what you fly now, your relevant time, your availability and why this operation fits. Be ready to find your application numbers without paging through your logbook.</dd>
          </div>
          <div>
            <dt>Behavioral panel</dt>
            <dd>Pick real events involving teamwork, feedback and a difficult decision. Briefly set the scene, name your role, explain what you did and say what changed. Practice prompt: “Tell me about a time you spoke up when the crew was under pressure.”</dd>
          </div>
          <div>
            <dt>Situational or technical interview</dt>
            <dd>Practice explaining what information you would verify, who you would bring in and where you would find the controlling reference. Try a tabletop example in which the load paperwork changes near departure and dispatch needs an updated timeline.</dd>
          </div>
          <div>
            <dt>Simulator assessment</dt>
            <dd>Work through the airline’s briefing materials if provided. Practice stating what you’re doing, confirming who has each task, and taking brief instructor feedback into the next run.</dd>
          </div>
          <div>
            <dt>Computer testing or group exercise</dt>
            <dd>Check the device and room requirements in advance. Use the carrier’s practice material where offered. For group exercises, practice asking for missing information and summarizing the group’s decision before time expires.</dd>
          </div>
        </dl>
        <div class="careers-example">
          <h3>One way to answer a panel question</h3>
          <p>“The crew received an amended load sheet close to departure. I was the first officer. I told the captain the figures had changed and coordinated a fresh cross-check with dispatch. We delayed pushback until both pilots had reviewed the corrected paperwork. Afterward, we agreed to call out late revisions immediately in the departure briefing.”</p>
          <p class="careers-note">Fictional practice answer. Use an event you can discuss in your own words.</p>
        </div>
      </section>

      <section class="careers-region" aria-labelledby="carrier-formats">
        <h2 id="carrier-formats">Published carrier formats</h2>
        <article class="careers-detail">
          <header><h3>UPS Airlines</h3></header>
          <div>
            <p>UPS FlightPath describes application review, records review and an interview. The program also names a Hogan assessment during its development pathway. Use your invitation for the specific format if you apply for a direct-entry seat.</p>
            <ul class="careers-source-links"><li><a href="https://www.jobs-ups.com/us/en/ups-flightpath-ii">UPS FlightPath II</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>FedEx Express</h3></header>
          <div>
            <p>FedEx describes remote computer-based testing and a day of in-person panel and situational interviews. Before the panel, practice walking through a decision with a clear description of your role and the outcome.</p>
            <ul class="careers-source-links"><li><a href="https://careers.fedex.com/career-areas/pilot/">FedEx interview FAQ</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Atlas Air</h3></header>
          <div>
            <p>Atlas’s current public careers materials direct pilots to its job board and talent community. Confirm the sequence, paperwork and any assessment materials with the recruiter when invited.</p>
            <ul class="careers-source-links"><li><a href="https://www.atlasairworldwide.com/careers/">Atlas Air Careers</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Cathay Pacific</h3></header>
          <div>
            <p>The First Officer selection page lists an online application, initial interview, simulator assessment, panel, ICAO English test and medical. Review the direct-entry page for current requirements. The cadet route has its own selection criteria.</p>
            <ul class="careers-source-links"><li><a href="https://careers.cathaypacific.com/en/careers/our-teams/pilot/pilot-detail-page">Cathay Flight Crew</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>CMA CGM Air Cargo</h3></header>
          <div>
            <p>The A330F posting describes an initial video or phone call with HR, then technical and HR interviews, a theory test and simulator assessment in Paris, followed by psychometric evaluation.</p>
            <ul class="careers-source-links"><li><a href="https://jobs.cmacgm-group.com/job/First-Officer-A330F/121496-en_GB/">CMA CGM A330F posting</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Cargolux</h3></header>
          <div>
            <p>Cargolux publishes aptitude tests with mandatory online preparation, an assessment center with group exercises and role-play, a simulator screening and an interview with its selection board. It says successful applicants for the screening receive 747 simulator preparation material in advance.</p>
            <ul class="careers-source-links"><li><a href="https://www.cargolux.com/careers/jobs-in-the-air/requirements-selection-process/">Cargolux selection process</a></li></ul>
          </div>
        </article>
      </section>
    </div>"""
