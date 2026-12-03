"""Contract tests for consistent platform/genre/flag name casing across pages.

The generated game frontmatter stores taxonomy names lowercase
(``completions_to_markdown.completion_to_frontmatter`` lowercases platform and
genre names), so the templates render the raw lowercase strings ("xbox series
x|s", "pc (microsoft windows)"). The site normalizes the presentation in CSS
instead of changing the data: ``text-transform: capitalize`` is applied both to
the taxonomy list cards (``.taxonomy-card__name`` and the term-page heading
``.taxonomy-term__title`` in ``sass/css/_taxonomies.scss``) and to the game-page
meta chips (``.terminal-chip`` in ``sass/css/_post.scss``, which used to force
``uppercase``). Everywhere else the names therefore render in the same title
case ("Xbox Series X|S", "Pc (Microsoft Windows)") while the underlying data
stays lowercase.

The contract locked here:

- ``sass/css/_taxonomies.scss`` title-cases ``.taxonomy-card__name`` and defines
  a ``.taxonomy-term__title`` rule for the term-page ``<h1>``,
- ``sass/css/_post.scss`` title-cases ``.terminal-chip`` (no ``uppercase``),
- ``templates/taxonomy_single.html`` gives its ``<h1>`` the
  ``taxonomy-term__title`` class but still renders ``term.name`` raw,
- ``templates/taxonomy_list.html`` and ``templates/game.html`` keep rendering
  the raw term/platform/genre names (no case filter in the HTML),
- in a regenerated throwaway site (markdown generated from a completion via the
  project's own ``completions_to_markdown``, then ``zola build``) the compiled
  stylesheet applies ``text-transform: capitalize`` to both selectors, and the
  generated HTML still carries the raw lowercase names.

Pure stdlib (``re``, ``shutil``, ``subprocess``, ``tomllib``) plus the
project's own ``completions_to_markdown`` generator. Run from the repo root::

    uv run pytest tests/test_taxonomy_casing.py
"""

import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import completions_to_markdown as ctm
import public_completions as pc
from data_schema import BaseIGDBGame, BaseIGDBNamedEntity, BaseIGDBReference, DataEntry, PersonalCompletion

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
SASS_DIR = SSG_DIR / "sass"
TAXONOMIES_SCSS = SASS_DIR / "css" / "_taxonomies.scss"
POST_SCSS = SASS_DIR / "css" / "_post.scss"
TEMPLATES_DIR = SSG_DIR / "templates"
TAXONOMY_LIST_TEMPLATE = TEMPLATES_DIR / "taxonomy_list.html"
TAXONOMY_SINGLE_TEMPLATE = TEMPLATES_DIR / "taxonomy_single.html"
GAME_TEMPLATE = TEMPLATES_DIR / "game.html"
PUBLIC_DIR = SSG_DIR / "public"

# Raw (lowercase) names the fixture game is tagged with, and how they must
# appear verbatim in the generated HTML (the data is never case-mangled).
PLATFORM_PC = "pc (microsoft windows)"
PLATFORM_XBOX = "xbox series x|s"


def scss_rule(text: str, selector: str) -> str:
    """Body of the first ``selector { ... }`` rule in a Sass file."""
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", text)
    assert match, f"{selector} rule not found"
    return match.group(1)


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


