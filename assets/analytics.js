(() => {
  const settings = document.currentScript?.dataset;
  const measurementId = settings?.measurementId || "";
  const banner = document.querySelector("[data-analytics-consent]");
  const openButton = document.querySelector("[data-analytics-open]");
  const allowButton = banner?.querySelector('[data-analytics-choice="allow"]');
  const declineButton = banner?.querySelector('[data-analytics-choice="decline"]');
  if (!/^G-[A-Z0-9]{4,20}$/.test(measurementId) || !settings?.siteUrl ||
      !allowButton || !declineButton || !openButton) return;

  let site;
  let page;
  try {
    site = new URL(settings.siteUrl);
    page = new URL(document.querySelector('link[rel="canonical"]')?.href || location.href);
  } catch {
    return;
  }
  if (site.protocol !== "https:" || site.origin !== location.origin) return;

  const basePath = site.pathname.replace(/\/+$/, "");
  const cookiePath = basePath + "/";
  const siteRoot = location.pathname === basePath || location.pathname.startsWith(cookiePath);
  const route = page.pathname.slice(cookiePath.length);
  const safeRoute = /^(?:[a-z0-9]+(?:-[a-z0-9]+)*\.html|(?:stories|rumors)\/[a-z0-9]+(?:-[a-z0-9]+)*\.html)?$/;
  if (!siteRoot || page.origin !== site.origin || !page.pathname.startsWith(cookiePath) || !safeRoute.test(route)) return;

  // The consent value is scoped to this Pages project and GA property.
  const consentKey = `eagletocargo:analytics:v1:${cookiePath}:${measurementId}`;
  const disableKey = "ga-disable-" + measurementId;
  const cookiePrefix = "eagletocargo";
  const layerName = "eagletoCargoAnalytics";
  const adsDenied = { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied" };
  const title = banner.querySelector("[data-analytics-title]");
  const status = document.querySelector("[data-analytics-status]");

  function safeCampaign(search) {
    const params = new URLSearchParams(search);
    // Accept short editorial labels, never raw query terms, addresses, URLs, or click IDs.
    const token = key => {
      const values = params.getAll(key);
      const value = values.length === 1 ? values[0] : "";
      return value.length <= 64 && /^[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*$/i.test(value) &&
        !/\d{7}|(?:^|[-_])(?:email|phone|password|token|address)(?:[-_]|$)/i.test(value) ? value : "";
    };
    const fields = {};
    for (const [parameter, field] of [
      ["utm_source", "campaign_source"], ["utm_medium", "campaign_medium"],
      ["utm_campaign", "campaign_name"], ["utm_content", "campaign_content"],
      ["utm_id", "campaign_id"],
    ]) {
      const value = token(parameter);
      if (value) fields[field] = value;
    }
    return fields;
  }

  function safeReferrer(value) {
    try {
      const referrer = new URL(value);
      if (/^https?:$/.test(referrer.protocol) && !referrer.username && !referrer.password &&
          /^(?:[a-z0-9-]+\.)+[a-z]{2,63}$/i.test(referrer.hostname) &&
          !/\.(?:test|local|localhost|internal|example|invalid)$/i.test(referrer.hostname)) {
        return referrer.protocol + "//" + referrer.hostname;
      }
    } catch {
      // A direct visit has no referrer.
    }
    return "";
  }

  const view = {
    page_location: page.origin + page.pathname,
    page_referrer: safeReferrer(document.referrer),
    page_title: document.title.slice(0, 150),
    ...safeCampaign(location.search),
  };

  let choice = null;
  let reviewed = false;
  let canPersist = true;
  let tag = null;
  window[disableKey] = true;

  function readChoice() {
    try {
      const value = localStorage.getItem(consentKey);
      return value === "allow" || value === "decline" ? value : null;
    } catch {
      canPersist = false;
      return null;
    }
  }

  function saveChoice(value) {
    try {
      localStorage.setItem(consentKey, value);
      canPersist = true;
    } catch {
      canPersist = false;
    }
  }

  function clearAnalyticsCookies() {
    const propertyCookie = "_ga_" + measurementId.slice(2);
    const cookieNames = new Set([cookiePrefix + "_ga", cookiePrefix + propertyCookie, propertyCookie]);
    try {
      for (const cookie of document.cookie.split(";")) {
        const name = cookie.trim().split("=", 1)[0];
        if (/^eagletocargo_{1,2}ga(?:_[A-Z0-9]+)?$/i.test(name)) cookieNames.add(name);
      }
      for (const name of cookieNames) {
        for (const path of new Set(["/", cookiePath, basePath].filter(Boolean))) {
          const expired = `${name}=; Max-Age=0; Path=${path}; Secure; SameSite=Lax`;
          document.cookie = expired;
          document.cookie = expired + "; Domain=" + location.hostname;
        }
      }
    } catch {
      // The opt-out flag still applies when cookie access is unavailable.
    }
  }

  function command() {
    window[layerName].push(arguments);
  }

  function queueCommands() {
    const configuration = {
      ...view,
      send_page_view: false,
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      cookie_domain: "none",
      cookie_path: cookiePath,
      cookie_prefix: cookiePrefix,
    };
    window[layerName] = [];
    command("consent", "default", { ...adsDenied, analytics_storage: "denied" });
    command("consent", "update", { ...adsDenied, analytics_storage: "granted" });
    command("set", { ...configuration, ads_data_redaction: true, url_passthrough: false });
    command("js", new Date());
    command("config", measurementId, configuration);
    command("event", "page_view", { ...view, send_to: measurementId });
  }

  function loadTag() {
    if (tag) return;
    const anchor = location.hash.slice(1);
    const knownAnchor = /^[a-z][a-z0-9_-]*$/i.test(anchor) && document.getElementById(anchor);
    const cleanAddress = page.pathname + (knownAnchor ? location.hash : "");
    try {
      // Some tag bootstrap paths read location directly, even with a clean page_location.
      if (location.pathname + location.search + location.hash !== cleanAddress) {
        history.replaceState(history.state, "", cleanAddress);
      }
    } catch {
      window[disableKey] = true;
      return;
    }
    queueCommands();
    const url = new URL("https://www.googletagmanager.com/gtag/js");
    url.search = new URLSearchParams({ id: measurementId, l: layerName });
    tag = document.createElement("script");
    tag.async = true;
    tag.referrerPolicy = "no-referrer";
    tag.src = url.href;
    tag.addEventListener("error", () => {
      tag.remove();
      tag = null;
    }, { once: true });
    document.head.append(tag);
  }

  function showBanner(show, moveFocus = false) {
    banner.hidden = !show;
    openButton.setAttribute("aria-expanded", String(show));
    if (moveFocus) (show ? title : openButton)?.focus({ preventScroll: true });
  }

  function applyChoice(value) {
    const changed = choice !== value;
    choice = value;
    window[disableKey] = choice !== "allow";
    if (choice === "allow") loadTag();
    else if (changed || choice === "decline") clearAnalyticsCookies();
  }

  function syncChoice() {
    if (!canPersist) return;
    const value = readChoice();
    if (canPersist && value !== choice) {
      applyChoice(value);
      if (!reviewed) showBanner(!value);
    }
  }

  applyChoice(readChoice());
  openButton.hidden = false;
  showBanner(!choice);

  openButton.addEventListener("click", () => {
    reviewed = banner.hidden;
    showBanner(reviewed, reviewed);
  });
  banner.addEventListener("keydown", event => {
    if (event.key === "Escape" && reviewed) {
      reviewed = false;
      showBanner(false, true);
    }
  });
  for (const button of [allowButton, declineButton]) {
    button.addEventListener("click", () => {
      const value = button.dataset.analyticsChoice;
      applyChoice(value);
      saveChoice(value);
      const hadReview = reviewed;
      reviewed = false;
      showBanner(false, hadReview);
      if (!hadReview) document.querySelector(".skip")?.focus({ preventScroll: true });
      if (status) {
        const message = value === "allow" ? "Analytics allowed." : "Analytics declined.";
        status.textContent = canPersist ? message : message + " Your choice applies to this page.";
      }
    });
  }
  window.addEventListener("storage", event => {
    if (event.key === consentKey || event.key === null) syncChoice();
  });
  window.addEventListener("pageshow", event => {
    if (event.persisted) syncChoice();
  });
})();
