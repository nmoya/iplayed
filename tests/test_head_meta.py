"""Contract tests for the ``<head>`` meta every page of ``iplayed_ssg`` renders.

The site used to ship no ``<link rel="icon">`` (browsers fell back to the host
default ``favicon.ico``), no ``og:image`` / Twitter card on pages without a
per-page ``extra.social_media_image``, and no ``meta name="description"`` on
the home page (``templates/index.html`` only rendered ``section.description``,
which ``content/_index.md`` does not set). These tests lock the fixed contract:

- ``config.toml`` declares ``extra.favicon`` (an image in ``iplayed_ssg/static``)
  and a default ``extra.social_media_image`` (path + alt text, also in static),
- ``templates/base.html`` renders ``<link rel="icon">`` + ``apple-touch-icon``
  from ``extra.favicon``, and falls back to ``extra.social_media_image`` so
  every page emits ``og:image`` (with width/height/type/alt), ``og:description``
  and ``twitter:card`` = ``summary_large_image`` with ``twitter:image``,
- ``templates/index.html`` falls back to ``config.description`` (the home
  tagline) so the home page has a meta description like every subpage,
- a regenerated site (one game generated through the project's own
  ``completions_to_markdown``, then ``zola build`` in a throwaway copy of
  ``iplayed_ssg``) renders all of the above on every generated HTML page, with
  absolute ``og:image``/``twitter:image`` URLs on the canonical host that
  actually resolve to an image in ``public/`` (so link previews show an image),
- when ``iplayed_ssg/public`` exists (after a local ``zola build``), the same
  checks apply to it.

Pure stdlib (``tomllib``, ``re``, ``shutil``, ``subprocess``, ``struct``,
``urllib.parse``, ``pathlib``) plus the project's own generator. Run from the
repo root::

    uv run pytest tests/test_head_meta.py
"""

import json
import re
import shutil
import struct
import subprocess
import tomllib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import pytest

import completions_to_markdown as ctm
from data_schema import BaseIGDBGame, BaseIGDBNamedEntity, BaseIGDBReference, DataEntry, PersonalCompletion

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
TEMPLATES_DIR = SSG_DIR / "templates"
STATIC_DIR = SSG_DIR / "static"
PUBLIC_DIR = SSG_DIR / "public"
BASE_HTML = TEMPLATES_DIR / "base.html"
INDEX_HTML = TEMPLATES_DIR / "index.html"

CANONICAL_HOST = "iplayed.nikolasmoya.com"
CANONICAL_BASE_URL = f"https://{CANONICAL_HOST}"

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".avif", ".bmp"}

# <head> elements every rendered page must carry.
ICON_RE = re.compile(r'<link rel="icon"[^>]*>')
APPLE_TOUCH_ICON_RE = re.compile(r'<link rel="apple-touch-icon"[^>]*>')
DESCRIPTION_RE = re.compile(r'<meta name="description" content="([^"]*)">')
OG_IMAGE_RE = re.compile(r'<meta property="og:image" content="([^"]*)">')
OG_IMAGE_WIDTH_RE = re.compile(r'<meta property="og:image:width" content="([^"]*)">')
OG_IMAGE_HEIGHT_RE = re.compile(r'<meta property="og:image:height" content="([^"]*)">')
OG_DESCRIPTION_RE = re.compile(r'<meta property="og:description" content="([^"]*)">')
TWITTER_CARD_RE = re.compile(r'<meta name="twitter:card" content="([^"]*)">')
TWITTER_IMAGE_RE = re.compile(r'<meta name="twitter:image" content="([^"]*)">')


def config() -> dict:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))


def extra() -> dict:
    return config()["extra"]


