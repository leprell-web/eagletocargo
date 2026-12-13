"""Static pilot hiring and interview pages."""

from datetime import date, datetime
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo


HIRING_DATA = Path(__file__).resolve().parents[1] / "data" / "hiring.json"
HIRING_CHECKS = HIRING_DATA.with_name("hiring-checks.json")
CORRECTION_FORM = "https://docs.google.com/forms/d/e/1FAIpQLSdYle9JOEkGcUM8PLqhxxjfhRt9rlnrXhnBMZ99-6m3nQG8GQ/viewform"
CORRECTION_AIRLINE_FIELD = "entry.35902474"
MAX_STATUS_AGE = 7
LOUISVILLE = ZoneInfo("America/Kentucky/Louisville")
ROLE_CHECKS = {
    "fedex": ("fedex-pilot-careers",),
    "atlas": ("atlas-first-officer", "atlas-talent-community"),
    "cathay": ("cathay-flight-crew",),
    "cma-cgm": ("cma-a330f",),
    "cargolux": ("cargolux-first-officer",),
    "emirates": ("emirates-first-officer", "emirates-first-officer-application"),
    "qatar-airways": ("qatar-boeing-first-officer", "qatar-airbus-first-officer"),
    "aerologic": ("aerologic-first-officer",),
    "china-airlines": ("china-airlines-first-officer-registration",),
    "turkish-airlines": ("turkish-airlines-cockpit-listings",),
}


def _records():
    today = datetime.now(LOUISVILLE).date()
    with HIRING_DATA.open(encoding="utf-8") as source:
        carriers = json.load(source)

    report = _source_results()
    checks = json.loads(HIRING_CHECKS.read_text(encoding="utf-8")) if report is not None else []
    for carrier in carriers:
        carrier["reviewed"] = carrier["checked"]
        if report is not None:
            _apply_source_status(carrier, report, checks, today)

        age = (today - date.fromisoformat(carrier["checked"])).days
        if age > MAX_STATUS_AGE and carrier["label"] != "Source needs review":
            carrier.update(status="unknown", label="Needs recheck")
        if carrier["label"] in {"Needs recheck", "Source needs review"}:
            carrier["access"] = "Check carrier site"
    return carriers


def _source_results():
    report_path = os.environ.get("HIRING_CHECK_REPORT")
    if not report_path:
        return None
    try:
        report = json.loads(Path(report_path).read_text(encoding="utf-8"))
        if isinstance(report["sources"], dict):
            return report
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {"sources": {}}


def _observed_date(iso_timestamp, today):
    if not isinstance(iso_timestamp, str):
        return None
    try:
        timestamp = datetime.fromisoformat(iso_timestamp)
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return None
    observed = timestamp.astimezone(LOUISVILLE).date()
    return observed if observed <= today else None


def _source_date(day):
    return f"{day:%b} {day.day}, {day.year}"


