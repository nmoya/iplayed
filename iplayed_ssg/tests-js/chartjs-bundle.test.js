/**
 * Tests for the self-hosted Chart.js bundle: `static/js/chart.umd.min.js`.
 *
 * The home page dashboard (templates/index.html) loads Chart.js from the
 * site's own origin instead of cdn.jsdelivr.net, so the bundle is vendored and
 * pinned in the repo:
 *
 * - `static/js/chart.umd.min.js` is the committed Chart.js 4.x UMD build,
 * - `static/js/chart.umd.min.js.sha384` records its sha384 SRI hash (the same
 *   hash is repeated in the `integrity` attribute of the <script> tag in
 *   templates/index.html, pinned by tests/test_chartjs_selfhost.py),
 * - `static/js/chart.umd.min.js.LICENSE.md` keeps the MIT license.
 *
 * These tests load the real bundle in jsdom exactly as a browser would and
 * confirm the three dashboard charts are still constructed with it.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { SSG_ROOT, readScript, runScript, setBody } from './helpers.js';

const BUNDLE = 'chart.umd.min.js';
const BUNDLE_PATH = path.join(SSG_ROOT, 'static', 'js', BUNDLE);
const SIDECAR_PATH = path.join(SSG_ROOT, 'static', 'js', `${BUNDLE}.sha384`);
const LICENSE_PATH = path.join(SSG_ROOT, 'static', 'js', `${BUNDLE}.LICENSE.md`);

function loadRealChart() {
  window.eval(readScript(BUNDLE));
  return window.Chart;
}

/** Fixture mirroring the dashboard markup of templates/index.html. */
function statsFixture() {
  return `
  <section class="stats content" data-stats-root data-completions-url="/completions.json" data-games-base-url="/games/">
    <div class="stats-dashboard">
      <span id="hoursPlayedRange"></span>
      <div id="hoursPlayedDisplay">
        <span id="hoursCell">—</span><span id="gamesMonthsCell">—</span><span id="avgPerMonthCell">—</span>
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
    game: { slug: 'celeste', name: 'Celeste', genres: [{ name: 'Platformer' }] },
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
];

/**
 * jsdom has no ResizeObserver and no 2d rasterizer; Chart.js v4 needs both
 * (responsive charts observe the canvas, drawing calls hit getContext('2d')).
 * Stub the API surface so the real bundle can construct charts headlessly.
 */
function stubCanvasApis() {
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  const makeCtx = (canvas) =>
    new Proxy(
      {
        canvas,
        measureText: () => ({ width: 10 }),
        createLinearGradient: () => ({ addColorStop() {} }),
        getLineDash: () => [],
      },
      {
        get(target, prop) {
          if (prop in target) return target[prop];
          if (typeof prop === 'string') {
            target[prop] = () => {};
            return target[prop];
          }
          return undefined;
        },
        set(target, prop, value) {
          target[prop] = value;
          return true;
        },
      },
    );
  window.HTMLCanvasElement.prototype.getContext = function getContext() {
    return makeCtx(this);
  };
}

describe('self-hosted Chart.js bundle', () => {
  afterEach(() => {
    delete window.Chart;
    vi.unstubAllGlobals();
  });

  it('is committed and defines the global Chart constructor as a 4.x build', () => {
    const src = readScript(BUNDLE);
    expect(src.length).toBeGreaterThan(100_000);
    const Chart = loadRealChart();
    expect(typeof Chart).toBe('function');
    expect(Chart.version).toMatch(/^4\./);
    // the banner pins the exact version that is vendored
    expect(src.slice(0, 200)).toContain(`Chart.js v${Chart.version}`);
  });

  it('records its sha384 SRI hash in the committed sidecar', () => {
    const recorded = fs.readFileSync(SIDECAR_PATH, 'utf8').trim();
    const computed = `sha384-${crypto.createHash('sha384').update(fs.readFileSync(BUNDLE_PATH)).digest('base64')}`;
    expect(recorded).toMatch(/^sha384-[A-Za-z0-9+/=]+$/);
    expect(recorded).toBe(computed);
  });

  it('keeps the MIT license next to the bundle', () => {
    const license = fs.readFileSync(LICENSE_PATH, 'utf8');
    expect(license).toContain('MIT License');
    expect(license).toContain('Chart.js Contributors');
  });

  it('still renders the three home-page charts through the real bundle', async () => {
    stubCanvasApis();
    const Chart = loadRealChart();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => COMPLETIONS }));
    setBody(statsFixture());
    runScript('stats-dashboard.js');

    await vi.waitFor(() => {
      expect(document.getElementById('month-detail').textContent).not.toBe('Select a month to view completions.');
    });

    const expected = {
      platformHistogram: 'bar',
      ratingHistogram: 'bar',
      genreComparison: 'bubble',
    };
    for (const [id, type] of Object.entries(expected)) {
      const chart = Chart.getChart(document.getElementById(id));
      expect(chart, `expected a Chart instance on #${id}`).toBeDefined();
      expect(chart.config.type).toBe(type);
    }
  });
});
