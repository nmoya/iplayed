/**
 * Tests for static/js/auto-close-popover-on-resize.js.
 *
 * The script grabs the first `[popover]` element (templates/partials/menu.html
 * renders the nav menu with `popover`) and the `[popovertarget]` button, keeps
 * the button's `aria-expanded` in sync with the popover's show/hide `toggle`
 * events, and listens for changes to `matchMedia("(min-width: 684px)")`.
 * jsdom implements neither `matchMedia` nor the popover visibility methods,
 * so both are stubbed on the fixtures. jsdom has no `ToggleEvent` either, so
 * toggle events are plain Events with a `newState` expando, which is exactly
 * what the script reads.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { runScript, setBody, installMatchMedia } from './helpers.js';

function setup() {
  setBody(`
  <nav class="main-menu" aria-label="Main Menu">
    <button class="main-menu-dropdown-button" popovertarget="nav-menu" aria-controls="nav-menu" aria-expanded="false">Menu</button>
    <ul id="nav-menu" class="main-menu-items" aria-label="Site Navigation" popover>
      <li><a href="/games/">Games</a></li>
    </ul>
  </nav>`);
  const queries = installMatchMedia({ wide: false });
  runScript('auto-close-popover-on-resize.js');
  const menu = document.querySelector('[popover]');
  const button = document.querySelector('[popovertarget]');
  const query = queries.find((q) => q.media === '(min-width: 684px)');
  return { menu, button, query };
}

/** Dispatch the popover `toggle` event the browser fires on show/hide. */
function fireToggle(el, newState) {
  const event = new window.Event('toggle');
  event.newState = newState;
  el.dispatchEvent(event);
}

describe('auto-close-popover-on-resize.js', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('hides the popover when the media query starts matching and the menu is visible', () => {
    const { menu, query } = setup();
    menu.checkVisibility = vi.fn(() => true);
    menu.hidePopover = vi.fn();
    query.dispatchChange(true);
    expect(menu.checkVisibility).toHaveBeenCalled();
    expect(menu.hidePopover).toHaveBeenCalledTimes(1);
  });

  it('leaves the popover alone when the query matches but the menu is not visible', () => {
    const { menu, query } = setup();
    menu.checkVisibility = vi.fn(() => false);
    menu.hidePopover = vi.fn();
    query.dispatchChange(true);
    expect(menu.checkVisibility).toHaveBeenCalled();
    expect(menu.hidePopover).not.toHaveBeenCalled();
  });

  it('leaves the popover alone when the query stops matching, even if visible', () => {
    const { menu, query } = setup();
    menu.checkVisibility = vi.fn(() => true);
    menu.hidePopover = vi.fn();
    query.dispatchChange(false);
    expect(menu.hidePopover).not.toHaveBeenCalled();
  });

  it('points aria-controls at the popover and starts collapsed', () => {
    const { button, menu } = setup();
    expect(button.getAttribute('aria-controls')).toBe('nav-menu');
    expect(menu.id).toBe('nav-menu');
    expect(button.getAttribute('aria-expanded')).toBe('false');
  });

  it('sets aria-expanded="true" when the popover opens', () => {
    const { menu, button } = setup();
    fireToggle(menu, 'open');
    expect(button.getAttribute('aria-expanded')).toBe('true');
  });

  it('sets aria-expanded back to "false" when the popover closes', () => {
    const { menu, button } = setup();
    fireToggle(menu, 'open');
    fireToggle(menu, 'closed');
    expect(button.getAttribute('aria-expanded')).toBe('false');
  });

  it('keeps aria-expanded in sync when the resize handler hides an open popover', () => {
    const { menu, button, query } = setup();
    fireToggle(menu, 'open');
    expect(button.getAttribute('aria-expanded')).toBe('true');
    menu.checkVisibility = vi.fn(() => true);
    // A real browser fires `toggle` (newState "closed") from hidePopover().
    menu.hidePopover = vi.fn(() => fireToggle(menu, 'closed'));
    query.dispatchChange(true);
    expect(menu.hidePopover).toHaveBeenCalledTimes(1);
    expect(button.getAttribute('aria-expanded')).toBe('false');
  });
});
