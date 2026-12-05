# EagletoCargo

[Read the publication](https://leprell-web.github.io/eagletocargo/) · [UPS Watch](https://leprell-web.github.io/eagletocargo/ups.html) · [Pilot hiring tracker](https://leprell-web.github.io/eagletocargo/hiring.html)

A GitHub Pages publication for cargo airline news and pilot careers. UPS Watch has its own archive and a spot below the day's lead.

## Preview

Run the following from this directory with Python 3.9 or later.

```sh
python3 scripts/build.py
python3 -m http.server 8000 --directory dist
```

Open [the preview](http://localhost:8000). Set the SITE_URL environment variable to the public base URL before building to enable absolute share links and social preview metadata.

## Publishing

The Update EagletoCargo workflow builds the site on main, by manual dispatch and at 23 minutes past each hour. Choose GitHub Actions in Settings → Pages → Build and deployment. The workflow publishes dist and saves newly discovered news items so shared story links remain available. GitHub may delay scheduled runs.

To use an IONOS domain with the existing publication, save the custom domain in the repository’s Pages settings, then configure the domain’s DNS at IONOS. A `www` CNAME points to `leprell-web.github.io`. An apex domain uses the records in [GitHub’s custom domain instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site). The scheduled job gets the public site URL from GitHub Pages for share links.

If the files themselves will live at IONOS, configure the build’s `SITE_URL` for that address and add deployment of the contents of `dist/` to the IONOS web root after each scheduled build. Use the hosting account’s SFTP credentials stored as GitHub Actions secrets. A one-time upload publishes that edition only. [IONOS SFTP setup](https://www.ionos.com/help/hosting/setting-up-and-managing-ftp-access/creating-an-sftp/ssh-account/)

## Editing coverage

- News records live in data/news.json. Keep the slug stable when correcting a story. Choose us, world or industry for its desk. Give each item its original source and publication date. The news importer adds headlines and links from public RSS feeds. Editors can add original context in the summary field.
- Choose a major development for the lead by adding a short ISO date in `lead_through` to its news record. The selection expires on that date at the end of the Louisville day, or after its first week of publication, whichever comes first. The default lead is the latest eligible news from any desk. Recruiting listings run in the dispatches and the hiring tracker. A story can lead with or without an aircraft photo. Photo captions give the date and credit.
- Use American English in editorial copy, including “resume,” “license” and “program.” Keep official names and attributed publisher headlines as issued.
- Pilot hiring records live in data/hiring.json. Recheck the named role and source before editing the status or verification date. Record how a pilot can apply in the access field. When a carrier or its pilot union confirms past hires, include the date, number if available and source in the carrier notes. Reserve hiring_plan for a published future target with a defined time period.
- The daily hiring monitor checks official career pages against data/hiring-checks.json. It flags changes and temporary outages. The tracker dates each status and shows expired verifications in gray. A past class and a talent-community signup are separate pieces of evidence.
- The markets page uses TradingView and official X embeds. Readers can compare two companies in U.S. dollars or load posts for a region or individual company. The optional CORPORATE_X_LIST setting in scripts/markets.py accepts a public X List. Linked corporate releases come from the news archive.

## Refresh locally

```sh
python3 scripts/news.py
python3 -m pip install playwright==1.58.0
python3 -m playwright install chromium
python3 scripts/check_hiring.py --previous data/hiring-monitor.json --report data/hiring-monitor.json
HIRING_CHECK_REPORT=data/hiring-monitor.json python3 scripts/build.py
```

Fonts and aircraft images carry their own licenses, provided in assets and on the site's credits page.
