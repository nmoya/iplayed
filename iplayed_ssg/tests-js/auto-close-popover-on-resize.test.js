/**
 * Tests for static/js/auto-close-popover-on-resize.js.
 *
 * The script grabs the first `[popover]` element (templates/partials/menu.html
 * renders the nav menu with `popover`) and listens for changes to
 * `matchMedia("(min-width: 684px)")`. jsdom implements neither `matchMedia`
 * nor the popover visibility methods, so both are stubbed on the fixtures.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { runScript, setBody, installMatchMedia } from './helpers.js';

function setup() {
  setBody(`
  <nav class="main-menu" aria-label="Main Menu">
    <button class="main-menu-dropdown-button" popovertarget="nav-menu">Menu</button>
    <ul id="nav-menu" class="main-menu-items" aria-label="Site Navigation" popover>
      <li><a href="/games/">Games</a></li>
    </ul>
  </nav>`);
  const queries = installMatchMedia({ wide: false });
  runScript('auto-close-popover-on-resize.js');
  const menu = document.querySelector('[popover]');
  const query = queries.find((q) => q.media === '(min-width: 684px)');
  return { menu, query };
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
});
