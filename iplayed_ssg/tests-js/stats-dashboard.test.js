/**
 * Tests for static/js/stats-dashboard.js.
 *
 * The fixture mirrors templates/index.html: a `[data-stats-root]` section
 * with `data-completions-url` / `data-games-base-url` and every element id
 * the script queries. `fetch` is mocked with a small completions.json
 * payload (same shape as iplayed_cli/data/completions.json) and a global
 * `Chart` constructor is stubbed.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { runScript, setBody, click, parseCssColor, readScript, listScripts } from './helpers.js';

/** Minimal Chart.js stub: records instances, exposes the mutable defaults the script sets. */
function installFakeChart() {
  class FakeChart {
    constructor(el, config) {
      this.el = el;
      this.config = config;
      FakeChart.instances.push(this);
    }
  }
  FakeChart.instances = [];
  FakeChart.defaults = { color: '', font: {}, plugins: { tooltip: {} } };
  window.Chart = FakeChart;
  return FakeChart;
}

function statsFixture({ completionsUrl = '/completions.json', gamesBaseUrl = '/games/' } = {}) {
  return `
  <section class="stats content" data-stats-root${completionsUrl ? ` data-completions-url="${completionsUrl}"` : ''}${
    gamesBaseUrl ? ` data-games-base-url="${gamesBaseUrl}"` : ''
  }>
    <div class="stats-dashboard">
      <h2>Time played <span id="hoursPlayedRange" class="stats-card__range"></span></h2>
      <div id="hoursPlayedDisplay">
        <span id="hoursCell">—</span>
        <span id="gamesMonthsCell">—</span>
        <span id="avgPerMonthCell">—</span>
      </div>
      <div id="recentCompletions" class="stats-list"></div>
      <div id="year-tabs" class="stats-tabs" role="tablist"></div>
      <div id="monthly-heatmap" class="stats-heatmap" role="grid"></div>
      <div id="month-detail" class="stats-heatmap__detail">Select a month to view completions.</div>
      <canvas id="platformHistogram"></canvas>
      <canvas id="ratingHistogram"></canvas>
      <canvas id="genreComparison"></canvas>
      <div id="topGamesByGenre" class="stats-list"></div>
    </div>
  </section>`;
}

const COMPLETIONS = [
  {
    game: { slug: 'celeste', name: 'Celeste', cover: { url: 'https://img.test/celeste.jpg' }, genres: [{ name: 'Platformer' }] },
    completion: { completed_at: '2024-01-15T12:00:00', hours_played: 10, rating: 9, played_platforms: [{ name: 'PC' }] },
  },
  {
    game: { slug: 'hollow-knight', name: 'Hollow Knight', genres: [{ name: 'Metroidvania' }] },
    completion: { completed_at: '2024-01-20T12:00:00', hours_played: 5, rating: null, played_platforms: [{ name: 'PC' }, { name: 'Switch' }] },
  },
  {
    game: { slug: 'mario-odyssey', name: 'Super Mario Odyssey', genres: [{ name: 'Platformer' }] },
    completion: { completed_at: '2024-02-05T12:00:00', hours_played: 3, rating: 10, played_platforms: [{ name: 'Switch' }] },
  },
  {
    game: { slug: 'zelda-totk', name: 'Zelda: Tears of the Kingdom', genres: [{ name: 'Adventure' }] },
    completion: { completed_at: '2025-03-10T12:00:00', hours_played: 20, rating: 7.6, played_platforms: [{ name: 'Switch' }] },
  },
];

