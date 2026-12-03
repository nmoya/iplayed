/**
 * Locks the removal of the runtime theme switcher: no script shipped in
 * static/js/ may switch themes at runtime (no data-theme attribute, no
 * prefers-color-scheme handling, no localStorage persistence, no theme-color
 * meta updates). The site is dark-only — see the hardcoded
 * <meta name="color-scheme" content="dark"> in templates/base.html.
 */
import { describe, it, expect } from 'vitest';
import { listScripts, readScript } from './helpers.js';

const RUNTIME_THEMING_RE = /data-theme|prefers-color-scheme|localStorage|theme-color/;

describe('static/js scripts', () => {
  it('ship no runtime theme-switching code', () => {
    const files = listScripts();
    expect(files.length).toBeGreaterThan(0);
    for (const file of files) {
      expect(readScript(file), `${file} must not switch themes at runtime`).not.toMatch(RUNTIME_THEMING_RE);
    }
  });
});
