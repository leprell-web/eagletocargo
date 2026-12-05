# EagletoCargo

[Read the publication](https://leprell-web.github.io/eagletocargo/) · [UPS Watch](https://leprell-web.github.io/eagletocargo/ups.html) · [Pilot hiring tracker](https://leprell-web.github.io/eagletocargo/hiring.html)

A GitHub Pages publication for cargo airline news and pilot careers. UPS has a permanent front-page headline, a dedicated archive and the first entry in the hiring tracker.

## Preview

Run the following from this directory with Python 3.9 or later.

```sh
python3 scripts/build.py
python3 -m http.server 8000 --directory dist
```

Open [the preview](http://localhost:8000). Set the SITE_URL environment variable to the public base URL before building to enable absolute share links and social preview metadata.

## Publishing

The Update EagletoCargo workflow builds the site on main, by manual dispatch and at 23 minutes past each hour. Choose GitHub Actions in Settings → Pages → Build and deployment. The workflow publishes dist and saves newly discovered news items so shared story links remain available. GitHub may delay scheduled runs.

## Editing coverage

- News records live in data/news.json. Keep the slug stable when correcting a story. Choose us, world or industry for its desk. Give each item its original source and publication date. The news importer adds headlines and links from public RSS feeds. Editors can add original context in the summary field.
- The front-page fleet report is an editorial selection in scripts/build.py. The UPS Watch strip automatically picks the newest UPS item. Aircraft photos are dated archive images. Attribution and license links appear in Sources & credits.
- Pilot hiring records live in data/hiring.json. Recheck the named role and source before editing the status or verification date. The daily source monitor compares official careers pages against data/hiring-checks.json. Changed or unavailable sources are flagged for review. The site displays older verifications in gray. Announced hiring targets should include their source and time period.
- The markets page uses TradingView and official X embeds. Add the public carrier-list URL to CORPORATE_X_LIST in scripts/markets.py for a combined timeline. The All carriers view loads the four official timelines together. Individual accounts and the latest linked corporate releases are also available.

## Refresh locally

```sh
python3 scripts/news.py
python3 -m pip install playwright==1.58.0
python3 -m playwright install chromium
python3 scripts/check_hiring.py --previous data/hiring-monitor.json --report data/hiring-monitor.json
HIRING_CHECK_REPORT=data/hiring-monitor.json python3 scripts/build.py
```

Fonts and aircraft images carry their own licenses, provided in assets and on the site's credits page.