def _apply_source_status(carrier, report, checks, today):
    sources = {}
    for check in checks:
        if check["carrier"] != carrier["id"]:
            continue
        entry = report["sources"].get(check["id"])
        if (
            isinstance(entry, dict)
            and entry.get("carrier") == carrier["id"]
            and entry.get("url") == check["url"]
            and entry.get("reviewed") == carrier["reviewed"]
            and entry.get("status") in {"ok", "changed", "closed", "failed"}
        ):
            sources[check["id"]] = entry
        else:
            sources[check["id"]] = {}

    role_checks = ROLE_CHECKS.get(carrier["id"], ())
    for source_id in role_checks:
        sources.setdefault(source_id, {})
    report_date = _observed_date(report.get("checked_at"), today)
    reviewed = date.fromisoformat(carrier["reviewed"])
    if application_check := carrier.get("application_check"):
        _apply_application_check(carrier, sources.setdefault(application_check, {}), reviewed, today)

    last_good_dates = []
    for source_id in role_checks:
        entry = sources[source_id]
        last_good = _observed_date(entry.get("last_good_at"), today)
        if last_good is None and entry.get("status") == "ok":
            last_good = report_date
        last_good_dates.append(last_good)
    if last_good_dates and all(last_good_dates):
        carrier["checked"] = max(reviewed, min(last_good_dates)).isoformat()

    # Kalitta lists the same role through independent application providers.
    # One verified requisition establishes availability even if the other portal is unreadable.
    alternate_verified = False
    if carrier["id"] == "kalitta":
        verified = [
            _observed_date(entry.get("last_good_at"), today) or report_date
            for entry in sources.values() if entry.get("status") == "ok"
        ]
        verification_date = max((day for day in verified if day), default=None)
        if verification_date:
            alternate_verified = True
            carrier.update(checked=max(reviewed, verification_date).isoformat(), status="open",
                           label="First Officer hiring", access="Apply directly")

    changes = [
        _observed_date(entry.get("change_detected_at"), today) or report_date
        for entry in sources.values()
        if entry.get("status") == "changed" or entry.get("change_detected_at")
    ]
    verified_closure = application_check and carrier["status"] == "closed"
    if changes and not (verified_closure or alternate_verified):
        flagged_date = max((day for day in changes if day), default=None)
        note = f"Source change flagged {_source_date(flagged_date)}." if flagged_date else "Source change flagged."
        carrier.update(status="unknown", label="Source needs review", status_note=note)
    else:
        failed_sources = [
            check["name"] for check in checks
            if check["carrier"] == carrier["id"] and sources[check["id"]].get("status") == "failed"
        ]
        if failed_sources:
            when = f" on {_source_date(report_date)}" if report_date else ""
            note = f"Could not recheck {', '.join(failed_sources)}{when}."
            carrier["status_note"] = " ".join(filter(None, (carrier.get("status_note"), note)))