@pytest.fixture(scope="module")
def built_site(tmp_path_factory) -> Path:
    """A throwaway copy of ``iplayed_ssg`` with one game tagged with the
    "PC (Microsoft Windows)" and "Xbox Series X|S" platforms, generated through
    the project's own ``completions_to_markdown`` pipeline and built with
    ``zola build``. Returns the site directory; output is at ``<site>/public``.
    """
    site_dir = tmp_path_factory.mktemp("casing_site") / "iplayed_ssg"
    shutil.copytree(SSG_DIR, site_dir)

    # Hermetic content: only the checked-in section file plus the game
    # generated below (generated game markdown is gitignored in the real site).
    games_dir = site_dir / "content" / "games"
    for stale in games_dir.glob("*.md"):
        if stale.name != "_index.md":
            stale.unlink()
    shutil.rmtree(site_dir / "public", ignore_errors=True)

    game = BaseIGDBGame(
        _id=1,
        slug="casing-game",
        name="Casing Game",
        game_type=0,
        url="https://www.igdb.com/games/casing-game",
        genres=[
            BaseIGDBNamedEntity(
                _id=1,
                name="Point & Click",
                slug="point-and-click",
                url="https://www.igdb.com/genres/point-and-click",
                updated_at=1,
                created_at=1,
            )
        ],
    )
    completion = PersonalCompletion(
        completed_at=datetime(2024, 1, 1, 12, 0, 0),
        hours_played=2.0,
        played_platforms=[
            BaseIGDBReference(_id=1, name="PC (Microsoft Windows)"),
            BaseIGDBReference(_id=2, name="Xbox Series X|S"),
        ],
        rating=4.0,
    )
    entry = DataEntry(game=game, completion=completion)

    completions_path = site_dir.parent / "completions.json"
    completions_path.write_text(
        json.dumps([entry.model_dump(mode="json")], indent=4, ensure_ascii=True), encoding="utf-8"
    )
    ctm.generate_markdown_files(str(completions_path), str(games_dir))

    # The documented build step also writes the trimmed completions.json into
    # static/, which templates/index.html loads via get_url(path="completions.json").
    pc.write_public_completions(str(completions_path), str(site_dir / "static" / "completions.json"))

    _zola_build(site_dir)
    return site_dir


class TestTaxonomyListScss:
    """The taxonomy list cards must be title-cased via CSS."""

    def test_taxonomy_card_name_is_capitalized(self):
        rule = scss_rule(TAXONOMIES_SCSS.read_text(encoding="utf-8"), ".taxonomy-card__name")
        assert re.search(r"text-transform:\s*capitalize\s*;", rule), (
            f".taxonomy-card__name must use text-transform: capitalize, got {rule!r}"
        )

    def test_term_page_title_is_capitalized(self):
        text = TAXONOMIES_SCSS.read_text(encoding="utf-8")
        rule = scss_rule(text, ".taxonomy-term__title")
        assert re.search(r"text-transform:\s*capitalize\s*;", rule), (
            f".taxonomy-term__title must use text-transform: capitalize, got {rule!r}"
        )


class TestGamePageScss:
    """The game-page meta chips must use the same title case, not uppercase."""

    def test_terminal_chip_is_capitalized_not_uppercased(self):
        rule = scss_rule(POST_SCSS.read_text(encoding="utf-8"), ".terminal-chip")
        assert re.search(r"text-transform:\s*capitalize\s*;", rule), (
            f".terminal-chip must use text-transform: capitalize, got {rule!r}"
        )
        assert not re.search(r"text-transform:\s*uppercase\s*;", rule), (
            f".terminal-chip must not use text-transform: uppercase, got {rule!r}"
        )


class TestTemplateSource:
    """The templates keep rendering the raw names; casing is CSS-only."""

    def test_taxonomy_list_card_renders_raw_term_name(self):
        text = TAXONOMY_LIST_TEMPLATE.read_text(encoding="utf-8")
        assert re.search(
            r'class="taxonomy-card__name">\{\{\s*term\.name\s*\}\}', text
        ), "taxonomy_list.html must render {{ term.name }} raw inside .taxonomy-card__name"

    def test_taxonomy_single_h1_has_term_title_class_and_raw_name(self):
        text = TAXONOMY_SINGLE_TEMPLATE.read_text(encoding="utf-8")
        h1 = re.search(r"<h1(?:\s[^>]*)?>(.*?)</h1>", text, re.DOTALL | re.IGNORECASE)
        assert h1, "taxonomy_single.html must render an <h1>"
        assert "taxonomy-term__title" in h1.group(0), (
            "the term-page <h1> must carry the taxonomy-term__title class so CSS can title-case it"
        )
        assert "term.name" in h1.group(1), (
            f"the term-page <h1> must render {{ term.name }} raw (data unchanged), got {h1.group(1)!r}"
        )

    def test_game_page_chips_render_raw_names(self):
        text = GAME_TEMPLATE.read_text(encoding="utf-8")
        assert re.search(r'class="terminal-chip"[^>]*>\{\{\s*platform\s*\}\}', text), (
            "game.html must render {{ platform }} raw inside .terminal-chip"
        )
        assert re.search(r'class="terminal-chip"[^>]*>\{\{\s*genre\s*\}\}', text), (
            "game.html must render {{ genre }} raw inside .terminal-chip"
        )