def png_size(path: Path) -> tuple[int, int]:
    """(width, height) of a PNG read from its IHDR chunk (pure stdlib)."""
    with path.open("rb") as fh:
        header = fh.read(24)
    assert header[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    assert header[12:16] == b"IHDR", f"{path.name}: first chunk must be IHDR"
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def _zola_build(site_dir: Path) -> None:
    """Run ``zola build`` in ``site_dir`` using the project's toolchain.

    Prefers a ``zola`` on PATH (as in CI, where it is installed to
    /usr/local/bin); otherwise falls back to the repo's nix shell
    (``nix-shell --run 'cd <site_dir> && zola build'`` from the repo root).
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
    """A throwaway copy of ``iplayed_ssg`` with one game generated through the
    project's own ``completions_to_markdown`` pipeline, built with ``zola
    build``. Returns the site directory; the built pages are under
    ``<site>/public/``."""
    site_dir = tmp_path_factory.mktemp("head_meta_site") / "iplayed_ssg"
    shutil.copytree(SSG_DIR, site_dir)

    # Hermetic content: only the checked-in section files plus the game
    # generated below (generated game markdown is gitignored in the real site).
    games_dir = site_dir / "content" / "games"
    for stale in games_dir.glob("*.md"):
        if stale.name != "_index.md":
            stale.unlink()
    shutil.rmtree(site_dir / "public", ignore_errors=True)
    shutil.rmtree(site_dir / "static" / "processed_images", ignore_errors=True)

    game = BaseIGDBGame(
        _id=1,
        slug="head-meta-game",
        name="Head Meta Game",
        game_type=0,
        url="https://www.igdb.com/games/head-meta-game",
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

    _zola_build(site_dir)
    return site_dir


def assert_head_meta(html: str, page_name: str) -> dict:
    """Assert one rendered page carries the full <head> meta contract and
    return the extracted values for cross-checks."""
    icon = ICON_RE.search(html)
    assert icon, f"{page_name}: every page must render <link rel=\"icon\">"
    assert 'href="' in icon.group(0), f"{page_name}: <link rel=\"icon\"> must have an href"

    apple = APPLE_TOUCH_ICON_RE.search(html)
    assert apple, f"{page_name}: every page must render <link rel=\"apple-touch-icon\">"

    desc = DESCRIPTION_RE.search(html)
    assert desc and desc.group(1).strip(), (
        f"{page_name}: every page must render a non-empty <meta name=\"description\">"
    )

    og_image = OG_IMAGE_RE.search(html)
    assert og_image and og_image.group(1), f"{page_name}: every page must render og:image"
    og_desc = OG_DESCRIPTION_RE.search(html)
    assert og_desc and og_desc.group(1).strip(), f"{page_name}: every page must render og:description"

    card = TWITTER_CARD_RE.search(html)
    assert card and card.group(1) == "summary_large_image", (
        f"{page_name}: twitter:card must be summary_large_image, got {card and card.group(1)!r}"
    )
    tw_image = TWITTER_IMAGE_RE.search(html)
    assert tw_image and tw_image.group(1), f"{page_name}: twitter:card needs a twitter:image"
    assert tw_image.group(1) == og_image.group(1), (
        f"{page_name}: twitter:image must point at the same image as og:image"
    )

    width = OG_IMAGE_WIDTH_RE.search(html)
    height = OG_IMAGE_HEIGHT_RE.search(html)
    assert width and height, f"{page_name}: og:image must carry og:image:width/height"
    return {
        "icon": icon.group(0),
        "description": desc.group(1),
        "og_image": og_image.group(1),
        "og_width": width.group(1),
        "og_height": height.group(1),
        "og_description": og_desc.group(1),
        "twitter_image": tw_image.group(1),
    }


def assert_image_url_resolves(url: str, public_dir: Path, page_name: str) -> None:
    """An og:image/twitter:image URL must be absolute on the canonical host and
    point at a file that was actually generated (link previews need a
    fetchable image)."""
    parsed = urlparse(url)
    assert parsed.scheme == "https" and parsed.netloc == CANONICAL_HOST, (
        f"{page_name}: og:image must be an absolute URL on the canonical host "
        f"{CANONICAL_BASE_URL}, got {url!r}"
    )
    target = public_dir / parsed.path.lstrip("/")
    assert target.is_file(), (
        f"{page_name}: og:image {url!r} does not resolve to a generated file "
        f"({target.relative_to(public_dir.parent)} missing) — link previews would show no image"
    )


class TestFaviconConfig:
    """config.toml must point extra.favicon at a real image in static/."""

    def test_extra_declares_a_favicon_image(self):
        favicon = extra().get("favicon")
        assert favicon, (
            'config.toml [extra] must set favicon = "<image>" so base.html renders '
            '<link rel="icon"> instead of relying on the browser favicon.ico fallback'
        )
        assert Path(favicon).suffix.lower() in IMAGE_SUFFIXES, (
            f"favicon must be an image file, got {favicon!r}"
        )

    def test_favicon_file_exists_in_static(self):
        favicon = extra()["favicon"]
        path = STATIC_DIR / favicon
        assert path.is_file(), f"extra.favicon {favicon!r} must exist at iplayed_ssg/static/{favicon}"
        assert path.stat().st_size > 0, f"{path} must not be empty"

    def test_base_html_renders_icon_from_config_favicon(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        assert "<link rel=\"icon\"" in text, "base.html must render <link rel=\"icon\">"
        assert 'rel="apple-touch-icon"' in text, "base.html must render the apple-touch-icon link"
        # The icon href must go through the self-relative asset macro, keyed on
        # config.extra.favicon, so it tracks the configured file.
        assert re.search(
            r'<link rel="icon"[^>]*href="\{\{\s*assets::asset_url\(path=config\.extra\.favicon\)',
            text,
        ), "the <link rel=\"icon\"> href must be assets::asset_url(path=config.extra.favicon)"
        assert "config.extra.favicon" in text, "the favicon block must be keyed on config.extra.favicon"


class TestSocialImageConfig:
    """config.toml must declare a default social_media_image for og/twitter."""

    def test_extra_declares_default_social_media_image(self):
        smi = extra().get("social_media_image")
        assert isinstance(smi, dict), "config.toml [extra.social_media_image] must be a table"
        assert smi.get("path"), "extra.social_media_image must set a path"
        assert Path(smi["path"]).suffix.lower() in IMAGE_SUFFIXES, (
            f"social_media_image.path must be an image, got {smi['path']!r}"
        )
        assert smi.get("alt_text", "").strip(), "social_media_image must set alt_text for og:image:alt"

    def test_default_social_image_exists_in_static(self):
        path = STATIC_DIR / extra()["social_media_image"]["path"]
        assert path.is_file(), f"social_media_image.path must exist at iplayed_ssg/static/{path.name}"

    def test_default_social_image_is_link_preview_sized(self):
        """summary_large_image cards are rendered at 1200x675; the source must
        already be at least that size so resize_image(op=\"fit\") keeps it."""
        path = STATIC_DIR / extra()["social_media_image"]["path"]
        if path.suffix.lower() == ".png":
            width, height = png_size(path)
            assert (width, height) == (1200, 675), (
                f"the default og:image source must be 1200x675, got {width}x{height} ({path.name})"
            )

    def test_base_html_falls_back_to_config_social_image(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        assert "config.extra.social_media_image" in text, (
            "base.html must fall back to config.extra.social_media_image when the page/section "
            "sets no extra.social_media_image, so every page gets og:image + twitter:card"
        )

    def test_base_html_emits_og_and_twitter_tags(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        for needle in (
            '<meta property="og:image"',
            '<meta property="og:image:width"',
            '<meta property="og:image:height"',
            '<meta property="og:description"',
            '<meta name="twitter:card" content="summary_large_image">',
            '<meta name="twitter:image"',
        ):
            assert needle in text, f"base.html must render {needle!r}"


class TestHomeDescription:
    """The home page must render a meta description like every subpage."""

    def test_index_template_falls_back_to_config_description(self):
        text = INDEX_HTML.read_text(encoding="utf-8")
        block = re.search(r"\{%-?\s*block description\s*-?%\}(.*?)\{%-?\s*endblock", text, re.DOTALL)
        assert block, "index.html must override the description block"
        assert "elif config.description" in block.group(1), (
            "index.html's description block must fall back to config.description (the home "
            "tagline) so the home page renders <meta name=\"description\">"
        )

    def test_every_description_block_override_has_a_source(self):
        """Any template overriding the description block must still render a
        description from page/section/config, so no page can end up without one."""
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            block = re.search(r"\{%-?\s*block description\s*-?%\}(.*?)\{%-?\s*endblock", text, re.DOTALL)
            if not block:
                continue  # inherits base.html's block, which falls back to config.description
            assert re.search(r"(page|section|config)\.description", block.group(1)), (
                f"{template.name}: the description block must render page/section/config .description"
            )

    def test_home_tagline_is_the_meta_description(self):
        """The home meta description must be the tagline rendered on the page."""
        home_body = (SSG_DIR / "content" / "_index.md").read_text(encoding="utf-8").split("+++")[2]
        assert config()["description"] in home_body, (
            "config.description must be the tagline rendered on the home page"
        )


class TestRegeneratedSite:
    """A freshly built site must render the full <head> meta on every page."""

    def _html_files(self, built_site: Path) -> list[Path]:
        files = sorted((built_site / "public").rglob("*.html"))
        assert files, "zola build must generate HTML pages under public/"
        return files

    def test_every_page_has_icon_and_description_meta(self, built_site):
        for path in self._html_files(built_site):
            assert_head_meta(path.read_text(encoding="utf-8"), str(path.relative_to(built_site / "public")))

    def test_og_and_twitter_images_are_absolute_on_canonical_host_and_resolve(self, built_site):
        public = built_site / "public"
        for path in self._html_files(built_site):
            name = str(path.relative_to(public))
            meta = assert_head_meta(path.read_text(encoding="utf-8"), name)
            assert_image_url_resolves(meta["og_image"], public, name)
            assert_image_url_resolves(meta["twitter_image"], public, name)
            assert meta["og_width"] == "1200" and meta["og_height"] == "675", (
                f"{name}: og:image must be 1200x675 for summary_large_image, got "
                f"{meta['og_width']}x{meta['og_height']}"
            )

    def test_home_page_description_is_the_tagline(self, built_site):
        home = built_site / "public" / "index.html"
        assert home.is_file(), "zola build must generate public/index.html"
        meta = assert_head_meta(home.read_text(encoding="utf-8"), "index.html")
        assert meta["description"] == config()["description"], (
            "the home page meta description must be the tagline (config.description)"
        )

    def test_builtin_pages_are_covered(self, built_site):
        public = built_site / "public"
        for expected in ("index.html", "games/index.html", "games/head-meta-game/index.html", "404.html"):
            assert (public / expected).is_file(), f"zola build must generate public/{expected}"

    def test_favicon_and_og_image_are_copied_into_public(self, built_site):
        public = built_site / "public"
        favicon = extra()["favicon"]
        assert (public / favicon).is_file(), f"public/{favicon} must be generated (the icon must load)"
        og_path = extra()["social_media_image"]["path"]
        assert (public / og_path).is_file(), f"public/{og_path} must be generated (the og:image source)"


class TestBuiltOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), the
    same contract applies to it. Skipped when public/ does not exist (it is
    gitignored and only produced by a local build)."""

    def _html_files(self) -> list[Path]:
        if not PUBLIC_DIR.is_dir():
            return []
        return sorted(PUBLIC_DIR.rglob("*.html"))

    def test_every_built_page_has_icon_and_description_meta(self):
        files = self._html_files()
        if not files:
            return
        assert files, "public/ exists but contains no HTML pages"
        for path in files:
            assert_head_meta(path.read_text(encoding="utf-8"), str(path.relative_to(PUBLIC_DIR)))

    def test_built_og_twitter_images_resolve(self):
        files = self._html_files()
        if not files:
            return
        for path in files:
            name = str(path.relative_to(PUBLIC_DIR))
            meta = assert_head_meta(path.read_text(encoding="utf-8"), name)
            assert_image_url_resolves(meta["og_image"], PUBLIC_DIR, name)
            assert_image_url_resolves(meta["twitter_image"], PUBLIC_DIR, name)

    def test_built_home_page_description_is_the_tagline(self):
        index = PUBLIC_DIR / "index.html"
        if not index.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but index.html is missing"
            return
        meta = assert_head_meta(index.read_text(encoding="utf-8"), "index.html")
        assert meta["description"] == config()["description"]
