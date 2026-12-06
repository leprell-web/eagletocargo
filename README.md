# EagletoCargo

[Read the publication](https://leprell-web.github.io/eagletocargo/) · [UPS Watch](https://leprell-web.github.io/eagletocargo/ups.html) · [Pilot hiring tracker](https://leprell-web.github.io/eagletocargo/hiring.html)

A GitHub Pages publication for cargo airline news and pilot careers. UPS Watch has its own archive and a spot below the day's lead.

## Preview

Run the following from this directory with Python 3.9 or later.

```sh
python3 scripts/build.py
python3 -m http.server 8000 --directory dist
```

Open [the preview](http://localhost:8000). Set `SITE_URL` to the public base address to preview canonical URLs, social previews, the sitemap and the RSS feed. Run `python3 scripts/check_site.py` with the same environment to validate the edition.

## Publishing

The Update EagletoCargo workflow builds the site on main, by manual dispatch and at 23 minutes past each hour. Choose GitHub Actions in Settings → Pages → Build and deployment. The workflow publishes dist and saves newly discovered news items so shared story links remain available. GitHub may delay scheduled runs.

To use an IONOS domain with the existing publication, save the custom domain in the repository’s Pages settings, then configure the domain’s DNS at IONOS. A `www` CNAME points to `leprell-web.github.io`. An apex domain uses the records in [GitHub’s custom domain instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site). The scheduled job gets the public site URL from GitHub Pages for share links.

If the files themselves will live at IONOS, configure the build’s `SITE_URL` for that address and add deployment of the contents of `dist/` to the IONOS web root after each scheduled build. Use the hosting account’s SFTP credentials stored as GitHub Actions secrets. A one-time upload publishes that edition only. [IONOS SFTP setup](https://www.ionos.com/help/hosting/setting-up-and-managing-ftp-access/creating-an-sftp/ssh-account/)

## Search and feeds

The build puts section pages, written briefs and editorial fleet analysis in `sitemap.xml`. A dispatch that consists of an outside headline and link keeps its share URL and is marked `noindex,follow`. The latest 30 dispatches also appear in `feed.xml`. Core stories, sources and hiring records are present in the initial HTML. The publication check runs on each deployment and verifies page metadata, internal links and anchors, sitemap membership and RSS permalinks.

The public homepage includes a Google verification tag scoped to the GitHub Pages edition. Keep this tag in place for the verified owner. For indexing reports, verify the exact public URL prefix in [Google Search Console](https://search.google.com/search-console) and [Bing Webmaster Tools](https://www.bing.com/webmasters/), then submit that edition’s `sitemap.xml`. When moving to a custom domain, use its public URL for the build, verify the new address and redirect old URLs to the matching pages. A host-root build also publishes `/robots.txt` with the sitemap location. On a project path such as `/eagletocargo/`, the host owner controls `/robots.txt`.

## Sharing on X and measuring traffic

The EagletoCargo GA4 property uses Louisville time. Visits begin when a reader allows audience analytics. Use the footer’s Analytics preferences control to change that choice. The web stream is enabled only on the exact published address in `scripts/analytics.py`. When moving to a custom domain, update the stream’s Website URL in GA4 and add the new canonical site address to `STREAMS` with the same public measurement ID before deploying. This keeps the publication’s traffic history together.

Use the story’s **Share on X** link or the Rumor Desk analysis’s **Share this question on X** link to open the X composer. The link in the draft points to that specific EagletoCargo page and carries `utm_source=x`, `utm_medium=social` and `utm_campaign=eagletocargo`. If you compose a post directly in X, append `?utm_source=x&utm_medium=social&utm_campaign=eagletocargo` to the clean story URL. Anyone using a share link includes the same campaign tags, so `x / social` counts attributable visits from both publisher posts and reader shares. [Google Analytics campaign tagging](https://support.google.com/analytics/answer/10917952)

In GA4, open **Reports → Acquisition → Traffic acquisition**. Choose the last 28 complete days and use **Compare → Previous period**. Record Sessions and Engaged sessions for all traffic, then switch the table dimension to **Session source / medium** and record the same counts for `x / social`. Use the raw counts for periods with no baseline. [GA4 Traffic acquisition](https://support.google.com/analytics/answer/12923437) · [GA4 date comparisons](https://support.google.com/analytics/answer/13412290)

To see which stories brought visitors in, open **Reports → Engagement → Landing page** and add **Session source / medium** as the secondary dimension. Read Sessions and Engaged sessions by story path for `x / social`. If the Landing page report is absent from the menu, use **Traffic acquisition** with **Session source / medium** as the primary dimension and **Landing page + query string** as the secondary dimension. [GA4 Landing page report](https://support.google.com/analytics/answer/12931766)

## Editing coverage

- News records live in data/news.json. Keep the slug stable when correcting a story. Choose us, world or industry for its desk. Give each item its original source and publication date. The news importer adds headlines and links from public RSS feeds. For an original brief, add an editorial `summary`, its first publication date in `published_at`, and additional paragraphs in `body` if needed. Include a time and UTC offset when known. Use `updated_at` only for a substantive editorial change. Keep the external source date in `date`. Set `source_date_label` to “Source checked” for an observed listing without a dated announcement.
- Choose a major development for the lead by adding a short ISO date in `lead_through` to its news record. The selection expires on that date at the end of the Louisville day, or after its first week of publication, whichever comes first. The default lead is the latest eligible news from any desk. Recruiting listings run in the dispatches and the hiring tracker. A story can lead with or without an aircraft photo. Photo captions give the date and credit.
- Use American English in editorial copy, including “resume,” “license” and “program.” Keep official names and attributed publisher headlines as issued.
- Pilot hiring records live in data/hiring.json. Recheck the named role and source before editing the status or verification date. Record how a pilot can apply in the access field. When a carrier or its pilot union confirms past hires, include the date, number if available and source in the carrier notes. Reserve hiring_plan for a published future target with a defined time period.
- The daily hiring monitor checks official career pages against data/hiring-checks.json. It flags changes and temporary outages. The tracker dates each status and shows expired verifications in gray. A past class and a talent-community signup are separate pieces of evidence.
- The markets page uses TradingView and official X embeds. Readers can compare two companies in U.S. dollars or load posts for a region or individual company. The optional CORPORATE_X_LIST setting in scripts/markets.py accepts a public X List. Linked corporate releases come from the news archive.

## Rumor Desk

To add a tip, edit `data/rumor-features.json` using the UPS widebody feature as a model. Give the question a unique slug, a date and a status. Describe who raised it, what the public evidence supports, and what would settle it. An attributed public discussion or a tip provided to the editor can start a question. Only describe multiple sources when they actually spoke independently. When a carrier confirms or contradicts a tip, keep its original slug and add an update with the new source. The page has a permanent address and a Share on X link.

For a short link to a public conversation, add its date, source, topic, URL and a neutral headline to `data/rumor-links.json`. The desk labels these editor selections. Editorial features and forum links stay on the Rumor Desk. The homepage lead comes from the news archive.

The hourly workflow checks public board feeds. The desk displays the reachability of each source. Potential bankruptcy and financial-distress discussions require an editorial check against filings or a company statement. To inspect private review candidates on your own computer, run `python3 scripts/rumors.py --review-file /private/path/review.json` with a private path outside the publication. The public workflow does not request that file.

Reddit ended public RSS on November 13, 2026. Editor-selected links can still point directly to public threads. An existing approved Reddit application can use the optional OAuth integration while its access remains valid. Store its `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` in repository Actions secrets, with `REDDIT_REFRESH_TOKEN` if its authorization uses a refresh token. Set the repository variable `REDDIT_USER_AGENT` to the descriptive identity of the approved application. A previously issued `REDDIT_ACCESS_TOKEN` is also supported until it expires. Reddit announced changes to legacy access beginning January 2027 and ending in March. [Reddit’s transition dates](https://support.reddithelp.com/hc/en-us/articles/55472297340308-Changelog-November-10-2026) · [Reddit Data API](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki)

## Refresh locally

```sh
python3 scripts/news.py
python3 -m pip install playwright==1.58.0
python3 -m playwright install chromium
python3 scripts/check_hiring.py --previous data/hiring-monitor.json --report data/hiring-monitor.json
HIRING_CHECK_REPORT=data/hiring-monitor.json python3 scripts/build.py
```

Fonts and aircraft images carry their own licenses, provided in assets and on the site's credits page.