def _apply_application_check(carrier, result, reviewed, today):
    proof = result.get("application_proof")
    if not isinstance(proof, dict):
        return
    verification_date = _observed_date(proof.get("checked_at"), today)
    if not verification_date or verification_date < reviewed:
        return

    if proof.get("status") == "open":
        carrier.update(checked=verification_date.isoformat(), status="open", label="First Officer hiring", access="Apply directly")
    elif proof.get("status") == "closed":
        carrier.update(
            checked=verification_date.isoformat(),
            status="closed",
            label="First Officer posting closed",
            access="Job alerts",
            update="UPS’s public application page marked the Louisville First Officer requisition R26031861 closed when checked.",
            apply="Check UPS Airline Careers for the next First Officer posting and use the job-alert signup there.",
            status_note=f"Application closure verified {_source_date(verification_date)}.",
        )
        carrier["links"] = [(label, url) for label, url in carrier["links"] if label != "Apply for First Officer"]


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
    bid_link = ""
    if bid := carrier.get("bid"):
        bid_link = f'<p class="careers-note"><a href="#{escape(carrier["id"])}-bid">{escape(bid["label"])}</a></p>'
    return f"""
        <tr>
          <th scope="row"><a href="#{escape(carrier['id'])}">{escape(carrier['name'])}</a></th>
          <td>{_status(carrier['status'], carrier['label'])}{bid_link}{note}</td>
          <td>{escape(carrier['access'])}</td>
          <td>{escape(carrier['hiring_plan'] or 'No figure verified')}</td>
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
    correction_url = CORRECTION_FORM + "?" + urlencode({CORRECTION_AIRLINE_FIELD: carrier["name"]})
    bid_note = ""
    if bid := carrier.get("bid"):
        bid_note = f'''<h4 id="{slug}-bid">{escape(bid["heading"])}</h4>
          <p>{escape(bid["text"])}</p>
          <p class="careers-note"><a href="{escape(bid["url"])}">{escape(bid["source"])}</a></p>'''
    reviewed = carrier.get("reviewed", carrier["checked"])
    editorial_date = ""
    if reviewed != carrier["checked"]:
        editorial_date = f'<p class="careers-meta">Carrier notes reviewed {_date_label(reviewed)}</p>'
    return f"""
      <article class="careers-detail" id="{slug}" aria-labelledby="{slug}-heading">
        <header>
          <h3 id="{slug}-heading">{escape(carrier['name'])}</h3>
          <p class="careers-meta">{escape(carrier['base'])} · Status checked {_date_label(carrier['checked'])}</p>
          {editorial_date}
          <p class="careers-meta">{_status(carrier['status'], carrier['label'])}</p>
          {_status_note(carrier)}
        </header>
        <div>
          <p>{escape(carrier['update'])}</p>
          {bid_note}
          <h4>Published requirements</h4>
          <p>{escape(carrier['requirements'])}</p>
          <h4>How to apply</h4>
          <p>{escape(carrier['apply'])}</p>
          <ul class="careers-source-links" aria-label="Hiring sources">{sources}</ul>
          <p class="careers-note"><a href="{escape(correction_url)}">Report a hiring correction for {escape(carrier['name'])}</a></p>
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
        <p>Who’s taking applications, who has hired recently, and what it takes to apply for a seat with each carrier.</p>
        <nav class="careers-jumps" aria-label="Pilot hiring page sections">
          <a href="#us-carriers">U.S. carriers</a>
          <a href="#international-carriers">International carriers</a>
          <a href="guides.html">Resumes &amp; interviews</a>
          <a href="#report-correction">Report an error</a>
        </nav>
      </header>
      <section class="careers-overview" aria-labelledby="hiring-overview">
        <h2 id="hiring-overview">At a glance</h2>
        <ul class="careers-legend" aria-label="Status key">
          <li>{_status('open', 'Open job or recent hires')}</li>
          <li>{_status('limited', 'Intake limited or paused')}</li>
          <li>{_status('closed', 'Confirmed closed or filled')}</li>
          <li>{_status('unknown', 'No listing or unconfirmed')}</li>
        </ul>
        <div class="careers-table-wrap" tabindex="0" role="region" aria-label="Pilot hiring comparison table">
          <table class="careers-table">
            <thead>
              <tr>
                <th scope="col">Carrier</th>
                <th scope="col">Status</th>
                <th scope="col">Application access</th>
                <th scope="col">Planned hires</th>
                <th scope="col">Checked</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
        </div>
        <p class="careers-note">Planned hires are future headcounts announced by the carrier. Dates and counts for past classes appear in the carrier notes below. Status checks expire after seven days. If an automated application check fails, the last verified result is dated and flagged.</p>
      </section>
      <section class="careers-region" aria-labelledby="us-carriers">
        <h2 id="us-carriers">U.S. carriers</h2>{us_carriers}
      </section>
      <section class="careers-region" aria-labelledby="international-carriers">
        <h2 id="international-carriers">International carriers</h2>{international}
      </section>
      <section class="careers-region careers-corrections" aria-labelledby="report-correction">
        <h2 id="report-correction">Report a hiring correction</h2>
        <p>Tell us which listing needs a change and what it should say. Include the airline’s posting if you have a link. We review reports before updating the tracker.</p>
        <p><a href="{CORRECTION_FORM}">Open the full-page form</a></p>
        <iframe title="Pilot hiring correction form" src="{CORRECTION_FORM}?embedded=true" loading="lazy" referrerpolicy="no-referrer"></iframe>
      </section>
    </div>"""


def guides_page():
    """Return original resume and interview preparation guidance."""
    return """
    <div class="careers-page careers-guide">
      <header class="careers-intro">
        <h1>Resumes &amp; interviews</h1>
        <p>Get your flight time and employment history in order, then prepare for the interview formats each carrier publishes.</p>
        <nav class="careers-jumps" aria-label="Pilot guides page sections">
          <a href="#pilot-resume">Pilot resume</a>
          <a href="#interview-prep">Interview practice</a>
          <a href="#pilot-hiring-resources">Pilot hiring resources</a>
          <a href="#carrier-formats">Carrier formats</a>
          <a href="hiring.html">Hiring tracker</a>
        </nav>
      </header>

      <section aria-labelledby="pilot-resume">
        <h2 id="pilot-resume">Build a resume from your logbook</h2>
        <p>Lead with the qualifications a recruiter will check first. Give your name and contact information, then list your certificate or license, relevant ratings and medical class. Put the flight-time summary near the top and add the date through which the hours are current.</p>
        <ol class="careers-steps">
          <li><strong>Use the carrier’s definitions.</strong> Reconcile your totals with your logbook. Separate total time, pilot in command (PIC), multiengine, turbine and recent time wherever the application asks for them. Categories can overlap. For example, FedEx counts PIC for its minimums as captain or aircraft commander of record.</li>
          <li><strong>Show aircraft, seat and dates.</strong> List employers in reverse chronological order. For each one, show the aircraft, seat and month/year range. If you held a check airman, instructor or special assignment, give it a line and name what you were responsible for.</li>
          <li><strong>Reconcile the application and resume.</strong> Match dates and hours across the resume, airline portal and logbook. Keep a separate complete work history for the application, including any school or employment gaps it asks about. For U.S. roles, review your FAA Pilot Records Database entry if you’re eligible, and follow the airline’s instructions for granting access.</li>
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
        <ul class="careers-source-links" aria-label="Official resume resources">
          <li><a href="https://careers.fedex.com/career-areas/pilot/">FedEx minimums and flight-time FAQ</a></li>
          <li><a href="https://careers.cathaypacific.com/en/careers/application-hints">Cathay’s resume and interview advice</a></li>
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

      <section aria-labelledby="pilot-hiring-resources">
        <h2 id="pilot-hiring-resources">Pilot hiring resources</h2>
        <p>Use the airline’s careers page to confirm the opening, requirements and application route. Paid coaching and memberships are optional.</p>
        <dl class="careers-practice">
          <div>
            <dt><a href="https://emeraldcoastinterviewconsulting.com/pilot-interview-prep/">Emerald Coast Interview Consulting</a></dt>
            <dd>Commercial interview prep with online lessons, live group practice and individual coaching.</dd>
          </div>
          <div>
            <dt><a href="https://spitfireelite.com/">Spitfire Elite</a></dt>
            <dd>Commercial mock interviews, coaching, and application and resume reviews. Its <a href="https://spitfireelite.com/resume-templates">civilian and military pilot resume templates</a> are free with email signup.</dd>
          </div>
          <div>
            <dt><a href="https://www.airlineapps.com/jobs/">Airline Apps pilot jobs</a></dt>
            <dd>Application portal for participating airlines. Single applications are free. An optional paid membership adds tools for managing multiple applications.</dd>
          </div>
          <div>
            <dt><a href="https://prd.faa.gov/">FAA Pilot Records Database</a></dt>
            <dd>Eligible U.S. pilots can review their records and authorize a prospective employer to view them.</dd>
          </div>
        </dl>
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
            <p>Atlas’s First Officer Talent Community lists license, flight-time and record requirements. It doesn’t publish a current interview sequence. Keep the supporting training records it asks for and confirm the format with the recruiter if invited.</p>
            <ul class="careers-source-links"><li><a href="https://www.atlasairworldwide.com/careers/job-board/?gh_jid=4194418009">Atlas First Officer Talent Community</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Kalitta Air</h3></header>
          <div>
            <p>Kalitta’s Airline Apps and ADP postings publish different minimums. Compare your experience against the route you use and ask the recruiter for the interview and assessment format if invited.</p>
            <ul class="careers-source-links"><li><a href="https://www.kalittaair.com/careers">Kalitta Air Careers</a></li><li><a href="hiring.html#kalitta">Kalitta application routes</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Cathay Pacific</h3></header>
          <div>
            <p>The direct-entry First Officer page lists an online application, initial interview, simulator assessment, panel, ICAO English test and medical. The cadet process includes an English test, computer-based assessment, interviews, group exercise and medical.</p>
            <ul class="careers-source-links"><li><a href="https://careers.cathaypacific.com/en/careers/our-teams/pilot/pilot-detail-page#tabPilotContent-first-officer-tab">Cathay First Officer selection</a></li><li><a href="https://careers.cathaypacific.com/en/careers/our-teams/pilot/pilot-detail-page#tabPilotContent-cadet-pilot-tab">Cathay cadet pilot program</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>CMA CGM Air Cargo</h3></header>
          <div>
            <p>After screening the application, CMA CGM Air Cargo describes a video or phone call with HR, then technical and HR interviews, a theory test and a simulator assessment in Paris. The posting lists a psychometric evaluation as the final stage.</p>
            <ul class="careers-source-links"><li><a href="https://jobs.cmacgm-group.com/job/First-Officer-A330F/121496-en_GB/">CMA CGM A330F posting</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Cargolux</h3></header>
          <div>
            <p>Cargolux publishes aptitude tests with mandatory online preparation, an assessment center with group exercises and role-play, a simulator screening and a board interview. It supplies preparation materials for both its 747-8F and 747-400F simulators to invitees.</p>
            <ul class="careers-source-links"><li><a href="https://www.cargolux.com/careers/jobs-in-the-air/requirements-selection-process/">Cargolux selection process</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Emirates</h3></header>
          <div>
            <p>Emirates describes a remote round with a recorded video interview, psychometric and abstract reasoning tests, and a live panel. The second round in Dubai includes a simulator assessment, Advanced Compass testing and a medical assessment. Emirates asks candidates to bring certified flight-time records.</p>
            <ul class="careers-source-links"><li><a href="https://www.emiratesgroupcareers.com/pilots/">Emirates pilot selection FAQ</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Qatar Airways</h3></header>
          <div>
            <p>The Boeing and Airbus First Officer postings describe online application and document screening. Reconcile your qualifying jet time, time on type and last flight date with your records. Use your invitation for the interview and assessment sequence.</p>
            <ul class="careers-source-links"><li><a href="https://careers.qatarairways.com/global/JobDetail/Type-Rated-First-Officer-Boeing/68123">Qatar Airways Boeing First Officer posting</a></li><li><a href="https://careers.qatarairways.com/global/JobDetail/Type-Rated-First-Officer-Airbus/70310">Qatar Airways Airbus First Officer posting</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>AeroLogic</h3></header>
          <div>
            <p>The 777F application accepts submissions in English or German and requires fluency in English. Prepare a flight-time breakdown that identifies multipilot, glass-cockpit experience and excludes simulator hours. Confirm interview logistics with the recruiter.</p>
            <ul class="careers-source-links"><li><a href="https://aerologic.aero/career/listing/">AeroLogic cockpit vacancies</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>China Airlines</h3></header>
          <div>
            <p>The domestic commercial pilot route publishes Chinese and English interviews, a simulator test and an overall assessment. Applicants using the English-language First Officer registration should follow the selection instructions they receive for that route.</p>
            <ul class="careers-source-links"><li><a href="https://calcfec.china-airlines.com/pilotresume/chdefault.aspx">China Airlines domestic pilot selection (Chinese)</a></li><li><a href="https://calcfec.china-airlines.com/PilotResume/enDefault.aspx">China Airlines First Officer registration</a></li></ul>
          </div>
        </article>
        <article class="careers-detail">
          <header><h3>Turkish Airlines</h3></header>
          <div>
            <p>Turkish Airlines lists document verification, aviation English and competency assessments, an interview with HR and the relevant technical team, and a pre-employment medical for its captain and First Officer routes. The role posting and candidate invitation specify the applicable steps.</p>
            <ul class="careers-source-links"><li><a href="https://careers.turkishairlines.com/en-US/cockpit-crew">Turkish Airlines Cockpit Crew selection</a></li></ul>
          </div>
        </article>
      </section>
    </div>"""
