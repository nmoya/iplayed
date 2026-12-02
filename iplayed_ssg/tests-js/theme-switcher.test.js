/**
 * Tests for static/js/theme-switcher.js.
 *
 * The fixture mirrors templates/partials/menu.html (`.main-menu-items`) and
 * templates/base.html (`meta[name="theme-color"]`). `window.matchMedia` is
 * stubbed because jsdom does not implement it.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { runScript, setBody, installMatchMedia, click, mouseEnter } from './helpers.js';

const THEMES = ['current', 'tokyo-night', 'solarized-dark', 'nord', 'one-dark', 'gruvbox-dark', 'oled-abyss', 'solar-flare'];

function fixture() {
  document.head.innerHTML = '<meta name="theme-color" content="#211f1a">';
  setBody(`
  <nav class="main-menu" aria-label="Main Menu">
    <a class="skip-to-content" href="#main">Skip to main content</a>
    <button class="main-menu-dropdown-button" popovertarget="nav-menu">Menu</button>
    <ul id="nav-menu" class="main-menu-items" aria-label="Site Navigation" popover>
      <li><a href="/games/">Games</a></li>
      <li><a href="/platforms/">Platforms</a></li>
    </ul>
  </nav>`);
}

function setup({ stored = null, light = false, dark = false } = {}) {
  fixture();
  document.documentElement.removeAttribute('data-theme');
  window.localStorage.clear();
  if (stored !== null) {
    window.localStorage.setItem('theme', stored);
  }
  installMatchMedia({ light, dark });
  runScript('theme-switcher.js');
  const menuItems = document.querySelector('.main-menu-items');
  return {
    menuItems,
    trigger: menuItems.querySelector('.theme-trigger'),
    dropdown: menuItems.querySelector('.theme-dropdown'),
    options: Array.from(menuItems.querySelectorAll('.theme-option')),
    meta: () => document.querySelector('meta[name="theme-color"]'),
    dataTheme: () => document.documentElement.getAttribute('data-theme'),
  };
}

describe('theme-switcher.js', () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
  });

  it('prefers a valid stored theme from localStorage over the system preference', () => {
    const { dataTheme, meta } = setup({ stored: 'nord', light: true });
    expect(dataTheme()).toBe('nord');
    expect(window.localStorage.getItem('theme')).toBe('nord');
    expect(meta().getAttribute('content')).toBe('#2e3440');
  });

  it('ignores an unknown stored theme and falls back to the system preference', () => {
    const { dataTheme } = setup({ stored: 'not-a-theme', light: true });
    expect(dataTheme()).toBe('gruvbox-dark');
  });

  it('uses gruvbox-dark for a light prefers-color-scheme and persists it', () => {
    const { dataTheme, meta } = setup({ light: true, dark: false });
    expect(dataTheme()).toBe('gruvbox-dark');
    expect(window.localStorage.getItem('theme')).toBe('gruvbox-dark');
    expect(meta().getAttribute('content')).toBe('#282828');
  });

  it('resolves "terminus" for a dark prefers-color-scheme, which applyTheme ignores because it is not a known theme', () => {
    // getStoredTheme() returns "terminus" for dark mode, but "terminus" is not
    // a key of the themes map, so applyTheme() returns early: nothing is set
    // or persisted. This documents the script's behavior as-is.
    const { dataTheme } = setup({ light: false, dark: true });
    expect(dataTheme()).toBe(null);
    expect(window.localStorage.getItem('theme')).toBe(null);
  });

  it('builds the dropdown into .main-menu-items with one option per theme', () => {
    const { menuItems, trigger, dropdown, options } = setup({ stored: 'nord', dark: true });
    expect(menuItems.querySelector('.theme-selector')).not.toBe(null);
    expect(trigger).not.toBe(null);
    expect(dropdown).not.toBe(null);
    expect(options.map((o) => o.dataset.theme)).toEqual(THEMES);
    // the option matching the current theme is marked current
    const current = options.filter((o) => o.classList.contains('current'));
    expect(current.map((o) => o.dataset.theme)).toEqual(['nord']);
  });

  it('toggles the dropdown open and closed on trigger click', () => {
    const { trigger, dropdown } = setup({ stored: 'nord', dark: true });
    expect(dropdown.classList.contains('show')).toBe(false);
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
    click(trigger);
    expect(dropdown.classList.contains('show')).toBe(true);
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    click(trigger);
    expect(dropdown.classList.contains('show')).toBe(false);
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
  });

  it('applies the theme and marks current when an option is clicked', () => {
    const { dataTheme, options, dropdown, meta } = setup({ stored: 'nord', dark: true });
    const oneDark = options.find((o) => o.dataset.theme === 'one-dark');
    click(oneDark);
    expect(dataTheme()).toBe('one-dark');
    expect(window.localStorage.getItem('theme')).toBe('one-dark');
    expect(meta().getAttribute('content')).toBe('#282c34');
    expect(oneDark.classList.contains('current')).toBe(true);
    expect(options.filter((o) => o.classList.contains('current')).map((o) => o.dataset.theme)).toEqual(['one-dark']);
    expect(dropdown.classList.contains('show')).toBe(false);
  });

  it('updates a .theme-selector select value when applyTheme runs', () => {
    const { options } = setup({ stored: 'nord', dark: true });
    const selectorLi = document.querySelector('.theme-selector');
    const select = document.createElement('select');
    THEMES.forEach((t) => {
      const opt = document.createElement('option');
      opt.value = t;
      opt.textContent = t;
      select.appendChild(opt);
    });
    selectorLi.appendChild(select);
    click(options.find((o) => o.dataset.theme === 'tokyo-night'));
    expect(select.value).toBe('tokyo-night');
  });

  it('previews a theme on hover without persisting it and restores on outside click', () => {
    const { dataTheme, options } = setup({ stored: 'nord', dark: true });
    expect(dataTheme()).toBe('nord');
    const solarFlare = options.find((o) => o.dataset.theme === 'solar-flare');
    mouseEnter(solarFlare);
    // preview applies the data-theme attribute but not localStorage
    expect(dataTheme()).toBe('solar-flare');
    expect(window.localStorage.getItem('theme')).toBe('nord');
    // clicking outside the selector restores the original theme
    click(document.body);
    expect(dataTheme()).toBe('nord');
    expect(window.localStorage.getItem('theme')).toBe('nord');
  });

  it('ignores unknown theme names (applyTheme/previewTheme no-op)', () => {
    const { dataTheme } = setup({ stored: 'nord', dark: true });
    expect(dataTheme()).toBe('nord');
    // "terminus" (the dark-mode default) is not in the themes map: the
    // initial applyTheme call for a dark system preference is a no-op.
    const darkSetup = setup({ light: false, dark: true });
    expect(darkSetup.dataTheme()).toBe(null);
    expect(window.localStorage.getItem('theme')).toBe(null);
  });

  it('warns and skips the selector when .main-menu-items is missing', () => {
    document.head.innerHTML = '<meta name="theme-color" content="#211f1a">';
    setBody('<main>No menu</main>');
    window.localStorage.clear();
    installMatchMedia({ light: true });
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    runScript('theme-switcher.js');
    expect(warn).toHaveBeenCalledWith('Could not find menu to add theme selector');
    // theme is still applied to the document element
    expect(document.documentElement.getAttribute('data-theme')).toBe('gruvbox-dark');
    warn.mockRestore();
  });
});
