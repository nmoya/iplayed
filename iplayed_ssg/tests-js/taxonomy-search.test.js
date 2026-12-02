/**
 * Tests for static/js/taxonomy-search.js.
 *
 * The fixture mirrors templates/taxonomy_list.html: `[data-taxonomy-card]`
 * cards with `data-search-text`, plus the `[data-taxonomy-search]` input and
 * `[data-taxonomy-search-status]` element the script queries (the status may
 * carry `data-taxonomy-label`, falling back to "items").
 */
import { describe, it, expect } from 'vitest';
import { runScript, setBody, typeInInput } from './helpers.js';

function fixture({ label } = {}) {
  return `
  <section class="taxonomy content">
    <input type="search" data-taxonomy-search>
    <p data-taxonomy-search-status${label ? ` data-taxonomy-label="${label}"` : ''}>Showing 3 items</p>
    <div class="taxonomy-grid" data-taxonomy-list>
      <article class="taxonomy-card" data-taxonomy-card data-search-text="action rpg">
        <a class="taxonomy-card__link" href="/genres/action/"><span class="taxonomy-card__name">Action RPG</span></a>
      </article>
      <article class="taxonomy-card" data-taxonomy-card data-search-text="platformer">
        <a class="taxonomy-card__link" href="/genres/platformer/"><span class="taxonomy-card__name">Platformer</span></a>
      </article>
      <article class="taxonomy-card" data-taxonomy-card>
        <a class="taxonomy-card__link" href="/genres/strategy/"><span class="taxonomy-card__name">Strategy</span></a>
      </article>
    </div>
  </section>`;
}

function setup(options) {
  setBody(fixture(options));
  runScript('taxonomy-search.js');
  const input = document.querySelector('[data-taxonomy-search]');
  const status = document.querySelector('[data-taxonomy-search-status]');
  const cards = Array.from(document.querySelectorAll('[data-taxonomy-card]'));
  return { input, status, cards };
}

describe('taxonomy-search.js', () => {
  it('does not touch the status before the first input event', () => {
    const { status } = setup();
    expect(status.textContent).toBe('Showing 3 items');
  });

  it('filters cards case-insensitively and updates the status with the default "items" label', () => {
    const { input, status, cards } = setup();
    typeInInput(input, '  PLATFORMER');
    const visible = cards.filter((c) => !c.hidden);
    expect(visible.length).toBe(1);
    expect(visible[0].dataset.searchText).toBe('platformer');
    expect(status.textContent).toBe('Showing 1 of 3 items for "platformer"');
  });

  it('falls back to the card textContent when data-search-text is missing', () => {
    const { input, status, cards } = setup();
    typeInInput(input, 'strategy');
    const visible = cards.filter((c) => !c.hidden);
    expect(visible.length).toBe(1);
    expect(visible[0].textContent).toContain('Strategy');
    expect(status.textContent).toBe('Showing 1 of 3 items for "strategy"');
  });

  it('uses data-taxonomy-label instead of "items" when present', () => {
    const { input, status } = setup({ label: 'genres' });
    typeInInput(input, 'rpg');
    expect(status.textContent).toBe('Showing 1 of 3 genres for "rpg"');
  });

  it('shows everything again for an empty query, without a suffix', () => {
    const { input, status, cards } = setup({ label: 'platforms' });
    typeInInput(input, 'action');
    expect(cards.filter((c) => !c.hidden).length).toBe(1);
    typeInInput(input, '   ');
    expect(cards.every((c) => !c.hidden)).toBe(true);
    expect(status.textContent).toBe('Showing 3 of 3 platforms');
  });

  it('does nothing when the input is missing', () => {
    setBody(`
      <p data-taxonomy-search-status>Showing 1 items</p>
      <article data-taxonomy-card data-search-text="action">Action</article>`);
    runScript('taxonomy-search.js');
    expect(document.querySelector('[data-taxonomy-search-status]').textContent).toBe('Showing 1 items');
    expect(document.querySelector('[data-taxonomy-card]').hidden).toBe(false);
  });

  it('does nothing when the status element is missing', () => {
    setBody(`
      <input data-taxonomy-search>
      <article data-taxonomy-card data-search-text="action">Action</article>`);
    runScript('taxonomy-search.js');
    typeInInput(document.querySelector('[data-taxonomy-search]'), 'action');
    expect(document.querySelector('[data-taxonomy-card]').hidden).toBe(false);
  });

  it('does nothing when there are no cards', () => {
    setBody(`
      <input data-taxonomy-search>
      <p data-taxonomy-search-status>Showing 0 items</p>`);
    runScript('taxonomy-search.js');
    typeInInput(document.querySelector('[data-taxonomy-search]'), 'action');
    expect(document.querySelector('[data-taxonomy-search-status]').textContent).toBe('Showing 0 items');
  });
});
