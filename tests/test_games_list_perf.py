"""Performance contract for the ``/games/`` archive listing.

``templates/partials/games_list.html`` used to render every game card at once
(478 cards, ~11k live DOM nodes) with eager cover images. The contract locked
here:

- every cover ``<img>`` in the partial carries ``loading="lazy"``,
  ``decoding="async"`` and explicit ``width``/``height`` (IGDB ``t_cover_big``
  is 264x374), so no cover below the fold loads eagerly and the box is
  reserved before the image arrives (no layout shift),
- a searchable list bigger than one page is *windowed*: the cards ship inside
  an inert ``<template data-games-list-store>`` instead of the live DOM, next
  to an empty ``[data-games-list][data-page-size]`` container, an empty
  ``[data-games-pagination]`` nav and a ``<noscript>`` link fallback, so
  ``static/js/games-search.js`` can render only the visible page while still
  filtering over the full dataset ("Showing X of N games"),
- in the built site (throwaway ``zola build`` copies with 65 and 2 generated
  games) the live DOM of ``/games/`` holds no cards and no cover images when
  windowed (all 65 cards live in the template store, every one with a
  lazy/async/sized image), while a small archive keeps rendering every card
  directly with no store.

Pure stdlib (``re``, ``shutil``, ``subprocess``, ``html.parser``) plus the
project's own ``completions_to_markdown`` generator. Run from the repo root::

    uv run pytest tests/test_games_list_perf.py
"""

import json
import re
import shutil
import subprocess
import tomllib
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest

import completions_to_markdown as ctm
import public_completions as pc
from data_schema import (
    BaseIGDBAsset,
    BaseIGDBGame,
    BaseIGDBNamedEntity,
    BaseIGDBReference,
    DataEntry,
    PersonalCompletion,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
TEMPLATES_DIR = SSG_DIR / "templates"
GAMES_LIST_PARTIAL = TEMPLATES_DIR / "partials" / "games_list.html"
COMPLETIONS_JSON = REPO_ROOT / "iplayed_cli" / "data" / "completions.json"

IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.S)
PAGE_SIZE_RE = re.compile(r"set\s+page_size\s*=\s*(\d+)")
STATUS_RE = re.compile(r"data-games-search-status[^>]*>([^<]*)<", re.S)

# IGDB t_cover_big intrinsic size (see BaseIGDBAssetSize in data_schema.py).
COVER_BIG_WIDTH = 264
COVER_BIG_HEIGHT = 374


def _game_entry(index: int) -> DataEntry:
    game = BaseIGDBGame(
        _id=index,
        slug=f"game-{index:02d}",
        name=f"Game {index:02d}",
        game_type=0,
        url=f"https://www.igdb.com/games/game-{index:02d}",
        cover=BaseIGDBAsset(
            id=1000 + index,
            image_id=f"co{index:04d}",
            url=f"https://images.igdb.com/igdb/image/upload/t_cover_big/co{index:04d}.jpg",
            width=600,
            height=800,
        ),
        genres=[
            BaseIGDBNamedEntity(
                _id=1,
                name="Platformer",
                slug="platformer",
                url="https://www.igdb.com/genres/platformer",
                updated_at=1,
                created_at=1,
            )
        ],
    )
    completion = PersonalCompletion(
        completed_at=datetime(2024, 1, 1, 12, 0, 0) + timedelta(days=index),
        hours_played=float(index),
        played_platforms=[BaseIGDBReference(_id=1, name="PC (Microsoft Windows)")],
        rating=None if index % 4 == 0 else 9.0,
    )
    return DataEntry(game=game, completion=completion)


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


def _built_site(tmp_path_factory, name: str, game_count: int) -> Path:
    """A throwaway copy of ``iplayed_ssg`` with ``game_count`` generated games,
    built with ``zola build``. Returns the site directory; the output is at
    ``<site>/public``."""
    site_dir = tmp_path_factory.mktemp(name) / "iplayed_ssg"
    shutil.copytree(SSG_DIR, site_dir)
    games_dir = site_dir / "content" / "games"
    for stale in games_dir.glob("*.md"):
        if stale.name != "_index.md":
            stale.unlink()
    shutil.rmtree(site_dir / "public", ignore_errors=True)

    entries = [_game_entry(i) for i in range(1, game_count + 1)]
    completions_path = site_dir.parent / "completions.json"
    completions_path.write_text(
        json.dumps([e.model_dump(mode="json") for e in entries], indent=4, ensure_ascii=True),
        encoding="utf-8",
    )
    ctm.generate_markdown_files(str(completions_path), str(games_dir))
    assert len(list(games_dir.glob("*.md"))) == game_count + 1, "expected _index.md plus the games"
    pc.write_public_completions(str(completions_path), str(site_dir / "static" / "completions.json"))

    _zola_build(site_dir)
    return site_dir


