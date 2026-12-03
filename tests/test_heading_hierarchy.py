"""Contract tests for the heading hierarchy of the ``iplayed_ssg`` site.

The Home page and ``/games/`` used to render no ``<h1>`` at all, while
``/games/`` rendered one ``<h2>`` card title per game — a broken heading
outline. The contract locked here:

- ``templates/index.html`` renders exactly one ``<h1>`` (the site title,
  ``config.title``) and ``templates/games.html`` exactly one ``<h1>`` (the
  section title, "Games"),
- ``templates/partials/games_list.html`` renders every per-game card title
  as an ``<h3 class="post-title">`` and contains no ``<h2>``,
- no template renders a game-card title as an ``<h2>``,
- in the built site (a throwaway ``zola build`` of a copy of
  ``iplayed_ssg`` with two generated games, or ``iplayed_ssg/public`` when a
  local build exists) every page has exactly one ``<h1>``, it is the first
  heading, no heading deeper than ``h3`` is used, the home page's headings
  after the ``h1`` are ``h2`` (the stats cards), and on ``/games/`` every
  card title is an ``h3`` with no ``h2`` on the page — i.e. the order is
  h1 -> h2/h3 with no skipped levels.

Pure stdlib (``re``, ``shutil``, ``subprocess``, ``html.parser``,
``tomllib``) plus the project's own ``completions_to_markdown`` generator.
Run from the repo root::

    uv run pytest tests/test_heading_hierarchy.py
"""

import json
import re
import shutil
import subprocess
import tomllib
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pytest

import completions_to_markdown as ctm
import public_completions as pc
from data_schema import BaseIGDBGame, BaseIGDBNamedEntity, BaseIGDBReference, DataEntry, PersonalCompletion

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
TEMPLATES_DIR = SSG_DIR / "templates"
CONFIG_TOML = SSG_DIR / "config.toml"
PUBLIC_DIR = SSG_DIR / "public"
GAMES_LIST_PARTIAL = TEMPLATES_DIR / "partials" / "games_list.html"

HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
OPENING_HEADING_RE = re.compile(r"<(h[1-6])(?:\s[^>]*)?>", re.IGNORECASE)


def site_title() -> str:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))["title"]


