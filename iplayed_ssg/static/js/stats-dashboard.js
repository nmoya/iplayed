(function () {
    'use strict';

    function initStatsDashboard() {
        const statsRoot = document.querySelector('[data-stats-root]');
        if (!statsRoot) {
            return;
        }

        const completionsUrl = statsRoot.dataset.completionsUrl;
        const gamesBaseUrl = statsRoot.dataset.gamesBaseUrl || '';

        if (!completionsUrl) {
            return;
        }

        const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        const els = {
            total: document.getElementById('hoursPlayedDisplay'),
            hoursCell: document.getElementById('hoursCell'),
            gamesMonthsCell: document.getElementById('gamesMonthsCell'),
            avgPerMonthCell: document.getElementById('avgPerMonthCell'),
            rangeEl: document.getElementById('hoursPlayedRange'),
            tabs: document.getElementById('year-tabs'),
            heatmap: document.getElementById('monthly-heatmap'),
            monthDetail: document.getElementById('month-detail'),
            platformCanvas: document.getElementById('platformHistogram'),
            ratingCanvas: document.getElementById('ratingHistogram'),
            genreCanvas: document.getElementById('genreComparison'),
            topList: document.getElementById('topGamesByGenre'),
            recentList: document.getElementById('recentCompletions')
        };

        const charts = {};

        function readThemeColors() {
            const styles = getComputedStyle(document.documentElement);
            return {
                text: styles.getPropertyValue('--text-color').trim() || '#ffffff',
                accent: styles.getPropertyValue('--accent-color').trim() || '#ffa86a',
                background: styles.getPropertyValue('--background-color').trim() || '#211f1a',
                accentSoft: 'rgba(255, 168, 106, 0.6)',
                highlight: 'rgba(255, 153, 102, 0.9)',
                grid: 'rgba(255, 255, 255, 0.12)',
                tooltipBg: 'rgba(0, 0, 0, 0.85)'
            };
        }

        let themeColors = readThemeColors();

        // Color helper: parse common color formats and mix two colors.
        function parseColorString(col) {
            if (!col) return { r: 0, g: 0, b: 0 };
            const s = col.trim();
            if (s.startsWith('#')) {
                let hex = s.slice(1);
                if (hex.length === 3) {
                    hex = hex.split('').map((c) => c + c).join('');
                }
                const intVal = parseInt(hex, 16);
                return { r: (intVal >> 16) & 255, g: (intVal >> 8) & 255, b: intVal & 255 };
            }
            const rgbMatch = s.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
            if (rgbMatch) {
                return { r: Number(rgbMatch[1]), g: Number(rgbMatch[2]), b: Number(rgbMatch[3]) };
            }
            // Fallback: use computed style to resolve named colors
            try {
                const el = document.createElement('div');
                el.style.color = s;
                document.body.appendChild(el);
                const resolved = getComputedStyle(el).color;
                document.body.removeChild(el);
                const fallbackMatch = resolved.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
                if (fallbackMatch) {
                    return { r: Number(fallbackMatch[1]), g: Number(fallbackMatch[2]), b: Number(fallbackMatch[3]) };
                }
            } catch (e) {
                // ignore
            }
            return { r: 0, g: 0, b: 0 };
        }

        function mixColors(colorA, colorB, t) {
            const a = parseColorString(colorA);
            const b = parseColorString(colorB);
            const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
            const r = clamp(a.r * (1 - t) + b.r * t);
            const g = clamp(a.g * (1 - t) + b.g * t);
            const bl = clamp(a.b * (1 - t) + b.b * t);
            return `rgb(${r}, ${g}, ${bl})`;
        }

        // WCAG 2.x relative luminance and contrast ratio
        // (https://www.w3.org/TR/WCAG21/#dfn-relative-luminance,
        //  https://www.w3.org/TR/WCAG21/#dfn-contrast-ratio).
        function channelLuminance(value) {
            const s = value / 255;
            return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
        }

        function relativeLuminance(color) {
            return 0.2126 * channelLuminance(color.r)
                + 0.7152 * channelLuminance(color.g)
                + 0.0722 * channelLuminance(color.b);
        }

        function contrastRatio(luminanceA, luminanceB) {
            const lighter = Math.max(luminanceA, luminanceB);
            const darker = Math.min(luminanceA, luminanceB);
            return (lighter + 0.05) / (darker + 0.05);
        }

        // Alpha-composite `top` over `bottom` in sRGB, the way the browser
        // paints `color-mix(in srgb, ...)` results that still have alpha.
        function compositeOver(top, bottom, alpha) {
            const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
            return {
                r: clamp(top.r * alpha + bottom.r * (1 - alpha)),
                g: clamp(top.g * alpha + bottom.g * (1 - alpha)),
                b: clamp(top.b * alpha + bottom.b * (1 - alpha))
            };
        }

        // WCAG AA requires >= 4.5:1 for normal text. A heatmap cell paints
        // var(--accent-color) at a per-cell alpha (--stats-heat-alpha) over
        // the .stats-card backdrop, so no single text color contrasts
        // everywhere: the foreground is picked per cell from the theme colors
        // based on the blended background's luminance (light text below the
        // threshold, dark text above it). sass/css/_stats.scss maps the
        // resulting [data-heat-fg] value to the matching color.
        const WCAG_AA_CONTRAST = 4.5;
        // Small margin on top of 4.5:1 so 8-bit color rounding can never dip below AA.
        const HEATMAP_FG_MIN_RATIO = WCAG_AA_CONTRAST + 0.1;
        // .stats-card background: color-mix(in srgb, var(--background-color) 75%, #050505)
        const STATS_CARD_BACKDROP = { color: { r: 5, g: 5, b: 5 }, mix: 0.75 };

        function heatmapBackdrop() {
            return compositeOver(parseColorString(themeColors.background), STATS_CARD_BACKDROP.color, STATS_CARD_BACKDROP.mix);
        }

        function pickHeatmapForeground(alpha) {
            const cellBackground = compositeOver(parseColorString(themeColors.accent), heatmapBackdrop(), alpha);
            const cellLuminance = relativeLuminance(cellBackground);
            const themeCandidates = [
                { fg: 'text', ratio: contrastRatio(cellLuminance, relativeLuminance(parseColorString(themeColors.text))) },
                { fg: 'bg', ratio: contrastRatio(cellLuminance, relativeLuminance(parseColorString(themeColors.background))) }
            ].sort((a, b) => b.ratio - a.ratio);
            if (themeCandidates[0].ratio >= HEATMAP_FG_MIN_RATIO) {
                return themeCandidates[0].fg;
            }
            // Neither theme color reaches AA on this background; of pure white
            // and pure black at least one always does (>= ~4.58:1 on any color).
            return contrastRatio(cellLuminance, 1) >= contrastRatio(cellLuminance, 0) ? 'white' : 'black';
        }

        function refreshHeatmapCellForegrounds() {
            if (!els.heatmap) {
                return;
            }
            Array.from(els.heatmap.children).forEach((cell) => {
                if (!(cell instanceof HTMLElement)) {
                    return;
                }
                const alphaPercent = parseFloat(cell.style.getPropertyValue('--stats-heat-alpha'));
                const alpha = Number.isFinite(alphaPercent) ? alphaPercent / 100 : 0.15;
                cell.dataset.heatFg = pickHeatmapForeground(alpha);
            });
        }

        if (typeof Chart !== 'undefined') {
            Chart.defaults.color = themeColors.text;
            Chart.defaults.font.family = '"Fira Code", Monaco, Consolas, "Ubuntu Mono", monospace';
            Chart.defaults.font.size = 12;
            Chart.defaults.plugins.tooltip.backgroundColor = themeColors.tooltipBg;
            Chart.defaults.plugins.tooltip.titleColor = themeColors.text;
            Chart.defaults.plugins.tooltip.bodyColor = themeColors.text;
        }

        const numberFormatter = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
        const avgFormatter = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
        const heatmapStripeConfig = {
            stripeCount: 5,
            filledSymbol: '|',
            emptySymbol: '.'
        };

        const formatHours = (value) => `${numberFormatter.format(value)} h`;

        function buildCompletionStripes(count, maxCount) {
            const normalizedMax = Math.max(1, maxCount);
            const filledStripes = count
                ? Math.min(
                    heatmapStripeConfig.stripeCount,
                    Math.max(1, Math.ceil((count / normalizedMax) * heatmapStripeConfig.stripeCount))
                )
                : 0;

            return Array.from({ length: heatmapStripeConfig.stripeCount }, (_, index) => {
                const isFilled = index < filledStripes;
                const stripe = document.createElement('span');
                stripe.className = isFilled
                    ? 'stats-heatmap__stripe stats-heatmap__stripe--filled'
                    : 'stats-heatmap__stripe';
                stripe.textContent = isFilled
                    ? heatmapStripeConfig.filledSymbol
                    : heatmapStripeConfig.emptySymbol;
                return stripe;
            });
        }

        function updateTotals(totalHours, totalGames, monthsCovered, avgGamesPerMonth, periodLabel) {
            if (!els.hoursCell || !els.gamesMonthsCell || !els.avgPerMonthCell || !els.rangeEl) return;

            const totalDays = totalHours / 24;
            const hoursInThousands = totalHours >= 1000 ? numberFormatter.format(totalHours / 1000) + 'k' : formatHours(totalHours);

            // Cell 1: hours and equivalent in days
            els.hoursCell.textContent = `${hoursInThousands} hours (${numberFormatter.format(totalDays)} days)`;

            // Cell 2: games across months
            els.gamesMonthsCell.textContent = `${totalGames}`;

            // Cell 3: average games per month
            els.avgPerMonthCell.textContent = `${avgFormatter.format(avgGamesPerMonth)}`;

            // Range in header: show as "since START until END" or "since YEAR"
            if (periodLabel) {
                const parts = periodLabel.split('–');
                if (parts.length === 2) {
                    els.rangeEl.textContent = `from ${parts[0]} to ${parts[1]}`;
                } else {
                    els.rangeEl.textContent = `since ${periodLabel}`;
                }
            } else {
                els.rangeEl.textContent = '';
            }
        }

        function updateMonthDetail(year, monthIndex, games) {
            if (!els.monthDetail) {
                return;
            }
            els.monthDetail.replaceChildren();
            const heading = document.createElement('strong');
            heading.textContent = `${monthNames[monthIndex]} ${year}`;
            if (!games.length) {
                els.monthDetail.append(heading, document.createTextNode(': no completions logged.'));
                return;
            }
            const list = document.createElement('ul');
            list.className = 'stats-mini-list';
            games.forEach((game) => {
                const item = document.createElement('li');
                item.textContent = game.name;
                list.appendChild(item);
            });
            els.monthDetail.append(heading, list);
        }

        function renderHeatmap(year, months) {
            if (!els.heatmap) {
                return;
            }
            els.heatmap.replaceChildren();
            const monthIndexes = Array.from({ length: 12 }, (_, index) => index);
            const maxCount = Math.max(1, ...monthIndexes.map((idx) => (months[idx] || []).length));
            let activeCell = null;

            monthIndexes.forEach((index) => {
                const games = months[index] || [];
                const value = games.length;
                const cell = document.createElement('button');
                cell.type = 'button';
                cell.className = 'stats-heatmap__cell';
                cell.dataset.count = value;

                const monthEl = document.createElement('span');
                monthEl.className = 'stats-heatmap__month';
                monthEl.textContent = monthNames[index];

                const stripesEl = document.createElement('span');
                stripesEl.className = 'stats-heatmap__stripes';
                stripesEl.setAttribute('aria-hidden', 'true');
                buildCompletionStripes(value, maxCount).forEach((stripe) => stripesEl.appendChild(stripe));

                const srOnlyEl = document.createElement('span');
                srOnlyEl.className = 'sr-only';
                srOnlyEl.textContent = `${value} completion${value === 1 ? '' : 's'}`;

                const valueEl = document.createElement('span');
                valueEl.className = 'stats-heatmap__value';
                valueEl.append(stripesEl, srOnlyEl);

                cell.append(monthEl, valueEl);
                const alpha = 0.08 + (value / maxCount) * 0.92;
                cell.style.setProperty('--stats-heat-alpha', `${(alpha * 100).toFixed(0)}%`);
                cell.dataset.heatFg = pickHeatmapForeground(alpha);

                // Improve contrast for low-count months by interpolating the
                // month label color from a light gray up to the theme text color
                // based on the completion ratio.
                try {
                    // Use a distinct darker gray for months with zero completions
                    const zeroLabelColor = '#9e9e9e';
                    // Slightly lighter endpoint to improve contrast on near-empty months
                    const lowLabelColor = '#f1f1f1';
                    // Use a gentle ease curve so very small ratios stay close to light
                    const rawRatio = Math.max(0, Math.min(1, maxCount ? value / maxCount : 0));
                    const curveExponent = 0.65; // <1 biases towards lighter labels for small values
                    const ratio = Math.pow(rawRatio, curveExponent);
                    const mixed = mixColors(lowLabelColor, themeColors.text || '#000000', ratio);
                    monthEl.style.color = value === 0 ? zeroLabelColor : mixed;
                } catch (e) {
                    // If anything goes wrong, leave color as-is.
                }

                cell.addEventListener('click', () => {
                    if (activeCell) {
                        activeCell.classList.remove('is-active');
                    }
                    cell.classList.add('is-active');
                    activeCell = cell;
                    updateMonthDetail(year, index, games);
                });
                els.heatmap.appendChild(cell);
            });

            const defaultIndex = monthIndexes.find((idx) => (months[idx] || []).length) ?? monthIndexes[monthIndexes.length - 1];
            const defaultCell = els.heatmap.children[defaultIndex];
            if (defaultCell instanceof HTMLElement) {
                defaultCell.classList.add('is-active');
                activeCell = defaultCell;
            }
            updateMonthDetail(year, defaultIndex, months[defaultIndex] || []);
        }

        function renderYearTabs(gamesByYearMonth) {
            if (!els.tabs) {
                return;
            }
            els.tabs.replaceChildren();
            const years = Object.keys(gamesByYearMonth).sort();
            if (!years.length) {
                if (els.monthDetail) {
                    els.monthDetail.textContent = 'No completion data available yet.';
                }
                return;
            }

            const latestYear = years[years.length - 1];
            years.forEach((year) => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'stats-tab';
                button.textContent = year;
                button.setAttribute('role', 'tab');
                button.setAttribute('aria-selected', year === latestYear ? 'true' : 'false');
                button.addEventListener('click', () => {
                    [...els.tabs.children].forEach((tab) => tab.setAttribute('aria-selected', 'false'));
                    button.setAttribute('aria-selected', 'true');
                    renderHeatmap(year, gamesByYearMonth[year]);
                });
                els.tabs.appendChild(button);
            });

            renderHeatmap(latestYear, gamesByYearMonth[latestYear]);
        }

        function renderPlatformHistogram(platformCounts) {
            if (!els.platformCanvas || typeof Chart === 'undefined') {
                return;
            }
            const entries = Object.entries(platformCounts).sort((a, b) => {
                const diff = b[1] - a[1];
                return diff !== 0 ? diff : a[0].localeCompare(b[0]);
            });
            if (!entries.length) {
                els.platformCanvas.replaceWith(createEmptyState('platform data'));
                return;
            }
            const labels = entries.map(([platform]) => platform);
            const data = entries.map(([, count]) => count);

            charts.platform = new Chart(els.platformCanvas, {
                type: 'bar',
                data: {
                    labels,
                    datasets: [{
                        label: 'Completions',
                        data,
                        backgroundColor: themeColors.accentSoft,
                        borderColor: themeColors.accent,
                        borderWidth: 1.5,
                        borderRadius: 4
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        x: {
                            ticks: { color: themeColors.text },
                            grid: { color: themeColors.grid, drawBorder: false }
                        },
                        y: {
                            beginAtZero: true,
                            ticks: { color: themeColors.text },
                            grid: { color: themeColors.grid, drawBorder: false }
                        }
                    }
                }
            });
        }

        function renderRatingHistogram(ratingCounts) {
            if (!els.ratingCanvas || typeof Chart === 'undefined') {
                return;
            }
            const labels = ['10', '9', '8', '7', '6', '5', '4', '3', '2', '1', '0', 'Unrated'];
            const data = labels.map((label) => ratingCounts[label] || 0);
            const total = data.reduce((sum, val) => sum + val, 0);
            if (total === 0) {
                els.ratingCanvas.replaceWith(createEmptyState('ratings'));
                return;
            }

            charts.rating = new Chart(els.ratingCanvas, {
                type: 'bar',
                data: {
                    labels,
                    datasets: [{
                        label: 'Games',
                        data,
                        backgroundColor: themeColors.accentSoft,
                        borderColor: themeColors.accent,
                        borderWidth: 1.5,
                        borderRadius: 4
                    }]
                },
                options: {
                    responsive: true,
                    plugins: { legend: { display: false } },
                    scales: {
                        x: {
                            ticks: { color: themeColors.text },
                            grid: { color: themeColors.grid, drawBorder: false }
                        },
                        y: {
                            beginAtZero: true,
                            ticks: { color: themeColors.text },
                            grid: { color: themeColors.grid, drawBorder: false }
                        }
                    }
                }
            });
        }

        function renderGenreComparison(genreCounts, genreHours) {
            if (!els.genreCanvas || typeof Chart === 'undefined') {
                return;
            }
            const genres = Array.from(new Set([
                ...Object.keys(genreCounts),
                ...Object.keys(genreHours)
            ]));
            if (!genres.length) {
                els.genreCanvas.replaceWith(createEmptyState('genre breakdowns'));
                return;
            }

            const points = genres.map((genre) => {
                const completions = genreCounts[genre] || 0;
                const hours = genreHours[genre] || 0;
                const avgHours = completions ? hours / completions : 0;
                return {
                    genre,
                    completions,
                    hours,
                    avgHours
                };
            }).filter((point) => point.completions > 0 || point.hours > 0);

            if (!points.length) {
                els.genreCanvas.replaceWith(createEmptyState('genre breakdowns'));
                return;
            }

            const maxAverageHours = Math.max(...points.map((point) => point.avgHours), 1);
            const radiusForAverage = (avgHours) => {
                const minRadius = 6;
                const maxRadius = 28;
                const scale = (avgHours / maxAverageHours) || 0;
                return minRadius + scale * (maxRadius - minRadius);
            };

            const dataset = points.map((point) => {
                const plottedCompletions = point.completions > 0 ? point.completions : 1;
                const plottedHours = point.hours > 0 ? point.hours : 0.1;
                return {
                    x: plottedCompletions,
                    y: plottedHours,
                    r: radiusForAverage(point.avgHours),
                    genre: point.genre,
                    completions: point.completions,
                    hours: point.hours,
                    avgHours: point.avgHours
                };
            });

            const maxHours = Math.max(...points.map((point) => point.hours), 0);
            const maxCompletions = Math.max(...points.map((point) => point.completions), 0);
            const suggestedMaxHours = Math.max(maxHours ? Math.ceil(maxHours * 1.15) : 1, 1);
            const suggestedMaxCompletions = Math.max(maxCompletions ? Math.ceil(maxCompletions * 1.15) : 1, 1);

            charts.genre = new Chart(els.genreCanvas, {
                type: 'bubble',
                data: {
                    datasets: [
                        {
                            label: 'Genre dedication',
                            data: dataset,
                            backgroundColor: themeColors.accentSoft,
                            borderColor: themeColors.accent,
                            borderWidth: 1.5
                        }
                    ]
                },
                options: {
                    responsive: true,
                    interaction: { mode: 'nearest', intersect: true },
                    scales: {
                        x: {
                            type: 'logarithmic',
                            title: {
                                display: true,
                                text: 'Completions'
                            },
                            min: 0.8,
                            suggestedMax: suggestedMaxCompletions,
                            ticks: {
                                color: themeColors.text,
                                callback: (value) => numberFormatter.format(value)
                            },
                            grid: { color: themeColors.grid, drawBorder: false }
                        },
                        y: {
                            type: 'logarithmic',
                            title: {
                                display: true,
                                text: 'Hours played'
                            },
                            min: 1,
                            suggestedMax: suggestedMaxHours,
                            ticks: {
                                color: themeColors.text,
                                callback: (value) => formatHours(value)
                            },
                            grid: { color: themeColors.grid, drawBorder: false }
                        }
                    },
                    plugins: {
                        tooltip: {
                            callbacks: {
                                title(context) {
                                    const raw = context[0]?.raw;
                                    return raw?.genre || 'Genre';
                                },
                                label(context) {
                                    const raw = context.raw || {};
                                    const details = [];
                                    if (Number.isFinite(raw.completions)) {
                                        details.push(`Completions: ${raw.completions}`);
                                    }
                                    if (Number.isFinite(raw.hours)) {
                                        details.push(`Hours: ${formatHours(raw.hours)}`);
                                    }
                                    if (Number.isFinite(raw.avgHours) && raw.avgHours > 0) {
                                        details.push(`Avg hours/game: ${numberFormatter.format(raw.avgHours)}`);
                                    }
                                    return details;
                                }
                            }
                        },
                        legend: {
                            display: false
                        }
                    }
                }
            });
        }

        function renderRecentCompletions(entries) {
            if (!els.recentList) {
                return;
            }
            els.recentList.replaceChildren();
            if (!entries.length) {
                els.recentList.appendChild(createEmptyMessage('No recent completions logged.'));
                return;
            }

            entries.forEach((entry) => {
                const row = document.createElement('div');
                row.className = 'stats-list__item stats-list__item--recent';

                const coverEl = document.createElement('span');
                coverEl.className = 'stats-list__cover';
                if (entry.cover) {
                    const img = document.createElement('img');
                    img.src = entry.cover;
                    img.alt = `Cover art for ${entry.name}`;
                    img.loading = 'lazy';
                    img.decoding = 'async';
                    coverEl.appendChild(img);
                } else {
                    coverEl.classList.add('stats-list__cover--placeholder');
                    coverEl.textContent = (entry.name || '?').charAt(0).toUpperCase();
                    coverEl.setAttribute('aria-hidden', 'true');
                }

                const dateEl = document.createElement('span');
                dateEl.className = 'stats-list__date';
                dateEl.textContent = entry.displayDate;

                const gameEl = document.createElement('strong');
                gameEl.className = 'stats-list__game';
                const link = document.createElement('a');
                if (entry.permalink) {
                    link.href = entry.permalink;
                } else {
                    link.setAttribute('aria-disabled', 'true');
                    link.href = 'javascript:void(0)';
                }
                link.textContent = entry.name;
                link.className = 'stats-list__game-link';
                gameEl.appendChild(link);

                row.append(coverEl, gameEl, dateEl);
                els.recentList.appendChild(row);
            });
        }

        function renderTopGames(topGamesByGenre) {
            if (!els.topList) {
                return;
            }
            els.topList.replaceChildren();
            const entries = Object.entries(topGamesByGenre).sort(([genreA, infoA], [genreB, infoB]) => {
                const diff = (infoB?.hours || 0) - (infoA?.hours || 0);
                return diff !== 0 ? diff : genreA.localeCompare(genreB);
            });
            if (!entries.length) {
                els.topList.appendChild(createEmptyMessage('No genre data yet.'));
                return;
            }
            entries.forEach(([genre, info]) => {
                const row = document.createElement('div');
                row.className = 'stats-list__item';

                const genreEl = document.createElement('span');
                genreEl.className = 'stats-list__genre';
                genreEl.textContent = genre;

                const gameEl = document.createElement('strong');
                gameEl.className = 'stats-list__game';
                const link = document.createElement('a');
                link.className = 'stats-list__game-link';
                if (info.permalink) {
                    link.href = info.permalink;
                } else {
                    link.setAttribute('aria-disabled', 'true');
                    link.href = 'javascript:void(0)';
                }
                link.textContent = info.name;
                gameEl.appendChild(link);

                const hoursEl = document.createElement('span');
                hoursEl.className = 'stats-list__hours';
                hoursEl.textContent = `${numberFormatter.format(info.hours)} h`;

                row.append(genreEl, gameEl, hoursEl);
                els.topList.appendChild(row);
            });
        }

        function createEmptyMessage(message) {
            const note = document.createElement('p');
            note.className = 'stats-empty';
            note.textContent = message;
            return note;
        }

        function createEmptyState(label) {
            return createEmptyMessage(`No ${label} yet come back after logging more games.`);
        }

        async function loadStats() {
            try {
                const response = await fetch(completionsUrl, { cache: 'no-cache' });
                if (!response.ok) {
                    throw new Error(`Failed to load stats (${response.status})`);
                }
                const payload = await response.json();
                const completions = Array.isArray(payload) ? payload : [];

                const gamesByYearMonth = {};
                const platformCounts = {};
                const ratingCounts = {};
                const genreHoursCounts = {};
                const genreCounts = {};
                const topGamesByGenre = {};
                const recentCompletions = [];
                let totalHours = 0;
                let earliestDate = null;
                let latestDate = null;

                completions.forEach((entry) => {
                    const completionInfo = entry?.completion;
                    const gameInfo = entry?.game;
                    if (!completionInfo || !gameInfo) {
                        return;
                    }
                    const date = new Date(completionInfo.completed_at);
                    if (Number.isNaN(date.getTime())) {
                        return;
                    }
                    const year = date.getFullYear();
                    const month = date.getMonth();
                    const hoursPlayed = Number(completionInfo.hours_played) || 0;
                    const gameName = gameInfo.name || 'Unknown game';

                    // track earliest / latest completion dates
                    if (!earliestDate || date < earliestDate) earliestDate = date;
                    if (!latestDate || date > latestDate) latestDate = date;

                    gamesByYearMonth[year] = gamesByYearMonth[year] || {};
                    gamesByYearMonth[year][month] = gamesByYearMonth[year][month] || [];
                    gamesByYearMonth[year][month].push({ name: gameName, hours: hoursPlayed });
                    const gamePermalink = gameInfo.slug ? `${gamesBaseUrl}${gameInfo.slug}/` : null;
                    recentCompletions.push({
                        name: gameName,
                        slug: gameInfo.slug,
                        completedAt: date,
                        cover: gameInfo.cover?.url || null,
                        displayDate: date.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }),
                        permalink: gamePermalink
                    });

                    (completionInfo.played_platforms || []).forEach((platform) => {
                        const name = platform?.name || 'Unknown platform';
                        platformCounts[name] = (platformCounts[name] || 0) + 1;
                    });

                    const rawRating = completionInfo.rating;
                    if (Number.isFinite(rawRating)) {
                        const rounded = Math.round(rawRating);
                        const bucket = Math.min(10, Math.max(0, rounded)).toString();
                        ratingCounts[bucket] = (ratingCounts[bucket] || 0) + 1;
                    } else {
                        ratingCounts['Unrated'] = (ratingCounts['Unrated'] || 0) + 1;
                    }

                    (gameInfo.genres || []).forEach((genre) => {
                        const genreName = genre?.name || 'Unknown';
                        if (!topGamesByGenre[genreName] || hoursPlayed > topGamesByGenre[genreName].hours) {
                            topGamesByGenre[genreName] = { name: gameName, hours: hoursPlayed, permalink: gamePermalink };
                        }
                        genreCounts[genreName] = (genreCounts[genreName] || 0) + 1;
                        genreHoursCounts[genreName] = (genreHoursCounts[genreName] || 0) + hoursPlayed;
                    });

                    totalHours += hoursPlayed;
                });

                const latestFive = recentCompletions
                    .filter((item) => item.completedAt instanceof Date && !Number.isNaN(item.completedAt.getTime()))
                    .sort((a, b) => b.completedAt - a.completedAt)
                    .slice(0, 5);

                // Compute months covered (inclusive)
                let monthsCovered = 0;
                let periodLabel = null;
                if (earliestDate && latestDate) {
                    monthsCovered = (latestDate.getFullYear() - earliestDate.getFullYear()) * 12 + (latestDate.getMonth() - earliestDate.getMonth()) + 1;
                    const startYear = earliestDate.getFullYear();
                    const endYear = latestDate.getFullYear();
                    periodLabel = startYear === endYear ? `${startYear}` : `${startYear}–${endYear}`;
                }
                const avgGamesPerMonth = monthsCovered > 0 ? (completions.length / monthsCovered) : 0;

                renderRecentCompletions(latestFive);
                updateTotals(totalHours, completions.length, monthsCovered, avgGamesPerMonth, periodLabel);
                renderYearTabs(gamesByYearMonth);
                renderPlatformHistogram(platformCounts);
                renderRatingHistogram(ratingCounts);
                renderGenreComparison(genreCounts, genreHoursCounts);
                renderTopGames(topGamesByGenre);
            } catch (error) {
                console.error(error);
                if (els.monthDetail) {
                    els.monthDetail.textContent = 'Unable to load statistics right now.';
                }
                if (els.total && els.rangeEl) {
                    els.total.textContent = '';
                    els.rangeEl.textContent = error.message;
                }
            }
        }

        // The theme switcher only flips [data-theme] on <html>; re-pick the
        // heatmap cell foregrounds so they keep >= 4.5:1 in the new theme.
        if (typeof MutationObserver !== 'undefined') {
            const themeObserver = new MutationObserver(() => {
                themeColors = readThemeColors();
                refreshHeatmapCellForegrounds();
            });
            themeObserver.observe(document.documentElement, {
                attributes: true,
                attributeFilter: ['data-theme']
            });
        }

        loadStats();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initStatsDashboard, { once: true });
    } else {
        initStatsDashboard();
    }
})();
