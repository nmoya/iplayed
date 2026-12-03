"""Contract tests for the "Flags" nav entry and the flag detail page heading.

The ``flags`` taxonomy pages exist (they are listed in the sitemap) but used to
be missing from the site nav, and the flag detail page used to head itself with
the plural list-page name ("Flags: all achievements unlocked"). The contract
locked here:

- ``iplayed_ssg/config.toml`` ``extra.main_menu`` (which
  ``templates/partials/menu.html`` renders on every page through
  ``templates/base.html`` -> ``partials/header.html``) must contain a "Flags"
  entry after Stats / Games / Platforms / Genres, pointing at the ``flags``
  section with ``trailing_slash = true`` and a relative path, so the rendered
  link is the canonical ``https://iplayed.nikolasmoya.com/flags/``,
- ``templates/taxonomy_single.html`` must head a term page with the *singular*
  of the taxonomy name ("Flag: all achievements unlocked"), not the plural,
- in a regenerated throwaway site (markdown generated from a flagged
  completion via the project's own ``completions_to_markdown``, then
  ``zola build``) every page's nav must show Stats / Games / Platforms /
  Genres / Flags in that order with the Flags link on the canonical host, the
  ``/flags/`` target must be generated, and the flag term page must render the
  singular heading,
- when ``iplayed_ssg/public`` exists (after a local ``zola build``), its pages
  must show the same nav.

Pure stdlib (``tomllib``, ``re``, ``shutil``, ``subprocess``, ``html.parser``)
plus the project's own ``completions_to_markdown`` generator. Run from the repo
root::

    uv run pytest tests/test_nav_flags.py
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
CONFIG_TOML = SSG_DIR / "config.toml"
TEMPLATES_DIR = SSG_DIR / "templates"
MENU_PARTIAL = TEMPLATES_DIR / "partials" / "menu.html"
HEADER_PARTIAL = TEMPLATES_DIR / "partials" / "header.html"
BASE_TEMPLATE = TEMPLATES_DIR / "base.html"
TAXONOMY_SINGLE_TEMPLATE = TEMPLATES_DIR / "taxonomy_single.html"
PUBLIC_DIR = SSG_DIR / "public"

CANONICAL_HOST = "iplayed.nikolasmoya.com"
CANONICAL_BASE_URL = f"https://{CANONICAL_HOST}"

EXPECTED_MENU = ["Stats", "Games", "Platforms", "Genres", "Flags"]

NAV_ANCHOR_RE = re.compile(r'<a\s+href="([^"]+)"[^>]*>([^<]+)</a>', re.IGNORECASE)
H1_RE = re.compile(r"<h1(?:\s[^>]*)?>(.*?)</h1>", re.DOTALL | re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")


def config() -> dict:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))


def base_url() -> str:
    return config()["base_url"]


def nav_anchors(html: str) -> list[tuple[str, str]]:
    """(href, label) of every anchor inside the main nav element."""
    nav = re.search(r'<nav class="main-menu".*?</nav>', html, re.DOTALL | re.IGNORECASE)
    assert nav, "the page must contain the <nav class=\"main-menu\"> element"
    return [
        (href, label.strip())
        for href, label in NAV_ANCHOR_RE.findall(nav.group(0))
        if not href.startswith("#")
    ]


def h1_text(html: str) -> str:
    match = H1_RE.search(html)
    assert match, "the page must render an <h1>"
    return TAG_RE.sub("", match.group(1)).strip()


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
    """A throwaway copy of ``iplayed_ssg`` with one flagged game (both flags)
    generated through the project's own ``completions_to_markdown`` pipeline,
    built with ``zola build``. Returns the site directory; the output is at
    ``<site>/public``."""
    site_dir = tmp_path_factory.mktemp("nav_flags_site") / "iplayed_ssg"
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
        slug="flagged-game",
        name="Flagged Game",
        game_type=0,
        url="https://www.igdb.com/games/flagged-game",
        genres=[
            BaseIGDBNamedEntity(
                _id=1,
                name="Card & Board Game",
                slug="card-board-game",
                url="https://www.igdb.com/genres/card-board-game",
                updated_at=1,
                created_at=1,
            )
        ],
    )
    completion = PersonalCompletion(
        completed_at=datetime(2024, 1, 1, 12, 0, 0),
        hours_played=2.0,
        played_platforms=[BaseIGDBReference(_id=1, name="PC (Microsoft Windows)")],
        all_achievements_unlocked=True,
        backseat_gaming=True,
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


class TestNavMenuSource:
    """config.toml must list Flags in the nav, after the other entries."""

    def test_main_menu_is_stats_games_platforms_genres_flags(self):
        menu = config()["extra"]["main_menu"]
        names = [item["name"] for item in menu]
        assert names == EXPECTED_MENU, (
            f"extra.main_menu must be exactly {EXPECTED_MENU} (in order), got {names}"
        )

    def test_flags_entry_targets_the_flags_section_with_canonical_slash(self):
        menu = config()["extra"]["main_menu"]
        flags = next(item for item in menu if item["name"] == "Flags")
        assert flags["url"] == "flags", f"the Flags entry must target the flags section, got {flags['url']!r}"
        assert flags["url"].startswith(("http://", "https://", "//")) is False, (
            "the Flags entry must be a relative path so menu.html renders it through "
            f"get_url() on the canonical host, got {flags['url']!r}"
        )
        assert "nikolasmoya.com" not in flags["url"], "the Flags entry must not hardcode a host"
        assert flags.get("trailing_slash") is True, (
            "the Flags entry must set trailing_slash = true so the nav link is the "
            f"canonical slash URL {CANONICAL_BASE_URL}/flags/"
        )

    def test_nav_chain_renders_the_menu_on_every_page(self):
        """base.html includes header.html, which includes menu.html, so the
        config-driven entries (Flags included) appear in the nav everywhere."""
        base = BASE_TEMPLATE.read_text(encoding="utf-8")
        assert 'include "partials/header.html"' in base, "base.html must include partials/header.html"
        header = HEADER_PARTIAL.read_text(encoding="utf-8")
        assert 'include "partials/menu.html"' in header, "header.html must include partials/menu.html"
        menu = MENU_PARTIAL.read_text(encoding="utf-8")
        assert "config.extra.main_menu" in menu, "menu.html must iterate config.extra.main_menu"
        assert "get_url(path=item.url, trailing_slash=trailing_slash)" in menu, (
            "menu.html must render each entry through get_url() so the link uses the "
            "canonical host"
        )


class TestTaxonomySingleHeadingSource:
    """taxonomy_single.html must head a term page with the singular name."""

    def test_h1_uses_the_singular_taxonomy_name_and_the_term(self):
        text = TAXONOMY_SINGLE_TEMPLATE.read_text(encoding="utf-8")
        h1 = re.search(r"<h1(?:\s[^>]*)?>(.*?)</h1>", text, re.DOTALL | re.IGNORECASE)
        assert h1, "taxonomy_single.html must render an <h1>"
        assert "taxonomy.name | title" not in h1.group(1), (
            f"the term-page <h1> must not use the plural taxonomy name, got {h1.group(1)!r}"
        )
        assert "singular_name | title" in h1.group(1) and "term.name" in h1.group(1), (
            f"the term-page <h1> must be '<singular taxonomy name>: <term>', got {h1.group(1)!r}"
        )

    def test_singularization_covers_ies_and_trailing_s(self):
        text = TAXONOMY_SINGLE_TEMPLATE.read_text(encoding="utf-8")
        assert 'ending_with("ies")' in text and 'replace(from="ies", to="y")' in text, (
            "taxonomy_single.html must singularize names ending in 'ies' (ies -> y)"
        )
        assert 'trim_end_matches(pat="s")' in text, (
            "taxonomy_single.html must singularize names ending in 's' (trim the trailing s)"
        )


class TestBuiltSite:
    """The freshly built throwaway site must show Flags in the nav everywhere
    and head the flag detail page with the singular name."""

    def _html_files(self, built_site: Path) -> list[Path]:
        return sorted((built_site / "public").rglob("*.html"))

    def test_every_page_nav_shows_flags_on_the_canonical_host(self, built_site):
        files = self._html_files(built_site)
        assert files, "zola build must generate HTML pages under public/"
        flags_url = f"{base_url()}/flags/"
        for page in files:
            anchors = nav_anchors(page.read_text(encoding="utf-8"))
            labels = [label for _, label in anchors]
            assert labels == EXPECTED_MENU, (
                f"{page.relative_to(built_site / 'public')}: nav must be {EXPECTED_MENU}, got {labels}"
            )
            hrefs = [href for href, label in anchors if label == "Flags"]
            assert hrefs == [flags_url], (
                f"{page.relative_to(built_site / 'public')}: the Flags nav link must be "
                f"{flags_url!r} (canonical host, trailing slash), got {hrefs}"
            )

    def test_flags_nav_target_is_generated(self, built_site):
        flags_list = built_site / "public" / "flags" / "index.html"
        assert flags_list.is_file(), "zola build must generate public/flags/index.html (the nav target)"

    def test_flag_detail_page_heads_with_singular(self, built_site):
        term_page = built_site / "public" / "flags" / "all achievements unlocked" / "index.html"
        assert term_page.is_file(), (
            "zola build must generate public/flags/all achievements unlocked/index.html"
        )
        assert h1_text(term_page.read_text(encoding="utf-8")) == "Flag: all achievements unlocked", (
            "the flag detail page <h1> must be 'Flag: all achievements unlocked'"
        )

    def test_second_flag_detail_page_heads_with_singular(self, built_site):
        term_page = built_site / "public" / "flags" / "backseat mode" / "index.html"
        assert term_page.is_file(), "zola build must generate public/flags/backseat mode/index.html"
        assert h1_text(term_page.read_text(encoding="utf-8")) == "Flag: backseat mode", (
            "the flag detail page <h1> must be 'Flag: backseat mode'"
        )

    def test_other_taxonomy_term_pages_keep_singular_headings(self, built_site):
        platform_page = (
            built_site / "public" / "platforms" / "pc (microsoft windows)" / "index.html"
        )
        assert platform_page.is_file(), "zola build must generate the platform term page"
        assert h1_text(platform_page.read_text(encoding="utf-8")) == "Platform: pc (microsoft windows)", (
            "the platform term page <h1> must use the singular taxonomy name"
        )


class TestLocalBuildOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), its
    pages must show the Flags nav entry too. Skipped when public/ does not
    exist (it is gitignored and only produced by a local build)."""

    def test_local_public_pages_nav_includes_flags(self):
        if not PUBLIC_DIR.is_dir():
            return
        files = sorted(PUBLIC_DIR.rglob("*.html"))
        assert files, "public/ exists but contains no HTML pages"
        flags_url = f"{base_url()}/flags/"
        for page in files:
            anchors = nav_anchors(page.read_text(encoding="utf-8"))
            assert [label for _, label in anchors] == EXPECTED_MENU, (
                f"{page.relative_to(PUBLIC_DIR)}: nav must be {EXPECTED_MENU}"
            )
            assert flags_url in [href for href, _ in anchors], (
                f"{page.relative_to(PUBLIC_DIR)}: the Flags nav link must be {flags_url!r}"
            )
