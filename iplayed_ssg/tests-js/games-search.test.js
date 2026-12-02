/**
 * Tests for static/js/games-search.js.
 *
 * The fixture mirrors templates/partials/games_list.html: a
 * `[data-games-search-input]`, `[data-games-search-status]`, the
 * `[data-rating-chip]` buttons (values "", "unrated", "1".."10") and the
 * `[data-game-card]` cards with `data-search-text` / `data-rating`.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { runScript, setBody, typeInInput, click } from './helpers.js';

const CHIPS = ['""', '"unrated"', ...Array.from({ length: 10 }, (_, i) => `"${10 - i}"`)]
  .map((v) => {
    const label = v === '""' ? 'All' : v === '"unrated"' ? 'Unrated' : `${JSON.parse(v)}/10`;
    // the "All" chip starts out active, like in templates/partials/games_list.html
    const cls = v === '""' ? 'games-search__chip is-active' : 'games-search__chip';
    return `<button type="button" class="${cls}" data-rating-chip value=${v}>${label}</button>`;
  })
  .join('\n');

function fixture() {
  return `
  <section class="games-search" aria-label="Filter games">
    <input id="games-search-input" class="games-search__input" type="search" data-games-search-input>
    <div id="games-rating-filter" class="games-search__chips" data-games-rating-chips>
      ${CHIPS}
    </div>
    <p class="games-search__status" data-games-search-status aria-live="polite">Showing 4 games</p>
  </section>
  <div class="games-listing" data-games-list>
    <div class="game-card" data-game-card data-search-text="celeste pc platformer" data-rating="9">
      <h2><a href="/games/celeste/">Celeste</a></h2>
    </div>
    <div class="game-card" data-game-card data-search-text="hollow knight metroidvania" data-rating="10">
      <h2><a href="/games/hollow-knight/">Hollow Knight</a></h2>
    </div>
    <div class="game-card" data-game-card data-rating="">
      <h2><a href="/games/zelda/">The Legend of Zelda: Tears of the Kingdom</a></h2>
    </div>
    <div class="game-card" data-game-card data-search-text="super mario odyssey platformer" data-rating="7">
      <h2><a href="/games/mario-odyssey/">Super Mario Odyssey</a></h2>
    </div>
  </div>`;
}

function setup() {
  setBody(fixture());
  runScript('games-search.js');
  const input = document.querySelector('[data-games-search-input]');
  const status = document.querySelector('[data-games-search-status]');
  const chips = Array.from(document.querySelectorAll('[data-rating-chip]'));
  const cards = Array.from(document.querySelectorAll('[data-game-card]'));
  return { input, status, chips, cards };
}

const chipByValue = (chips, value) => chips.find((c) => c.value === value);

describe('games-search.js', () => {
  beforeEach(() => {
    document.documentElement.removeAttribute('data-theme');
  });

  it('runs an initial update showing every card', () => {
    const { status, cards } = setup();
    expect(status.textContent).toBe('Showing 4 of 4 games');
    expect(cards.every((c) => c.hidden === false)).toBe(true);
  });

  it('filters by text case-insensitively and trims the query', () => {
    const { input, status, cards } = setup();
    typeInInput(input, '  CELESTE ');
    const visible = cards.filter((c) => !c.hidden);
    expect(visible.length).toBe(1);
    expect(visible[0].dataset.searchText).toBe('celeste pc platformer');
    expect(status.textContent).toBe('Showing 1 of 4 games for "celeste"');
  });

  it('falls back to the card textContent when data-search-text is missing', () => {
    const { input, status, cards } = setup();
    typeInInput(input, 'zelda');
    const visible = cards.filter((c) => !c.hidden);
    expect(visible.length).toBe(1);
    expect(visible[0].textContent).toContain('Zelda');
    expect(status.textContent).toBe('Showing 1 of 4 games for "zelda"');
  });

  it('hides every card when nothing matches', () => {
    const { input, status, cards } = setup();
    typeInInput(input, 'no-such-game');
    expect(cards.every((c) => c.hidden)).toBe(true);
    expect(status.textContent).toBe('Showing 0 of 4 games for "no-such-game"');
  });

  it('treats a whitespace-only query as empty', () => {
    const { input, status, cards } = setup();
    typeInInput(input, '   ');
    expect(cards.every((c) => !c.hidden)).toBe(true);
    expect(status.textContent).toBe('Showing 4 of 4 games');
  });

  it('filters by exact integer rating chip', () => {
    const { status, chips, cards } = setup();
    click(chipByValue(chips, '9'));
    expect(cards.filter((c) => !c.hidden).map((c) => c.dataset.searchText)).toEqual([
      'celeste pc platformer',
    ]);
    expect(status.textContent).toBe('Showing 1 of 4 games for rating 9/10');
    click(chipByValue(chips, '7'));
    expect(cards.filter((c) => !c.hidden).map((c) => c.dataset.searchText)).toEqual([
      'super mario odyssey platformer',
    ]);
    expect(status.textContent).toBe('Showing 1 of 4 games for rating 7/10');
  });

  it('marks only the clicked chip as active', () => {
    const { chips } = setup();
    const all = chipByValue(chips, '');
    const nine = chipByValue(chips, '9');
    expect(all.classList.contains('is-active')).toBe(true);
    click(nine);
    expect(nine.classList.contains('is-active')).toBe(true);
    expect(chips.filter((c) => c.classList.contains('is-active'))).toEqual([nine]);
  });

  it('filters unrated games with the "unrated" chip', () => {
    const { status, chips, cards } = setup();
    click(chipByValue(chips, 'unrated'));
    const visible = cards.filter((c) => !c.hidden);
    expect(visible.length).toBe(1);
    expect(visible[0].dataset.rating).toBe('');
    expect(status.textContent).toBe('Showing 1 of 4 games for unrated');
  });

  it('the "All" chip (empty value) shows everything again', () => {
    const { status, chips, cards } = setup();
    click(chipByValue(chips, 'unrated'));
    click(chipByValue(chips, ''));
    expect(cards.every((c) => !c.hidden)).toBe(true);
    expect(status.textContent).toBe('Showing 4 of 4 games');
  });

  it('combines query and rating chip', () => {
    const { input, status, chips, cards } = setup();
    typeInInput(input, 'platformer');
    click(chipByValue(chips, '9'));
    expect(cards.filter((c) => !c.hidden).map((c) => c.dataset.searchText)).toEqual([
      'celeste pc platformer',
    ]);
    expect(status.textContent).toBe('Showing 1 of 4 games for "platformer" & rating 9/10');

    typeInInput(input, 'zelda');
    click(chipByValue(chips, 'unrated'));
    expect(cards.filter((c) => !c.hidden).length).toBe(1);
    expect(status.textContent).toBe('Showing 1 of 4 games for "zelda" & unrated');
  });

  it('does nothing when the input is missing', () => {
    setBody(`
      <p data-games-search-status>Showing 2 games</p>
      <div data-game-card data-search-text="celeste" data-rating="9"></div>
      <div data-game-card data-search-text="zelda" data-rating=""></div>`);
    runScript('games-search.js');
    const status = document.querySelector('[data-games-search-status]');
    const cards = document.querySelectorAll('[data-game-card]');
    expect(status.textContent).toBe('Showing 2 games');
    expect(Array.from(cards).every((c) => !c.hidden)).toBe(true);
  });

  it('does nothing when the status element is missing', () => {
    setBody(`
      <input data-games-search-input>
      <div data-game-card data-search-text="celeste" data-rating="9"></div>`);
    runScript('games-search.js');
    const input = document.querySelector('[data-games-search-input]');
    typeInInput(input, 'celeste');
    expect(document.querySelector('[data-game-card]').hidden).toBe(false);
  });

  it('does nothing when there are no cards', () => {
    setBody(`
      <input data-games-search-input>
      <p data-games-search-status>Showing 0 games</p>`);
    runScript('games-search.js');
    const input = document.querySelector('[data-games-search-input]');
    typeInInput(input, 'celeste');
    expect(document.querySelector('[data-games-search-status]').textContent).toBe('Showing 0 games');
  });
});
