const securities = new Map(Array.from(document.querySelectorAll('[data-security]'), (item) => [
  item.dataset.security,
  item.dataset.name,
]));

function tradingViewWidget(type, options, title) {
  const frame = document.createElement('div');
  frame.className = 'tradingview-widget-container';

  const canvas = document.createElement('div');
  canvas.className = 'tradingview-widget-container__widget';

  const credit = document.createElement('div');
  credit.className = 'tradingview-widget-copyright';
  const creditLink = document.createElement('a');
  creditLink.href = 'https://www.tradingview.com/';
  creditLink.textContent = 'Market data by TradingView';
  credit.append(creditLink);

  const script = document.createElement('script');
  script.src = `https://s3.tradingview.com/external-embedding/embed-widget-${type}.js`;
  script.async = true;
  script.textContent = JSON.stringify(options);

  const ready = new Promise((resolve) => {
    const observer = new MutationObserver(() => {
      const iframe = frame.querySelector('iframe');
      if (iframe) {
        iframe.title = title;
        complete(true);
      }
    });
    const timer = window.setTimeout(() => complete(false), 9000);
    function complete(loaded) {
      window.clearTimeout(timer);
      observer.disconnect();
      resolve(loaded);
    }
    observer.observe(frame, { childList: true, subtree: true });
    script.addEventListener('error', () => complete(false), { once: true });
  });

  frame.append(canvas, credit, script);
  return { frame, ready };
}

const quoteSlot = document.querySelector('#market-quotes');
const quoteSymbols = Array.from(securities, ([proName, title]) => ({ proName, title }));
quoteSlot.hidden = false;
for (let offset = 0; offset < quoteSymbols.length; offset += 3) {
  const symbols = quoteSymbols.slice(offset, offset + 3);
  const quotes = tradingViewWidget('tickers', {
    symbols,
    isTransparent: true,
    showSymbolLogo: false,
    colorTheme: 'light',
    locale: 'en',
  }, `Delayed U.S. dollar quotes for ${symbols.map(({ title }) => title).join(', ')}`);
  quoteSlot.append(quotes.frame);
  quotes.ready.then((loaded) => {
    if (!loaded) {
      quotes.frame.remove();
      quoteSlot.hidden = !quoteSlot.childElementCount;
    }
  });
}

const chartSlot = document.querySelector('#market-chart');
const chartStatus = document.querySelector('#market-chart-status');
const primary = document.querySelector('#market-primary');
const peer = document.querySelector('#market-peer');

async function renderComparison() {
  const first = primary.value;
  const second = peer.value;
  const firstName = securities.get(first);
  const secondName = securities.get(second);

  for (const option of primary.options) option.disabled = option.value === second;
  for (const option of peer.options) option.disabled = option.value === first;

  chartStatus.textContent = 'Loading the comparison chart…';
  chartStatus.hidden = false;
  chartSlot.hidden = false;

  const widget = tradingViewWidget('symbol-overview', {
    symbols: [[firstName, `${first}|1D`]],
    compareSymbol: { symbol: second, lineColor: '#ad6128', lineWidth: 2 },
    lineColor: '#2962ff',
    chartOnly: true,
    width: '100%',
    height: '100%',
    autosize: true,
    locale: 'en',
    colorTheme: 'light',
    showVolume: false,
    showMA: false,
    hideDateRanges: false,
    hideMarketStatus: true,
    hideSymbolLogo: true,
    scalePosition: 'right',
    scaleMode: 'Percentage',
    chartType: 'line',
    changeMode: 'price-only',
    dateRanges: ['1m|1D', '3m|1D', '12m|1D'],
  }, `Relative share-price movement for ${firstName} and ${secondName}`);

  chartSlot.replaceChildren(widget.frame);
  const loaded = await widget.ready;
  if (!chartSlot.contains(widget.frame)) return;

  if (loaded) {
    chartStatus.hidden = true;
  } else {
    chartSlot.hidden = true;
    chartSlot.replaceChildren();
    chartStatus.textContent = 'The comparison chart is unavailable here. Open either quote above for current market data.';
  }
}