class HeadingCollector(HTMLParser):
    """Collect every heading element as ``(level, text, class_attr)`` in
    document order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings: list[tuple[int, str, str]] = []
        self._current: list | None = None

    def handle_starttag(self, tag, attrs):
        if tag in HEADING_TAGS:
            self._current = [int(tag[1]), "", dict(attrs).get("class", "")]

    def handle_data(self, data):
        if self._current is not None:
            self._current[1] += data

    def handle_endtag(self, tag):
        if self._current is not None and tag == f"h{self._current[0]}":
            self.headings.append((self._current[0], self._current[1].strip(), self._current[2]))
            self._current = None


def headings_of(html_path: Path) -> list[tuple[int, str, str]]:
    collector = HeadingCollector()
    collector.feed(html_path.read_text(encoding="utf-8"))
    collector.close()
    return collector.headings


def _zola_build(site_dir: Path) -> None:
    """Run ``zola build`` in ``site_dir`` using the project's toolchain.

    Prefers a ``zola`` on PATH (as in CI); otherwise falls back to the repo's
    nix shell (``nix-shell --run 'cd <site_dir> && zola build'``).
    """
    zola = shutil.which("zola")
    if zola:
        cmd, cwd = [zola, "build"], site_dir
    elif shutil.which("nix-shell"):
        cmd, cwd = ["nix-shell", "--run", f"cd {site_dir} && zola build"], REPO_ROOT
    else:
        pytest.skip("neither zola nor nix-shell is available to build the site")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, (
        f"zola build failed (cmd={cmd}, cwd={cwd}):\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )


def _game_entry(game_id: int, slug: str, name: str, platform: str, rating: float | None) -> DataEntry:
    game = BaseIGDBGame(
        _id=game_id,
        slug=slug,
        name=name,
        game_type=0,
        url=f"https://www.igdb.com/games/{slug}",
        genres=[
            BaseIGDBNamedEntity(
                _id=game_id,
                name="Platformer",
                slug="platformer",
                url="https://www.igdb.com/genres/platformer",
                updated_at=1,
                created_at=1,
            )
        ],
    )
    completion = PersonalCompletion(
        completed_at=datetime(2024, 1, game_id, 12, 0, 0),
        hours_played=float(game_id),
        played_platforms=[BaseIGDBReference(_id=1, name=platform)],
        rating=rating,
    )
    return DataEntry(game=game, completion=completion)


@pytest.fixture(scope="module")
def built_site(tmp_path_factory) -> Path:
    """A throwaway copy of ``iplayed_ssg`` with two games generated through the
    project's own ``completions_to_markdown`` pipeline, built with ``zola build``.
    Returns the site directory; the output is at ``<site>/public``."""
    site_dir = tmp_path_factory.mktemp("headings_site") / "iplayed_ssg"
    shutil.copytree(SSG_DIR, site_dir)

    # Hermetic content: only the checked-in section file plus the games
    # generated below (generated game markdown is gitignored in the real site).
    games_dir = site_dir / "content" / "games"
    for stale in games_dir.glob("*.md"):
        if stale.name != "_index.md":
            stale.unlink()
    shutil.rmtree(site_dir / "public", ignore_errors=True)

    entries = [
        _game_entry(1, "alpha-game", "Alpha Game", "PC (Microsoft Windows)", 9.0),
        _game_entry(2, "beta-game", "Beta Game", "PlayStation 5", None),
    ]
    completions_path = site_dir.parent / "completions.json"
    completions_path.write_text(
        json.dumps([e.model_dump(mode="json") for e in entries], indent=4, ensure_ascii=True),
        encoding="utf-8",
    )
    ctm.generate_markdown_files(str(completions_path), str(games_dir))
    assert len(list(games_dir.glob("*.md"))) == 3, "expected _index.md plus the two generated games"

    # The documented build step also writes the trimmed completions.json into
    # static/, which templates/index.html loads via get_url(path="completions.json").
    pc.write_public_completions(str(completions_path), str(site_dir / "static" / "completions.json"))

    _zola_build(site_dir)
    return site_dir


def _assert_valid_outline(headings: list[tuple[int, str, str]], page: Path) -> list[tuple[int, str, str]]:
    """Every page: exactly one h1, it is the first heading, and no heading
    deeper than h3 is used (order h1 -> h2/h3, no skipped levels)."""
    h1s = [h for h in headings if h[0] == 1]
    assert len(h1s) == 1, f"{page}: expected exactly one <h1>, got {len(h1s)} (headings={headings})"
    assert headings, f"{page}: no headings found at all"
    assert headings[0][0] == 1, f"{page}: the first heading must be the <h1>, got h{headings[0][0]}"
    deep = [h for h in headings if h[0] > 3]
    assert not deep, f"{page}: headings deeper than h3 are not allowed (h1 -> h2/h3): {deep}"
    return h1s


class TestTemplateSource:
    """The templates themselves must carry the heading contract."""

    def test_index_template_has_exactly_one_h1_with_the_site_title(self):
        text = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
        openings = OPENING_HEADING_RE.findall(text)
        assert openings.count("h1") == 1, f"index.html must contain exactly one <h1>, got {openings}"
        h1 = re.search(r"<h1(?:\s[^>]*)?>(.*?)</h1>", text, re.DOTALL | re.IGNORECASE)
        assert h1, "index.html must render an <h1> element"
        assert "config.title" in h1.group(1), (
            f"the home page <h1> must be the site title (config.title), got {h1.group(1)!r}"
        )

    def test_games_template_has_exactly_one_h1_with_the_section_title(self):
        text = (TEMPLATES_DIR / "games.html").read_text(encoding="utf-8")
        openings = OPENING_HEADING_RE.findall(text)
        assert openings.count("h1") == 1, f"games.html must contain exactly one <h1>, got {openings}"
        h1 = re.search(r"<h1(?:\s[^>]*)?>(.*?)</h1>", text, re.DOTALL | re.IGNORECASE)
        assert h1, "games.html must render an <h1> element"
        assert "section.title" in h1.group(1), (
            f"the games page <h1> must be the section title ('Games'), got {h1.group(1)!r}"
        )

    def test_games_list_partial_renders_card_titles_as_h3(self):
        text = GAMES_LIST_PARTIAL.read_text(encoding="utf-8")
        assert "<h2" not in text, "partials/games_list.html must not render any <h2> anymore"
        assert '<h3 class="post-title">' in text, (
            "the per-game card title must be rendered as <h3 class=\"post-title\">"
        )
        assert text.count("<h3") == text.count("</h3>"), "every <h3> in games_list.html must be closed"

    def test_no_template_renders_a_card_title_as_h2(self):
        offenders = []
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            for match in OPENING_HEADING_RE.finditer(text):
                if match.group(1).lower() == "h2":
                    tag = match.group(0)
                    if "post-title" in tag:
                        offenders.append(f"{template.relative_to(SSG_DIR)}: {tag}")
        assert not offenders, f"no template may render a game-card title as <h2>: {offenders}"


class TestBuiltSite:
    """The freshly built throwaway site must satisfy the heading contract."""

    def _html_files(self, built_site: Path) -> list[Path]:
        return sorted((built_site / "public").rglob("*.html"))

    def test_every_built_page_has_exactly_one_h1_first(self, built_site):
        files = self._html_files(built_site)
        assert files, "zola build must generate HTML pages under public/"
        for page in files:
            _assert_valid_outline(headings_of(page), page.relative_to(built_site / "public"))

    def test_home_page_h1_is_the_site_title(self, built_site):
        home = built_site / "public" / "index.html"
        assert home.is_file(), "zola build must generate public/index.html"
        headings = headings_of(home)
        h1s = _assert_valid_outline(headings, Path("index.html"))
        assert h1s[0][1] == site_title(), f"home <h1> must be the site title {site_title()!r}, got {h1s[0][1]!r}"
        # Home: h1 -> h2 (the stats cards), no h3/h4+.
        levels = {h[0] for h in headings}
        assert levels == {1, 2}, f"home page headings must be h1 followed by h2 stats cards, got levels {levels}"

    def test_games_page_h1_and_h3_card_titles(self, built_site):
        games_page = built_site / "public" / "games" / "index.html"
        assert games_page.is_file(), "zola build must generate public/games/index.html"
        headings = headings_of(games_page)
        h1s = _assert_valid_outline(headings, Path("games/index.html"))
        assert h1s[0][1] == "Games", f"games page <h1> must be 'Games', got {h1s[0][1]!r}"

        h2s = [h for h in headings if h[0] == 2]
        assert not h2s, f"/games/ must not render <h2> card titles anymore, got {h2s}"

        card_titles = [h for h in headings if h[0] == 3 and "post-title" in h[2]]
        assert len(card_titles) == 2, (
            f"/games/ must render one <h3 class=\"post-title\"> per game (2 games), got {card_titles}"
        )
        assert {t[1] for t in card_titles} == {"Alpha Game", "Beta Game"}, (
            f"card titles must be the game names, got {[t[1] for t in card_titles]}"
        )

    def test_taxonomy_term_page_keeps_one_h1_and_h3_cards(self, built_site):
        term_pages = sorted((built_site / "public" / "platforms").rglob("index.html"))
        term_pages = [p for p in term_pages if p.parent != built_site / "public" / "platforms"]
        assert term_pages, "zola build must generate taxonomy term pages under public/platforms/"
        for page in term_pages:
            headings = headings_of(page)
            _assert_valid_outline(headings, page.relative_to(built_site / "public"))
            card_titles = [h for h in headings if h[0] == 3 and "post-title" in h[2]]
            assert card_titles, f"{page}: taxonomy term pages must list games as h3 card titles"
            h2s = [h for h in headings if h[0] == 2]
            assert not h2s, f"{page}: card titles must not be <h2>, got {h2s}"


class TestLocalBuildOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), it
    must satisfy the same contract. Skipped when public/ does not exist (it
    is gitignored and only produced by a local build)."""

    def test_local_public_pages_have_one_h1_and_h3_cards(self):
        if not PUBLIC_DIR.is_dir():
            return
        files = sorted(PUBLIC_DIR.rglob("*.html"))
        assert files, "public/ exists but contains no HTML pages"
        for page in files:
            _assert_valid_outline(headings_of(page), page.relative_to(PUBLIC_DIR))
        games_page = PUBLIC_DIR / "games" / "index.html"
        if games_page.is_file():
            headings = headings_of(games_page)
            h2s = [h for h in headings if h[0] == 2]
            assert not h2s, f"public/games/index.html must not render <h2> card titles: {h2s}"
            # Whatever cards are present (the games markdown is generated and
            # gitignored, so a local build may have none) must be h3 titles.
            card_titles = [h for h in headings if "post-title" in h[2]]
            bad = [h for h in card_titles if h[0] != 3]
            assert not bad, f"public/games/index.html card titles must be <h3>: {bad}"
