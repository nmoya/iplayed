/**
 * WCAG AA contrast tests for the Completions-per-Month heatmap cells
 * (static/js/stats-dashboard.js + sass/css/_stats.scss).
 *
 * Every cell paints `var(--accent-color)` at a per-cell alpha
 * (`--stats-heat-alpha`) over the `.stats-card` backdrop
 * (`color-mix(in srgb, var(--background-color) 75%, #050505)`).
 * The script picks a foreground per cell (`data-heat-fg`: "text", "bg",
 * "white" or "black", mapped to colors by the `.stats-heatmap__cell`
 * rules in sass) so the text always reaches >= 4.5:1 in every selectable
 * theme (the eight palettes of sass/colors/_palettes.scss, mirrored below).
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { runScript, setBody, click, parseCssColor } from './helpers.js';

// Mirrors sass/colors/_palettes.scss (the themes selectable via the theme
// switcher). `current` uses `whitesmoke` there, i.e. #f5f5f5.
const PALETTES = {
  current: { background: '#211f1a', text: '#f5f5f5', accent: 'rgb(255, 168, 106)' },
  'tokyo-night': { background: '#1a1b26', text: '#c0caf5', accent: '#7aa2f7' },
  'solarized-dark': { background: '#002b36', text: '#839496', accent: '#268bd2' },
  nord: { background: '#2e3440', text: '#d8dee9', accent: '#5e81ac' },
  'one-dark': { background: '#282c34', text: '#abb2bf', accent: '#61afef' },
  'gruvbox-dark': { background: '#282828', text: '#ebdbb2', accent: '#fe8019' },
  'oled-abyss': { background: '#000000', text: '#ffffff', accent: '#00d4ff' },
  'solar-flare': { background: '#ffffff', text: '#1a1a1a', accent: '#ff4500' },
};

const WCAG_AA = 4.5;
const ALLOWED_FG = ['text', 'bg', 'white', 'black'];
// .stats-card backdrop: color-mix(in srgb, var(--background-color) 75%, #050505)
const CARD_DARKEN = [5, 5, 5];
const CARD_MIX = 0.75;

function fixture() {
  return `
  <section class="stats content" data-stats-root data-completions-url="/completions.json" data-games-base-url="/games/">
    <div class="stats-dashboard">
      <div id="hoursPlayedDisplay">
        <span id="hoursCell">—</span>
        <span id="gamesMonthsCell">—</span>
        <span id="avgPerMonthCell">—</span>
      </div>
      <span id="hoursPlayedRange"></span>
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

function entry(year, month, name) {
  return {
    game: { slug: name, name, genres: [{ name: 'RPG' }] },
    completion: {
      completed_at: `${year}-${String(month + 1).padStart(2, '0')}-10T12:00:00`,
      hours_played: 1,
      rating: 8,
      played_platforms: [{ name: 'PC' }],
    },
  };
}

// 2025 (rendered by default) has a spread of month counts, including zero
// and max, so the cells cover the 8%..100% alpha range.
const COUNTS_2025 = [3, 0, 1, 0, 2, 0, 0, 1, 0, 0, 2, 0];
const COMPLETIONS = [
  ...COUNTS_2025.flatMap((n, month) => Array.from({ length: n }, (_, i) => entry(2025, month, `g-2025-${month}-${i}`))),
  entry(2024, 0, 'g-2024-0'),
];

function applyPalette(palette) {
  document.documentElement.style.setProperty('--background-color', palette.background);
  document.documentElement.style.setProperty('--text-color', palette.text);
  document.documentElement.style.setProperty('--accent-color', palette.accent);
}

// WCAG 2.x helpers (same math the script uses).
function channel(v) {
  const s = v / 255;
  return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}
function luminance(rgb) {
  return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2]);
}
function contrast(l1, l2) {
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}
function over(top, bottom, alpha) {
  return top.map((c, i) => Math.round(c * alpha + bottom[i] * (1 - alpha)));
}

function fgColorFor(cell, palette) {
  switch (cell.dataset.heatFg) {
    case 'bg':
      return parseCssColor(palette.background);
    case 'white':
      return [255, 255, 255];
    case 'black':
      return [0, 0, 0];
    default:
      return parseCssColor(palette.text);
  }
}

function cellContrast(cell, palette) {
  const alpha = parseFloat(cell.style.getPropertyValue('--stats-heat-alpha')) / 100;
  const cardBg = over(parseCssColor(palette.background), CARD_DARKEN, CARD_MIX);
  const effectiveBg = over(parseCssColor(palette.accent), cardBg, alpha);
  return contrast(luminance(effectiveBg), luminance(fgColorFor(cell, palette)));
}

async function setup(palette) {
  applyPalette(palette);
  setBody(fixture());
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => COMPLETIONS });
  vi.stubGlobal('fetch', fetchMock);
  runScript('stats-dashboard.js');
  await vi.waitFor(() => {
    expect(document.getElementById('month-detail').textContent).not.toBe('Select a month to view completions.');
  });
  return {
    heatmap: document.getElementById('monthly-heatmap'),
    tabs: document.getElementById('year-tabs'),
  };
}

function expectAaCells(heatmap, palette) {
  const cells = Array.from(heatmap.children);
  expect(cells.length).toBe(12);
  for (const cell of cells) {
    expect(ALLOWED_FG).toContain(cell.dataset.heatFg);
    const ratio = cellContrast(cell, palette);
    expect(ratio, `cell ${cell.querySelector('.stats-heatmap__month').textContent} fg=${cell.dataset.heatFg} ratio=${ratio.toFixed(3)}`).toBeGreaterThanOrEqual(WCAG_AA);
  }
  return cells;
}

describe('heatmap cell contrast (WCAG AA >= 4.5:1) per theme', () => {
  beforeEach(() => {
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
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete window.Chart;
    document.documentElement.removeAttribute('data-theme');
    for (const key of ['--background-color', '--text-color', '--accent-color']) {
      document.documentElement.style.removeProperty(key);
    }
  });

  for (const [name, palette] of Object.entries(PALETTES)) {
    it(`picks a >= 4.5:1 foreground for all 12 cells in theme "${name}"`, async () => {
      const { heatmap, tabs } = await setup(palette);
      // default view: latest year (2025, rich month counts)
      const cells = expectAaCells(heatmap, palette);
      // the alpha range must actually be exercised: a 0-completion month
      // (8%) and the max month (100%)
      const alphas = cells.map((c) => c.style.getPropertyValue('--stats-heat-alpha'));
      expect(alphas).toContain('8%');
      expect(alphas).toContain('100%');
      // switching to the other year re-renders the cells; still AA
      click(tabs.children[0]);
      expectAaCells(heatmap, palette);
    });
  }

  it('re-picks the cell foregrounds when the theme changes at runtime', async () => {
    const { heatmap } = await setup(PALETTES.current);
    expectAaCells(heatmap, PALETTES.current);

    // simulate the theme switcher flipping [data-theme] to solar-flare
    applyPalette(PALETTES['solar-flare']);
    document.documentElement.setAttribute('data-theme', 'solar-flare');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expectAaCells(heatmap, PALETTES['solar-flare']);

    // and back to a dark theme
    applyPalette(PALETTES.nord);
    document.documentElement.setAttribute('data-theme', 'nord');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expectAaCells(heatmap, PALETTES.nord);
  });

  it('covers every alpha level 8%..100% with a >= 4.5:1 candidate in every theme', () => {
    // The script's picker prefers a theme color and otherwise falls back to
    // pure white/black, so verify the guarantee holds for the whole alpha
    // range the heatmap can produce, not just the rendered cells.
    for (const [name, palette] of Object.entries(PALETTES)) {
      const cardBg = over(parseCssColor(palette.background), CARD_DARKEN, CARD_MIX);
      const accent = parseCssColor(palette.accent);
      const candidates = [parseCssColor(palette.text), parseCssColor(palette.background), [255, 255, 255], [0, 0, 0]];
      for (let pct = 8; pct <= 100; pct += 1) {
        const eff = over(accent, cardBg, pct / 100);
        const best = Math.max(...candidates.map((c) => contrast(luminance(eff), luminance(c))));
        expect(best, `${name} @ ${pct}%`).toBeGreaterThanOrEqual(WCAG_AA);
      }
    }
  });
});
