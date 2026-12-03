/**
 * Tests for static/js/frame-bust.js.
 *
 * The script compares `window.top` with `window.self` and, when they differ
 * (the page is framed by another origin), replaces the top-level window's
 * location with the framed page's own URL. jsdom always reports
 * `window.top === window.self`, so the framed case is simulated by
 * redefining `window.top` on the jsdom window.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { runScript } from './helpers.js';

const originalTop = Object.getOwnPropertyDescriptor(window, 'top');
const originalSelf = Object.getOwnPropertyDescriptor(window, 'self');

/** Redefine `window.top` (restorable) so the script sees a framing window. */
function setTop(value) {
  Object.defineProperty(window, 'top', {
    configurable: true,
    get: () => value,
  });
}

/** Redefine `window.self` (restorable). */
function setSelf(value) {
  Object.defineProperty(window, 'self', {
    configurable: true,
    get: () => value,
  });
}

describe('frame-bust.js', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    for (const [name, descriptor] of [['top', originalTop], ['self', originalSelf]]) {
      if (descriptor) {
        Object.defineProperty(window, name, descriptor);
      } else {
        delete window[name];
      }
    }
  });

  it('replaces the top-level location with the page URL when framed', () => {
    const replace = vi.fn();
    setTop({ location: { replace } });
    runScript('frame-bust.js');
    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenCalledWith(window.self.location.href);
  });

  it('uses the framed page\'s own URL, not the attacker\'s URL', () => {
    const replace = vi.fn();
    setTop({ location: { href: 'https://evil.example/attack.html', replace } });
    runScript('frame-bust.js');
    expect(replace).toHaveBeenCalledWith(window.self.location.href);
    expect(replace).not.toHaveBeenCalledWith('https://evil.example/attack.html');
  });

  it('does nothing when the page is the top-level window', () => {
    // Simulate "not framed" by making window.top === window.self (the same
    // object), so any breakout attempt would hit this fake location.
    const fakeSelf = { location: { href: 'https://nikolasmoya.com/iplayed/games/', replace: vi.fn() } };
    setTop(fakeSelf);
    setSelf(fakeSelf);
    runScript('frame-bust.js');
    expect(fakeSelf.location.replace).not.toHaveBeenCalled();
  });
});