function mockFetch(payload, { ok = true, status = 200 } = {}) {
  const fetchMock = vi.fn().mockResolvedValue({ ok, status, json: async () => payload });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

async function setup({ payload = COMPLETIONS, fixture = statsFixture(), textColor } = {}) {
  setBody(fixture);
  if (textColor !== undefined) {
    document.documentElement.style.setProperty('--text-color', textColor);
  } else {
    document.documentElement.style.removeProperty('--text-color');
  }
  const fetchMock = mockFetch(payload);
  runScript('stats-dashboard.js');
  // wait until loadStats() has processed the payload: the month detail is
  // always written (also for empty payloads, which render no heatmap)
  await vi.waitFor(() => {
    expect(document.getElementById('month-detail').textContent).not.toBe('Select a month to view completions.');
  });
  const el = (id) => document.getElementById(id);
  return {
    fetchMock,
    total: el('hoursPlayedDisplay'),
    hoursCell: el('hoursCell'),
    gamesMonthsCell: el('gamesMonthsCell'),
    avgPerMonthCell: el('avgPerMonthCell'),
    rangeEl: el('hoursPlayedRange'),
    tabs: el('year-tabs'),
    heatmap: el('monthly-heatmap'),
    monthDetail: el('month-detail'),
    topList: el('topGamesByGenre'),
    recentList: el('recentCompletions'),
  };
}

const heatmapCells = (heatmap) => Array.from(heatmap.children);
const filledStripes = (cell) => cell.querySelectorAll('.stats-heatmap__stripe--filled').length;
const stripeSymbols = (cell) =>
  Array.from(cell.querySelectorAll('.stats-heatmap__stripe')).map((s) => s.textContent);

describe('stats-dashboard.js', () => {
  beforeEach(() => {
    installFakeChart();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete window.Chart;
    document.documentElement.style.removeProperty('--text-color');
  });

  it('fetches the completions URL from data-completions-url', async () => {
    const { fetchMock } = await setup();
    expect(fetchMock).toHaveBeenCalledWith('/completions.json', { cache: 'no-cache' });
  });

  it('aggregates totals, average per month and the period label into the range element', async () => {
    const { hoursCell, gamesMonthsCell, avgPerMonthCell, rangeEl } = await setup();
    // 10 + 5 + 3 + 20 = 38 h; 38 / 24 = 1.5833... -> "1.6" days
    expect(hoursCell.textContent).toBe('38 h hours (1.6 days)');
    expect(gamesMonthsCell.textContent).toBe('4');
    // Jan 2024 .. Mar 2025 -> 15 months covered; 4 / 15 = 0.2666 -> "0.27"
    expect(avgPerMonthCell.textContent).toBe('0.27');
    // period label "2024–2025" (en dash) -> "from START to END"
    expect(rangeEl.textContent).toBe('from 2024 to 2025');
  });

  it('renders "since YEAR" when all completions are in one year', async () => {
    const payload = [
      { game: { slug: 'a', name: 'A', genres: [{ name: 'RPG' }] }, completion: { completed_at: '2024-06-01T12:00:00', hours_played: 4, rating: 5, played_platforms: [{ name: 'PC' }] } },
      { game: { slug: 'b', name: 'B', genres: [{ name: 'RPG' }] }, completion: { completed_at: '2024-08-01T12:00:00', hours_played: 6, rating: null, played_platforms: [{ name: 'PC' }] } },
    ];
    const { rangeEl, avgPerMonthCell } = await setup({ payload });
    expect(rangeEl.textContent).toBe('since 2024');
    // Jun..Aug 2024 -> 3 months; 2 / 3 = 0.6666 -> "0.67"
    expect(avgPerMonthCell.textContent).toBe('0.67');
  });

  it('renders year tabs, selects the latest year and renders its 12 heatmap cells', async () => {
    const { tabs, heatmap } = await setup();
    const tabButtons = Array.from(tabs.children);
    expect(tabButtons.map((b) => b.textContent)).toEqual(['2024', '2025']);
    expect(tabButtons[1].getAttribute('aria-selected')).toBe('true');
    expect(tabButtons[0].getAttribute('aria-selected')).toBe('false');
    const cells = heatmapCells(heatmap);
    expect(cells.length).toBe(12);
    expect(cells.map((c) => c.dataset.count)).toEqual(['0', '0', '1', '0', '0', '0', '0', '0', '0', '0', '0', '0']);
    // the first month with completions becomes the active cell by default
    expect(cells[2].classList.contains('is-active')).toBe(true);
    expect(cells[0].classList.contains('is-active')).toBe(false);
  });

  it('switches the heatmap to another year when its tab is clicked', async () => {
    const { tabs, heatmap } = await setup();
    click(tabs.children[0]); // 2024
    expect(tabs.children[0].getAttribute('aria-selected')).toBe('true');
    expect(tabs.children[1].getAttribute('aria-selected')).toBe('false');
    const cells = heatmapCells(heatmap);
    expect(cells.map((c) => c.dataset.count)).toEqual(['2', '1', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0']);
  });

  it('normalizes heatmap stripes: count 0, mid counts and the max count', async () => {
    const { tabs, heatmap } = await setup();
    click(tabs.children[0]); // 2024: Jan has 2 (max), Feb has 1
    const cells = heatmapCells(heatmap);
    // count 0 -> no filled stripe, all empty symbols
    expect(filledStripes(cells[3])).toBe(0);
    expect(stripeSymbols(cells[3])).toEqual(['.', '.', '.', '.', '.']);
    // count == max -> all 5 stripes filled
    expect(filledStripes(cells[0])).toBe(5);
    expect(stripeSymbols(cells[0])).toEqual(['|', '|', '|', '|', '|']);
    // count 1 of max 2 -> ceil(0.5 * 5) = 3 filled stripes
    expect(filledStripes(cells[1])).toBe(3);
    expect(stripeSymbols(cells[1])).toEqual(['|', '|', '|', '.', '.']);
    // alpha: max -> 100%, 0 -> 8%, half -> 54%
    expect(cells[0].style.getPropertyValue('--stats-heat-alpha')).toBe('100%');
    expect(cells[3].style.getPropertyValue('--stats-heat-alpha')).toBe('8%');
    expect(cells[1].style.getPropertyValue('--stats-heat-alpha')).toBe('54%');
  });

  it('shows the month detail when a heatmap cell is clicked', async () => {
    const { tabs, heatmap, monthDetail } = await setup();
    click(tabs.children[0]); // 2024
    const cells = heatmapCells(heatmap);
    click(cells[0]); // Jan 2024
    expect(cells[0].classList.contains('is-active')).toBe(true);
    expect(monthDetail.innerHTML).toContain('<strong>Jan 2024</strong>');
    expect(monthDetail.innerHTML).toContain('<li>Celeste</li>');
    expect(monthDetail.innerHTML).toContain('<li>Hollow Knight</li>');
    // clicking an empty month
    click(cells[5]); // Jun 2024
    expect(monthDetail.innerHTML).toContain('<strong>Jun 2024</strong>');
    expect(monthDetail.innerHTML).toContain('no completions logged.');
  });

  it('mixes the month label color from the theme text color (6-digit hex fallback)', async () => {
    const { tabs, heatmap } = await setup({ textColor: undefined });
    click(tabs.children[0]); // 2024, max = 2
    const cells = heatmapCells(heatmap);
    // --text-color is unset in jsdom, so the script falls back to #ffffff
    // value == max -> ratio 1 -> pure text color rgb(255, 255, 255)
    expect(parseCssColor(cells[0].querySelector('.stats-heatmap__month').style.color)).toEqual([255, 255, 255]);
    // value == 0 -> dedicated zero color #9e9e9e
    expect(parseCssColor(cells[3].querySelector('.stats-heatmap__month').style.color)).toEqual([0x9e, 0x9e, 0x9e]);
    // value 1 of max 2 -> ratio = 0.5^0.65 ≈ 0.6373 -> 241*(1-t) + 255*t ≈ 250
    expect(parseCssColor(cells[1].querySelector('.stats-heatmap__month').style.color)).toEqual([250, 250, 250]);
  });

  it('parses 3-digit hex theme colors for the label mix', async () => {
    const { tabs, heatmap } = await setup({ textColor: '#abc' });
    click(tabs.children[0]);
    const cells = heatmapCells(heatmap);
    // #abc -> (170, 187, 204); full ratio -> rgb(170, 187, 204)
    expect(parseCssColor(cells[0].querySelector('.stats-heatmap__month').style.color)).toEqual([170, 187, 204]);
  });

  it('parses rgb() and rgba() theme colors for the label mix', async () => {
    const rgbSetup = await setup({ textColor: 'rgb(10, 20, 30)' });
    click(rgbSetup.tabs.children[0]);
    let cell = heatmapCells(rgbSetup.heatmap)[0];
    expect(parseCssColor(cell.querySelector('.stats-heatmap__month').style.color)).toEqual([10, 20, 30]);

    const rgbaSetup = await setup({ textColor: 'rgba(1, 2, 3, 0.5)' });
    click(rgbaSetup.tabs.children[0]);
    cell = heatmapCells(rgbaSetup.heatmap)[0];
    expect(parseCssColor(cell.querySelector('.stats-heatmap__month').style.color)).toEqual([1, 2, 3]);
  });

  it('renders recent completions newest-first with permalinks from data-games-base-url', async () => {
    const { recentList } = await setup();
    const rows = Array.from(recentList.children);
    expect(rows.length).toBe(4);
    const links = rows.map((r) => r.querySelector('a.stats-list__game-link'));
    expect(links[0].textContent).toBe('Zelda: Tears of the Kingdom');
    expect(links[0].getAttribute('href')).toBe('/games/zelda-totk/');
    expect(links.map((l) => l.getAttribute('href'))).toEqual([
      '/games/zelda-totk/',
      '/games/mario-odyssey/',
      '/games/hollow-knight/',
      '/games/celeste/',
    ]);
    // Hollow Knight has no cover -> placeholder with the first letter
    expect(rows[2].querySelector('.stats-list__cover--placeholder').textContent).toBe('H');
    // Celeste has a cover image
    expect(rows[3].querySelector('.stats-list__cover img').getAttribute('src')).toBe('https://img.test/celeste.jpg');
  });

  it('renders the top played game per genre, sorted by hours', async () => {
    const { topList } = await setup();
    const rows = Array.from(topList.children);
    expect(rows.length).toBe(3);
    expect(rows[0].querySelector('.stats-list__genre').textContent).toBe('Adventure');
    expect(rows[0].querySelector('.stats-list__game-link').textContent).toBe('Zelda: Tears of the Kingdom');
    expect(rows[0].querySelector('.stats-list__hours').textContent).toBe('20 h');
    // Platformer: Celeste (10 h) beats Mario Odyssey (3 h)
    expect(rows[1].querySelector('.stats-list__genre').textContent).toBe('Platformer');
    expect(rows[1].querySelector('.stats-list__game-link').textContent).toBe('Celeste');
  });

  it('creates the platform, rating and genre charts through the Chart stub', async () => {
    await setup();
    expect(window.Chart.instances.length).toBe(3);
    const platform = window.Chart.instances.find((c) => c.config.type === 'bar' && c.el.id === 'platformHistogram');
    // Switch 3, PC 2 -> sorted by count desc
    expect(platform.config.data.labels).toEqual(['Switch', 'PC']);
    expect(platform.config.data.datasets[0].data).toEqual([3, 2]);
    const rating = window.Chart.instances.find((c) => c.el.id === 'ratingHistogram');
    // labels 10..0 + Unrated; buckets: 10, 9, 8 (7.6 rounds to 8), Unrated
    expect(rating.config.data.datasets[0].data).toEqual([1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1]);
    const genre = window.Chart.instances.find((c) => c.config.type === 'bubble');
    expect(genre.config.data.datasets[0].data.length).toBe(3);
    // Chart defaults are configured by the script
    expect(window.Chart.defaults.plugins.tooltip.backgroundColor).toBe('rgba(0, 0, 0, 0.85)');
  });

  it('still renders the heatmap when Chart is undefined', async () => {
    delete window.Chart;
    const { heatmap, hoursCell } = await setup();
    expect(heatmap.children.length).toBe(12);
    expect(hoursCell.textContent).toBe('38 h hours (1.6 days)');
  });

  it('handles an empty completions payload', async () => {
    const { monthDetail, hoursCell, gamesMonthsCell, avgPerMonthCell, rangeEl } = await setup({ payload: [] });
    expect(monthDetail.textContent).toBe('No completion data available yet.');
    expect(hoursCell.textContent).toBe('0 h hours (0 days)');
    expect(gamesMonthsCell.textContent).toBe('0');
    expect(avgPerMonthCell.textContent).toBe('0');
    expect(rangeEl.textContent).toBe('');
  });

  it('shows an error state when fetch fails', async () => {
    setBody(statsFixture());
    const fetchMock = mockFetch(null, { ok: false, status: 500 });
    runScript('stats-dashboard.js');
    await vi.waitFor(() => {
      expect(document.getElementById('month-detail').textContent).toBe('Unable to load statistics right now.');
    });
    expect(document.getElementById('hoursPlayedRange').textContent).toContain('Failed to load stats (500)');
    expect(document.getElementById('hoursPlayedDisplay').textContent).toBe('');
    expect(fetchMock).toHaveBeenCalled();
  });

  it('does nothing when [data-stats-root] is missing', async () => {
    setBody('<main>No stats here</main>');
    const fetchMock = mockFetch(COMPLETIONS);
    runScript('stats-dashboard.js');
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('does nothing when data-completions-url is missing', async () => {
    setBody(statsFixture({ completionsUrl: null }));
    const fetchMock = mockFetch(COMPLETIONS);
    runScript('stats-dashboard.js');
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  describe('XSS-safe DOM building', () => {
    beforeEach(() => {
      delete window.__pwned;
    });

    // A game name / genre name that would execute if it were ever parsed as HTML.
    const XSS_NAME = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>';
    const XSS_GENRE = '<b onmouseover="window.__pwned=1">Evil Genre</b>';
    const XSS_COMPLETIONS = [
      {
        game: {
          slug: 'evil-game',
          name: XSS_NAME,
          cover: { url: 'https://img.test/evil.jpg' },
          genres: [{ name: XSS_GENRE }],
        },
        completion: { completed_at: '2024-05-10T12:00:00', hours_played: 2, rating: 8, played_platforms: [{ name: 'PC' }] },
      },
    ];

    it('assigns no innerHTML anywhere in static/js', () => {
      for (const file of listScripts()) {
        const src = readScript(file);
        expect(src, `${file} must not assign innerHTML`).not.toMatch(/\.innerHTML\s*=(?!=)/);
      }
    });

    it('renders game names in the month detail as text, never as markup', async () => {
      const { tabs, heatmap, monthDetail } = await setup({ payload: XSS_COMPLETIONS });
      click(tabs.children[0]); // 2024
      click(heatmapCells(heatmap)[4]); // May 2024
      expect(monthDetail.querySelector('strong').textContent).toBe('May 2024');
      const items = monthDetail.querySelectorAll('.stats-mini-list li');
      expect(items.length).toBe(1);
      expect(items[0].textContent).toBe(XSS_NAME);
      expect(items[0].childElementCount).toBe(0);
      // nothing from the payload was parsed as an element
      expect(monthDetail.querySelectorAll('img, script, iframe, svg, b').length).toBe(0);
      expect(window.__pwned).toBeUndefined();
    });

    it('renders genre and game names in the top-by-genre list as text', async () => {
      const { topList } = await setup({ payload: XSS_COMPLETIONS });
      const genreEl = topList.querySelector('.stats-list__genre');
      expect(genreEl.textContent).toBe(XSS_GENRE);
      expect(genreEl.childElementCount).toBe(0);
      const link = topList.querySelector('a.stats-list__game-link');
      expect(link.textContent).toBe(XSS_NAME);
      expect(link.childElementCount).toBe(0);
      expect(topList.querySelectorAll('img, script, b').length).toBe(0);
      expect(window.__pwned).toBeUndefined();
    });

    it('renders recent completion names as text and keeps the cover alt/src as properties', async () => {
      const { recentList } = await setup({ payload: XSS_COMPLETIONS });
      const link = recentList.querySelector('a.stats-list__game-link');
      expect(link.textContent).toBe(XSS_NAME);
      expect(link.childElementCount).toBe(0);
      expect(link.getAttribute('href')).toBe('/games/evil-game/');
      const img = recentList.querySelector('.stats-list__cover img');
      expect(img.getAttribute('src')).toBe('https://img.test/evil.jpg');
      expect(img.getAttribute('alt')).toBe(`Cover art for ${XSS_NAME}`);
      expect(recentList.querySelectorAll('img[onerror], script, b').length).toBe(0);
      expect(window.__pwned).toBeUndefined();
    });

    it('never turns a malicious slug into a javascript: href', async () => {
      const payload = [
        {
          game: { slug: 'javascript:alert(1)', name: 'Sneaky', genres: [{ name: 'RPG' }] },
          completion: { completed_at: '2024-05-10T12:00:00', hours_played: 1, rating: null, played_platforms: [{ name: 'PC' }] },
        },
      ];
      const { recentList, topList } = await setup({ payload });
      const links = [...recentList.querySelectorAll('a.stats-list__game-link'), ...topList.querySelectorAll('a.stats-list__game-link')];
      expect(links.length).toBe(2);
      for (const link of links) {
        // the permalink is always gamesBaseUrl + slug + '/', resolved against
        // the page URL, so the protocol can never be javascript:
        expect(link.getAttribute('href')).toBe('/games/javascript:alert(1)/');
        expect(link.protocol).not.toBe('javascript:');
      }
    });

    it('builds heatmap cells from DOM elements (month label, stripes, sr-only count)', async () => {
      const { tabs, heatmap } = await setup();
      const cell = heatmapCells(heatmap)[0];
      expect(cell.querySelector('.stats-heatmap__month').textContent).toBe('Jan');
      expect(cell.querySelectorAll('.stats-heatmap__stripes .stats-heatmap__stripe').length).toBe(5);
      expect(cell.querySelector('.stats-heatmap__value .sr-only').textContent).toBe('0 completions');
      // switching years re-renders the heatmap by replacing the cells
      click(tabs.children[0]); // 2024
      expect(heatmapCells(heatmap).length).toBe(12);
      expect(heatmapCells(heatmap)[0].querySelector('.sr-only').textContent).toBe('2 completions');
    });

    it('pluralizes the sr-only heatmap count ("1 completion", "N completions")', async () => {
      const { tabs, heatmap } = await setup();
      // the latest year (2025) is selected by default; Mar 2025 has exactly 1 completion
      let cells = heatmapCells(heatmap);
      expect(cells[2].querySelector('.sr-only').textContent).toBe('1 completion');
      expect(cells[0].querySelector('.sr-only').textContent).toBe('0 completions');
      // 2024: Jan has 2, Feb has 1
      click(tabs.children[0]);
      cells = heatmapCells(heatmap);
      expect(cells[0].querySelector('.sr-only').textContent).toBe('2 completions');
      expect(cells[1].querySelector('.sr-only').textContent).toBe('1 completion');
    });

    it('renders the empty states as paragraph elements with the same text', async () => {
      const { recentList, topList } = await setup({ payload: [] });
      expect(recentList.querySelector('p.stats-empty').textContent).toBe('No recent completions logged.');
      expect(topList.querySelector('p.stats-empty').textContent).toBe('No genre data yet.');
    });
  });
});
