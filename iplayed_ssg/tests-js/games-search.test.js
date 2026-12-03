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
      <h3><a href="/games/celeste/">Celeste</a></h3>
    </div>
    <div class="game-card" data-game-card data-search-text="hollow knight metroidvania" data-rating="10">
      <h3><a href="/games/hollow-knight/">Hollow Knight</a></h3>
    </div>
    <div class="game-card" data-game-card data-rating="">
      <h3><a href="/games/zelda/">The Legend of Zelda: Tears of the Kingdom</a></h3>
    </div>
    <div class="game-card" data-game-card data-search-text="super mario odyssey platformer" data-rating="7">
      <h3><a href="/games/mario-odyssey/">Super Mario Odyssey</a></h3>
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

/**
 * Windowed rendering: templates/partials/games_list.html ships the cards of a
 * large archive inside an inert <template data-games-list-store> next to an
 * empty [data-games-list][data-page-size] container and a
 * [data-games-pagination] nav. games-search.js must render only the visible
 * page into the live DOM while filtering over the full dataset.
 */
function windowedCard(i) {
  const n = String(i).padStart(2, '0');
  const rating = i % 4 === 0 ? '' : String(10 - (i % 10));
  const genre = i % 2 === 0 ? 'rpg' : 'platformer';
  return `
    <div class="game-card" data-game-card data-search-text="game-${n} ${genre}" data-rating="${rating}" data-n="${i}">
      <h3 class="post-title"><a href="/games/game-${n}/">Game ${n}</a></h3>
      <img src="https://images.igdb.com/igdb/image/upload/t_cover_big/co${n}.jpg" alt="Game ${n}"
        loading="lazy" decoding="async" width="264" height="374">
    </div>`;
}

function windowedFixture(count, pageSize, liveCount = 0) {
  const cards = Array.from({ length: count }, (_, i) => windowedCard(i + 1));
  const live = cards.slice(0, liveCount).join('\n');
  const stored = cards.slice(liveCount).join('\n');
  return `
  <section class="games-search" aria-label="Filter games">
    <input id="games-search-input" class="games-search__input" type="search" data-games-search-input>
    <div id="games-rating-filter" class="games-search__chips" data-games-rating-chips>
      ${CHIPS}
    </div>
    <p class="games-search__status" data-games-search-status aria-live="polite">Showing ${count} games</p>
  </section>
  <div class="games-listing" data-games-list data-page-size="${pageSize}">${live}</div>
  <template data-games-list-store>${stored}</template>
  <nav class="pagination games-pagination" data-games-pagination aria-label="Games archive pages"></nav>`;
}

function setupWindowed(count, pageSize, liveCount = 0) {
  setBody(windowedFixture(count, pageSize, liveCount));
  runScript('games-search.js');
  const input = document.querySelector('[data-games-search-input]');
  const status = document.querySelector('[data-games-search-status]');
  const listing = document.querySelector('[data-games-list]');
  const chips = Array.from(document.querySelectorAll('[data-rating-chip]'));
  const pageButtons = () => Array.from(document.querySelectorAll('[data-games-pagination] button'));
  const renderedCards = () => Array.from(listing.querySelectorAll('[data-game-card]'));
  const pageButton = (label) => pageButtons().find((b) => b.textContent === label);
  return { input, status, listing, chips, pageButtons, renderedCards, pageButton };
}