class ListingParser(HTMLParser):
    """Collect the games-listing structure of a built ``/games/`` page,
    distinguishing live DOM content from the inert ``<template>`` store."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.template_depth = 0
        self.in_noscript = 0
        self.store_present = False
        self.pagination_present = False
        self.listing_attrs: dict | None = None
        self.live_cards = 0
        self.stored_cards = 0
        self.live_imgs: list[dict] = []
        self.stored_imgs: list[dict] = []
        self.noscript_links = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "template":
            self.template_depth += 1
            if "data-games-list-store" in a:
                self.store_present = True
        elif tag == "noscript":
            self.in_noscript += 1
        elif tag == "div" and "data-game-card" in a:
            if self.template_depth:
                self.stored_cards += 1
            else:
                self.live_cards += 1
        elif tag == "img":
            (self.stored_imgs if self.template_depth else self.live_imgs).append(a)
        elif tag == "div" and "data-games-list" in a and self.listing_attrs is None:
            self.listing_attrs = a
        elif tag == "nav" and "data-games-pagination" in a:
            self.pagination_present = True
        elif tag == "a" and self.in_noscript and a.get("href"):
            self.noscript_links += 1

    def handle_endtag(self, tag):
        if tag == "template" and self.template_depth:
            self.template_depth -= 1
        elif tag == "noscript" and self.in_noscript:
            self.in_noscript -= 1


def parse_games_page(site_dir: Path) -> tuple[str, ListingParser]:
    games_page = site_dir / "public" / "games" / "index.html"
    assert games_page.is_file(), "zola build must generate public/games/index.html"
    html = games_page.read_text(encoding="utf-8")
    parser = ListingParser()
    parser.feed(html)
    parser.close()
    return html, parser


class TestTemplateSource:
    """The partial itself must carry the lazy-image and windowing hooks."""

    def test_cover_img_is_lazy_async_and_sized(self):
        text = GAMES_LIST_PARTIAL.read_text(encoding="utf-8")
        imgs = IMG_TAG_RE.findall(text)
        assert imgs, "games_list.html must render a cover <img>"
        for tag in imgs:
            assert 'loading="lazy"' in tag, f"cover <img> must be lazy-loaded: {tag}"
            assert 'decoding="async"' in tag, f"cover <img> must decode async: {tag}"
            assert re.search(r'width="\d+"', tag), f"cover <img> needs an explicit width: {tag}"
            assert re.search(r'height="\d+"', tag), f"cover <img> needs an explicit height: {tag}"
        # IGDB t_cover_big intrinsic size, so the aspect ratio is known upfront.
        assert f'width="{COVER_BIG_WIDTH}"' in imgs[0], imgs[0]
        assert f'height="{COVER_BIG_HEIGHT}"' in imgs[0], imgs[0]

    def test_windowing_hooks_are_present(self):
        text = GAMES_LIST_PARTIAL.read_text(encoding="utf-8")
        assert "<template" in text and "data-games-list-store" in text, (
            "the windowed card store must be an inert <template data-games-list-store>"
        )
        assert "data-page-size" in text, "the listing must publish its page size"
        assert "data-games-pagination" in text, "a pagination nav hook is required"
        assert "<noscript>" in text, "a no-JavaScript fallback for the windowed list is required"

    def test_page_size_is_smaller_than_the_real_archive(self):
        text = GAMES_LIST_PARTIAL.read_text(encoding="utf-8")
        match = PAGE_SIZE_RE.search(text)
        assert match, "games_list.html must define a page_size for windowed rendering"
        page_size = int(match.group(1))
        archive_size = len(json.loads(COMPLETIONS_JSON.read_text(encoding="utf-8")))
        assert 1 < page_size < archive_size, (
            f"page_size ({page_size}) must split the {archive_size}-game archive into pages"
        )

    def test_page_extra_keys_stay_within_the_frontmatter_contract(self):
        """The windowing additions must not read new page.extra keys."""
        text = GAMES_LIST_PARTIAL.read_text(encoding="utf-8")
        referenced = set(re.findall(r"page\.extra\.(\w+)", text))
        known = {
            "subtitle", "playtime", "completed_at", "url_cover_small", "url_cover_big",
            "all_achievements_unlocked", "backseat_gaming", "comments", "blurb", "blurb_author",
            "additional_content", "backseat_mode", "copy_button", "social_media_image", "stylesheets",
        }
        assert referenced <= known, f"new page.extra keys referenced: {sorted(referenced - known)}"


@pytest.fixture(scope="module")
def built_windowed_site(tmp_path_factory) -> Path:
    """65 games > page size 60: the archive must be windowed."""
    return _built_site(tmp_path_factory, "windowed_site", 65)


@pytest.fixture(scope="module")
def built_small_site(tmp_path_factory) -> Path:
    """2 games <= page size 60: every card must render directly (no store)."""
    return _built_site(tmp_path_factory, "small_site", 2)


class TestBuiltWindowedSite:
    """A freshly built site with 65 games must window the /games/ listing."""

    def test_live_dom_has_no_cards_and_no_images(self, built_windowed_site):
        _, parser = parse_games_page(built_windowed_site)
        assert parser.live_cards == 0, "no game card may live in the initial DOM when windowed"
        assert parser.live_imgs == [], "no cover image may be eager in the initial DOM"

    def test_all_cards_ship_in_the_template_store_with_lazy_images(self, built_windowed_site):
        _, parser = parse_games_page(built_windowed_site)
        assert parser.store_present, "the built page must contain the <template> card store"
        assert parser.stored_cards == 65, f"all 65 cards must be in the store, got {parser.stored_cards}"
        assert len(parser.stored_imgs) == 65, "every card has a cover image"
        for img in parser.stored_imgs:
            assert img.get("loading") == "lazy", f"cover must be lazy: {img}"
            assert img.get("decoding") == "async", f"cover must decode async: {img}"
            assert img.get("width") == str(COVER_BIG_WIDTH), f"cover width: {img}"
            assert img.get("height") == str(COVER_BIG_HEIGHT), f"cover height: {img}"

    def test_pagination_hooks_and_page_size_are_rendered(self, built_windowed_site):
        html, parser = parse_games_page(built_windowed_site)
        assert parser.listing_attrs is not None, "the listing container must be present"
        assert parser.listing_attrs.get("data-page-size") == "60", parser.listing_attrs
        assert parser.pagination_present, "the pagination nav hook must be rendered"
        status = STATUS_RE.search(html)
        assert status and status.group(1).strip() == "Showing 65 games", (
            f"the server-rendered status must count the whole archive, got {status and status.group(1)!r}"
        )

    def test_noscript_fallback_lists_every_game(self, built_windowed_site):
        _, parser = parse_games_page(built_windowed_site)
        assert parser.noscript_links == 65, (
            f"the <noscript> fallback must link all 65 games, got {parser.noscript_links}"
        )


class TestBuiltSmallSite:
    """A small archive (2 games) must keep the plain, fully rendered listing."""

    def test_all_cards_render_directly_without_a_store(self, built_small_site):
        _, parser = parse_games_page(built_small_site)
        assert parser.live_cards == 2, f"both cards must be live, got {parser.live_cards}"
        assert parser.stored_cards == 0
        assert not parser.store_present, "no template store is needed below the page size"
        assert not parser.pagination_present
        assert len(parser.live_imgs) == 2
        for img in parser.live_imgs:
            assert img.get("loading") == "lazy" and img.get("decoding") == "async", img
            assert img.get("width") == str(COVER_BIG_WIDTH) and img.get("height") == str(COVER_BIG_HEIGHT), img


def test_config_still_disables_server_side_pagination():
    """Windowing is client-side, so the section must not paginate server-side
    (that would hide most cards from games-search.js)."""
    index_md = (SSG_DIR / "content" / "games" / "_index.md").read_text(encoding="utf-8")
    frontmatter = tomllib.loads(index_md.split("+++")[1])
    assert frontmatter.get("paginate_by", 0) in (0, None), (
        "content/games/_index.md must keep paginate_by disabled; windowing happens client-side"
    )
