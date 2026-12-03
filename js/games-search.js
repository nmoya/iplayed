(function () {
    'use strict';

    // Fallback when the listing does not carry data-page-size.
    var DEFAULT_PAGE_SIZE = 60;

    function initGamesSearch() {
        var input = document.querySelector('[data-games-search-input]');
        var status = document.querySelector('[data-games-search-status]');
        var ratingChips = Array.from(document.querySelectorAll('[data-rating-chip]'));
        var listing = document.querySelector('[data-games-list]');
        var store = document.querySelector('template[data-games-list-store]');
        var pagination = document.querySelector('[data-games-pagination]');

        if (!input || !status) {
            return;
        }

        var liveCards = Array.from(document.querySelectorAll('[data-game-card]'));
        var storeCards = store ? Array.from(store.content.querySelectorAll('[data-game-card]')) : [];

        if (liveCards.length === 0 && storeCards.length === 0) {
            return;
        }

        // Windowed mode: the archive is larger than one page and its cards ship
        // inside an inert <template>, so only the visible page is rendered into
        // the live DOM while filtering still covers every card in the store.
        var windowed = Boolean(store && listing);
        var dataset = liveCards;
        var pageSize = DEFAULT_PAGE_SIZE;
        var page = 1;

        if (windowed) {
            // The listing precedes the store in the document, so document order
            // (live cards first, then the stored ones) is the archive order.
            dataset = liveCards.concat(storeCards);
            var parsedPageSize = parseInt(listing.getAttribute('data-page-size'), 10);
            if (!isNaN(parsedPageSize) && parsedPageSize > 0) {
                pageSize = parsedPageSize;
            }
        }

        var total = dataset.length;

        function readFilters() {
            var query = input.value.trim().toLowerCase();
            var activeChip = null;
            for (var i = 0; i < ratingChips.length; i++) {
                if (ratingChips[i].classList.contains('is-active')) {
                    activeChip = ratingChips[i];
                    break;
                }
            }
            var value = activeChip ? activeChip.value : '';
            var isUnrated = value === 'unrated';
            var exactRating = !isUnrated && value !== '' ? parseInt(value, 10) : NaN;
            var hasRatingFilter = value !== '';
            var suffixParts = [];
            if (query) {
                suffixParts.push('"' + query + '"');
            }
            if (hasRatingFilter) {
                suffixParts.push(isUnrated ? 'unrated' : 'rating ' + exactRating + '/10');
            }
            return {
                query: query,
                isUnrated: isUnrated,
                exactRating: exactRating,
                hasRatingFilter: hasRatingFilter,
                suffix: suffixParts.length ? ' for ' + suffixParts.join(' & ') : '',
            };
        }

        function cardMatches(card, filters) {
            var haystack = card.dataset.searchText || card.textContent.toLowerCase();
            var matchesQuery = !filters.query || haystack.indexOf(filters.query) !== -1;
            var ratingAttr = card.dataset.rating || '';
            var cardRating = Number(ratingAttr);
            var hasCardRating = ratingAttr.length > 0;
            var matchesRating = !filters.hasRatingFilter
                || (filters.isUnrated && !hasCardRating)
                || (!filters.isUnrated && hasCardRating && cardRating === filters.exactRating);
            return matchesQuery && matchesRating;
        }

        function renderPagination(totalPages) {
            if (!pagination) {
                return;
            }
            pagination.textContent = '';
            if (totalPages <= 1) {
                return;
            }
            var ul = document.createElement('ul');
            var addButton = function (label, targetPage, options) {
                options = options || {};
                var li = document.createElement('li');
                var button = document.createElement('button');
                button.type = 'button';
                button.className = 'games-pagination__page' + (options.active ? ' is-active' : '');
                button.textContent = label;
                button.setAttribute('aria-label', options.ariaLabel);
                if (options.active) {
                    button.setAttribute('aria-current', 'page');
                }
                if (options.disabled) {
                    button.disabled = true;
                }
                button.addEventListener('click', function () {
                    page = targetPage;
                    update();
                });
                li.appendChild(button);
                ul.appendChild(li);
            };
            addButton('\u2039', page - 1, {
                disabled: page <= 1,
                ariaLabel: 'Previous page',
            });
            for (var p = 1; p <= totalPages; p++) {
                addButton(String(p), p, {
                    active: p === page,
                    ariaLabel: 'Page ' + p + ' of ' + totalPages,
                });
            }
            addButton('\u203A', page + 1, {
                disabled: page >= totalPages,
                ariaLabel: 'Next page',
            });
            pagination.appendChild(ul);
        }

        function renderWindow(matches) {
            var totalPages = Math.max(1, Math.ceil(matches.length / pageSize));
            if (page > totalPages) {
                page = totalPages;
            }
            if (page < 1) {
                page = 1;
            }
            var start = (page - 1) * pageSize;
            var visibleCards = matches.slice(start, start + pageSize);
            while (listing.firstChild) {
                listing.removeChild(listing.firstChild);
            }
            visibleCards.forEach(function (card) {
                var clone = card.cloneNode(true);
                clone.hidden = false;
                listing.appendChild(clone);
            });
            renderPagination(totalPages);
        }

        function update() {
            var filters = readFilters();
            var flags = dataset.map(function (card) {
                return cardMatches(card, filters);
            });
            var matches = [];
            dataset.forEach(function (card, i) {
                if (flags[i]) {
                    matches.push(card);
                }
            });

            if (windowed) {
                renderWindow(matches);
            } else {
                dataset.forEach(function (card, i) {
                    card.hidden = !flags[i];
                });
            }

            status.textContent = 'Showing ' + matches.length + ' of ' + total + ' games' + filters.suffix;
        }

        input.addEventListener('input', function () {
            page = 1;
            update();
        });
        ratingChips.forEach(function (chip) {
            chip.addEventListener('click', function () {
                ratingChips.forEach(function (c) {
                    c.classList.remove('is-active');
                });
                chip.classList.add('is-active');
                page = 1;
                update();
            });
        });

        update();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initGamesSearch, { once: true });
    } else {
        initGamesSearch();
    }
})();