describe('games-search.js windowed rendering', () => {
  beforeEach(() => {
    document.documentElement.removeAttribute('data-theme');
  });

  it('renders only the first page from the store on init', () => {
    const { status, renderedCards } = setupWindowed(10, 4);
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['1', '2', '3', '4']);
    expect(status.textContent).toBe('Showing 10 of 10 games');
    // the live DOM only holds the rendered page, not the whole archive
    expect(document.querySelectorAll('[data-game-card]').length).toBe(4);
  });

  it('keeps the lazy/async/sized cover attributes on the rendered clones', () => {
    const { renderedCards } = setupWindowed(10, 4);
    const img = renderedCards()[0].querySelector('img');
    expect(img.getAttribute('loading')).toBe('lazy');
    expect(img.getAttribute('decoding')).toBe('async');
    expect(img.getAttribute('width')).toBe('264');
    expect(img.getAttribute('height')).toBe('374');
  });

  it('builds prev/numbered/next pagination controls with the current page marked', () => {
    const { pageButtons, pageButton } = setupWindowed(10, 4);
    expect(pageButtons().map((b) => b.textContent)).toEqual(['\u2039', '1', '2', '3', '\u203A']);
    expect(pageButton('1').getAttribute('aria-current')).toBe('page');
    expect(pageButton('\u2039').disabled).toBe(true);
    expect(pageButton('\u203A').disabled).toBe(false);
  });

  it('navigates to another page with the numbered buttons', () => {
    const { status, renderedCards, pageButton } = setupWindowed(10, 4);
    click(pageButton('3'));
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['9', '10']);
    expect(status.textContent).toBe('Showing 10 of 10 games');
    expect(pageButton('3').getAttribute('aria-current')).toBe('page');
    expect(pageButton('\u203A').disabled).toBe(true);
    click(pageButton('\u2039'));
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['5', '6', '7', '8']);
    expect(pageButton('2').getAttribute('aria-current')).toBe('page');
  });

  it('filters over the full dataset, not just the visible page', () => {
    const { input, status, renderedCards, pageButtons } = setupWindowed(10, 4);
    typeInInput(input, 'game-08'); // card 8 lives on page 2 of the unfiltered list
    expect(status.textContent).toBe('Showing 1 of 10 games for "game-08"');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['8']);
    expect(pageButtons().length).toBe(0); // a single result page needs no controls
  });

  it('filters by rating chip across all pages', () => {
    const { status, renderedCards, chips } = setupWindowed(10, 4);
    const chip = chips.find((c) => c.value === '10'); // only card 10, on page 3
    click(chip);
    expect(status.textContent).toBe('Showing 1 of 10 games for rating 10/10');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['10']);
  });

  it('filters unrated games across all pages', () => {
    const { status, renderedCards, chips } = setupWindowed(10, 4);
    click(chips.find((c) => c.value === 'unrated')); // cards 4 and 8
    expect(status.textContent).toBe('Showing 2 of 10 games for unrated');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['4', '8']);
  });

  it('combines query and rating chip across all pages', () => {
    const { input, status, renderedCards, chips } = setupWindowed(10, 4);
    typeInInput(input, 'rpg'); // even cards: 2, 4, 6, 8, 10
    click(chips.find((c) => c.value === '8')); // only card 2
    expect(status.textContent).toBe('Showing 1 of 10 games for "rpg" & rating 8/10');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['2']);
  });

  it('resets to page 1 when the filter changes', () => {
    const { input, status, renderedCards, pageButton } = setupWindowed(10, 4);
    click(pageButton('3'));
    typeInInput(input, 'rpg'); // 5 matches -> 2 pages, back on page 1
    expect(status.textContent).toBe('Showing 5 of 10 games for "rpg"');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['2', '4', '6', '8']);
    expect(pageButton('1').getAttribute('aria-current')).toBe('page');
  });

  it('clamps the page when a filter shrinks the result set below the current page', () => {
    const { input, status, renderedCards, pageButtons } = setupWindowed(10, 4);
    click(pageButtons().find((b) => b.textContent === '3'));
    typeInInput(input, 'game-09'); // a single match
    expect(status.textContent).toBe('Showing 1 of 10 games for "game-09"');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['9']);
    expect(pageButtons().length).toBe(0); // one result page needs no controls
  });

  it('combines server-rendered live cards with the store in document order', () => {
    const { status, renderedCards } = setupWindowed(10, 4, 2); // 2 live + 8 stored
    expect(status.textContent).toBe('Showing 10 of 10 games');
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['1', '2', '3', '4']);
    expect(document.querySelectorAll('[data-game-card]').length).toBe(4);
  });

  it('paginates the filtered result set', () => {
    const { input, status, renderedCards, pageButton } = setupWindowed(10, 4);
    typeInInput(input, 'rpg'); // 5 matches -> 2 pages of 4
    expect(status.textContent).toBe('Showing 5 of 10 games for "rpg"');
    click(pageButton('2'));
    expect(renderedCards().map((c) => c.dataset.n)).toEqual(['10']);
    expect(status.textContent).toBe('Showing 5 of 10 games for "rpg"');
    expect(pageButton('2').getAttribute('aria-current')).toBe('page');
  });
});