class TestBuiltSite:
    """The freshly built throwaway site must apply one casing everywhere while
    keeping the raw lowercase names in the HTML."""

    def _compiled_css(self, built_site: Path) -> str:
        css_files = sorted((built_site / "public").rglob("*.css"))
        assert css_files, "zola build must emit CSS under public/"
        return "\n".join(f.read_text(encoding="utf-8") for f in css_files)

    def test_compiled_css_capitalizes_cards_and_chips_alike(self, built_site):
        css = self._compiled_css(built_site)
        card_rule = re.search(r"\.taxonomy-card__name\s*\{([^}]*)\}", css)
        chip_rule = re.search(r"\.terminal-chip\s*\{([^}]*)\}", css)
        term_rule = re.search(r"\.taxonomy-term__title\s*\{([^}]*)\}", css)
        assert card_rule and chip_rule and term_rule, (
            "the compiled CSS must contain .taxonomy-card__name, .terminal-chip "
            "and .taxonomy-term__title rules"
        )
        for name, rule in (
            (".taxonomy-card__name", card_rule),
            (".terminal-chip", chip_rule),
            (".taxonomy-term__title", term_rule),
        ):
            assert re.search(r"text-transform:\s*capitalize", rule.group(1)), (
                f"{name} must be text-transform: capitalize in the compiled CSS, got {rule.group(1)!r}"
            )
        assert not re.search(r"text-transform:\s*uppercase", chip_rule.group(1)), (
            f".terminal-chip must not be uppercased in the compiled CSS, got {chip_rule.group(1)!r}"
        )

    def test_platforms_list_keeps_raw_names_in_html(self, built_site):
        platforms_index = built_site / "public" / "platforms" / "index.html"
        assert platforms_index.is_file(), "zola build must generate public/platforms/index.html"
        html = platforms_index.read_text(encoding="utf-8")
        for raw in (PLATFORM_PC, PLATFORM_XBOX):
            assert f'taxonomy-card__name">{raw}<' in html, (
                f"the platforms list must keep the raw lowercase card name {raw!r} "
                "(casing is applied via CSS only), got "
                f"{[m for m in re.findall(r'taxonomy-card__name\">([^<]*)<', html)]}"
            )

    def test_game_page_chips_keep_raw_names_in_html(self, built_site):
        game_pages = sorted((built_site / "public" / "games").glob("*/index.html"))
        assert game_pages, "zola build must generate game pages under public/games/"
        html = "\n".join(p.read_text(encoding="utf-8") for p in game_pages)
        for raw in (PLATFORM_PC, PLATFORM_XBOX):
            assert re.search(r'terminal-chip"[^>]*>' + re.escape(raw) + r"<", html), (
                f"the game page must keep the raw lowercase chip text {raw!r} (casing via CSS only)"
            )

    def test_platform_term_page_heads_with_raw_name_but_title_class(self, built_site):
        term_pages = sorted((built_site / "public" / "platforms").glob("*/index.html"))
        assert term_pages, "zola build must generate platform term pages"
        html = "\n".join(p.read_text(encoding="utf-8") for p in term_pages)
        h1 = re.search(r"<h1([^>]*)>(.*?)</h1>", html, re.DOTALL | re.IGNORECASE)
        assert h1, "a platform term page must render an <h1>"
        assert "taxonomy-term__title" in h1.group(1), (
            "the term-page <h1> must carry taxonomy-term__title so CSS title-cases it"
        )
        assert PLATFORM_PC in re.sub(r"<[^>]+>", "", h1.group(2)), (
            f"the term-page <h1> must keep the raw lowercase name {PLATFORM_PC!r}, got {h1.group(2)!r}"
        )


class TestLocalBuildOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), its
    compiled CSS must apply the same casing. Skipped when public/ does not
    exist (it is gitignored and only produced by a local build)."""

    def test_local_public_css_capitalizes_cards_and_chips(self):
        if not PUBLIC_DIR.is_dir():
            return
        css_files = sorted(PUBLIC_DIR.rglob("*.css"))
        assert css_files, "public/ exists but contains no CSS"
        css = "\n".join(f.read_text(encoding="utf-8") for f in css_files)
        for selector in (".taxonomy-card__name", ".terminal-chip", ".taxonomy-term__title"):
            rule = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
            assert rule and re.search(r"text-transform:\s*capitalize", rule.group(1)), (
                f"{selector} must be text-transform: capitalize in the locally built CSS"
            )
