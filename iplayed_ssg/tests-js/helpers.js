/**
 * Shared helpers for the static/js tests.
 *
 * Every test loads the real script source from `static/js/` with
 * `fs.readFileSync` and evaluates it in the jsdom window with
 * `window.eval(src)`, exactly as a browser would execute the file when the
 * page loads it. DOM fixtures mirror the data attributes used by the Zola
 * templates under `templates/`.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
export const SSG_ROOT = path.resolve(here, '..');

/** Read a script from iplayed_ssg/static/js/ as-is. */
export function readScript(filename) {
  return fs.readFileSync(path.join(SSG_ROOT, 'static', 'js', filename), 'utf8');
}

/** List every script shipped in iplayed_ssg/static/js/, sorted by name. */
export function listScripts() {
  return fs
    .readdirSync(path.join(SSG_ROOT, 'static', 'js'))
    .filter((name) => name.endsWith('.js'))
    .sort();
}

/**
 * Evaluate a static/js script inside the jsdom window.
 * `window.eval` runs the code with the jsdom window as its global object, so
 * bare references (`document`, `matchMedia`, `fetch`, ...) resolve against
 * the jsdom window just like in a browser.
 */
export function runScript(filename) {
  window.eval(readScript(filename));
  // In the test environment the document is already loaded, but dispatch
  // DOMContentLoaded anyway in case readyState is still "loading".
  if (window.document.readyState === 'loading') {
    window.document.dispatchEvent(new window.Event('DOMContentLoaded'));
  }
}

/** Replace the body with a fixture. */
export function setBody(html) {
  window.document.body.innerHTML = html;
}

/**
 * jsdom does not implement `HTMLElement.innerText`. Approximate it with
 * `textContent` so scripts that read `innerText` (copy-code-to-clipboard.js)
 * can be exercised. Scripts that *write* innerText keep working either way.
 */
export function polyfillInnerText() {
  if (Object.getOwnPropertyDescriptor(window.HTMLElement.prototype, 'innerText')) {
    return;
  }
  Object.defineProperty(window.HTMLElement.prototype, 'innerText', {
    configurable: true,
    get() {
      return this.textContent;
    },
    set(value) {
      this.textContent = String(value);
    },
  });
}

/**
 * Stub `window.matchMedia` (not implemented by jsdom). Returns the list of
 * created MediaQueryList objects so tests can fire "change" listeners.
 */
export function installMatchMedia({ light = false, dark = false, wide = false } = {}) {
  const created = [];
  window.matchMedia = (query) => {
    let matches = false;
    if (query.includes('prefers-color-scheme: light')) matches = light;
    else if (query.includes('prefers-color-scheme: dark')) matches = dark;
    else if (query.includes('min-width')) matches = wide;
    const mql = {
      media: query,
      matches,
      onchange: null,
      listeners: {},
      addEventListener(type, cb) {
        this.listeners[type] = cb;
      },
      removeEventListener() {},
      addListener(cb) {
        this.listeners.change = cb;
      },
      removeListener() {},
      dispatchChange(matches) {
        this.matches = matches;
        if (this.listeners.change) this.listeners.change({ matches, media: query });
      },
    };
    created.push(mql);
    return mql;
  };
  return created;
}

/** Set an input's value and fire an "input" event, like typing would. */
export function typeInInput(input, value) {
  input.value = value;
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
}

/** Fire a bubbling, cancelable click on an element. */
export function click(el) {
  el.dispatchEvent(new window.MouseEvent('click', { bubbles: true, cancelable: true }));
}

/** Fire a non-bubbling mouseenter on an element. */
export function mouseEnter(el) {
  el.dispatchEvent(new window.MouseEvent('mouseenter', { bubbles: false }));
}

/** Parse a CSS color string ("#rgb", "#rrggbb", "rgb(...)"/"rgba(...)") to [r, g, b]. */
export function parseCssColor(color) {
  const s = String(color).trim();
  if (s.startsWith('#')) {
    let hex = s.slice(1);
    if (hex.length === 3) hex = hex.split('').map((c) => c + c).join('');
    const n = parseInt(hex, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  const m = s.match(/rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/i);
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3])];
  throw new Error(`Cannot parse color: ${s}`);
}