document.querySelector('#market-pair-control').hidden = false;
primary.addEventListener('change', renderComparison);
peer.addEventListener('change', renderComparison);
renderComparison();

const postsForm = document.querySelector('#market-x-form');
const postsSource = document.querySelector('#market-x-source');
const postsSlot = document.querySelector('#market-x-feed');
const postsStatus = document.querySelector('#market-x-status');
let xScript;

function xWidgets() {
  if (!xScript) {
    xScript = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://platform.twitter.com/widgets.js';
      script.async = true;

      const timer = window.setTimeout(() => unavailable(), 9000);
      function unavailable() {
        window.clearTimeout(timer);
        script.remove();
        reject(new Error('X widgets could not be loaded.'));
      }

      script.addEventListener('error', unavailable, { once: true });
      script.addEventListener('load', () => {
        if (window.twttr?.ready) {
          window.twttr.ready((api) => {
            window.clearTimeout(timer);
            resolve(api.widgets);
          });
        } else {
          unavailable();
        }
      }, { once: true });
      document.head.append(script);
    }).catch((error) => {
      xScript = undefined;
      throw error;
    });
  }
  return xScript;
}

function createPostTimeline(option, height) {
  const label = option.textContent;
  const panel = document.createElement('section');
  panel.className = 'market-x-panel';
  const heading = document.createElement('h3');
  const profile = document.createElement('a');
  profile.href = option.value;
  profile.textContent = `${label} on X`;
  heading.append(profile);

  const feed = document.createElement('div');
  const link = document.createElement('a');
  link.className = 'twitter-timeline';
  link.href = option.value;
  link.dataset.height = height;
  link.dataset.dnt = 'true';
  link.textContent = `Open ${label} on X`;
  feed.append(link);
  panel.append(heading, feed);
  return { panel, feed, label };
}

function loadTimelines(widgets, group, timelines) {
  return new Promise((resolve) => {
    const observer = new MutationObserver(checkFrames);
    const timer = window.setTimeout(finish, 9000);

    function visibleFrame({ feed }) {
      const frame = feed.querySelector('iframe');
      // X can leave a collapsed iframe after throttling a public timeline.
      return frame?.clientWidth && frame.clientHeight && getComputedStyle(frame).visibility === 'visible'
        ? frame : null;
    }

    function checkFrames() {
      if (timelines.every(visibleFrame)) finish();
    }

    function finish() {
      observer.disconnect();
      window.clearTimeout(timer);
      resolve(timelines.map(visibleFrame));
    }

    observer.observe(group, { childList: true, subtree: true, attributes: true });
    try {
      widgets.load(group);
      checkFrames();
    } catch {
      finish();
    }
  });
}

postsForm.hidden = false;
postsForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const selection = postsSource.selectedOptions[0];
  const region = selection.dataset.region;
  const options = region
    ? Array.from(postsSource.options).filter((option) => option.dataset.carrierRegion === region)
    : [selection];
  const timelines = options.map((option) => createPostTimeline(option, region ? '400' : '480'));
  const group = document.createElement('div');
  group.className = region ? 'market-x-timelines market-x-timelines--multiple' : 'market-x-timelines';
  group.append(...timelines.map(({ panel }) => panel));
  postsSlot.replaceChildren(group);
  postsSlot.hidden = false;
  postsStatus.textContent = 'Loading posts from X…';
  postsStatus.hidden = false;

  let frames = [];
  try {
    const widgets = await xWidgets();
    if (!postsSlot.contains(group)) return;
    frames = await loadTimelines(widgets, group, timelines);
  } catch {
    // Account links remain usable when the embed script is blocked.
  }
  if (!postsSlot.contains(group)) return;

  timelines.forEach(({ feed, label }, index) => {
    const iframe = frames[index];
    if (iframe) {
      iframe.title = `${label} posts on X`;
    } else {
      feed.replaceChildren();
    }
  });
  const loadedCount = frames.filter(Boolean).length;
  const allLoaded = loadedCount === timelines.length;
  postsStatus.hidden = allLoaded;
  postsStatus.textContent = allLoaded ? '' : 'X could not display every timeline here. Open the selected feeds using the links above.';
});
