"""Contract tests for percent-encoded ``<loc>`` URLs in the generated ``sitemap.xml``.

The sitemap XML spec (sitemaps.org protocol, RFC 3986) requires every ``<loc>``
to be a valid, fully percent-encoded URL: a raw space is not allowed, so an
entry like ``<loc>https://iplayed.nikolasmoya.com/flags/all achievements
unlocked/</loc>`` can be rejected or misparsed by crawlers. Taxonomy terms
such as the ``flags`` term "all achievements unlocked" keep their spaces in
the generated page path (``slugify = "safe"``), so the sitemap template must
encode them (``all%20achievements%20unlocked``); the encoded URL still serves
the same page (``public/flags/all achievements unlocked/index.html``).

These tests lock that contract in place:

- ``iplayed_ssg/templates/sitemap.xml`` must override Zola's built-in sitemap
  template and percent-encode the path of every ``sitemap_entry.permalink``
  (Tera's ``urlencode`` filter) before rendering ``<loc>``,
- a regenerated site (markdown generated from a completion with the
  "all achievements unlocked" flag, then ``zola build`` in a throwaway copy of
  ``iplayed_ssg``) must produce a ``sitemap.xml`` that parses as valid XML and
  whose ``<loc>`` values contain only URL-legal characters (no raw spaces or
  other characters that must be percent-encoded),
- the flags page must appear as
  ``https://iplayed.nikolasmoya.com/flags/all%20achievements%20unlocked/`` and
  every ``<loc>``, once percent-decoded, must resolve to a page that was
  actually generated in ``public/`` (the encoded URLs are reachable),
- when ``iplayed_ssg/public`` exists (after a local ``zola build``), its
  ``sitemap.xml`` must satisfy the same rules.

Pure stdlib (``tomllib``, ``re``, ``shutil``, ``subprocess``,
``urllib.parse``, ``xml.etree``) plus the project's own
``completions_to_markdown`` generator. Run from the repo root::

    uv run pytest tests/test_sitemap_encoding.py
"""

import json
import re
import shutil
import subprocess
import tomllib
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

import completions_to_markdown as ctm
from data_schema import BaseIGDBGame, BaseIGDBNamedEntity, BaseIGDBReference, DataEntry, PersonalCompletion

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
SITEMAP_TEMPLATE = SSG_DIR / "templates" / "sitemap.xml"
PUBLIC_DIR = SSG_DIR / "public"

SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"

# Characters a fully percent-encoded URL may contain: RFC 3986 unreserved
# (ALPHA / DIGIT / "-" / "." / "_" / "~"), reserved gen-delims (":" / "/" /
# "?" / "#" / "[" / "]" / "@") and sub-delims ("!" / "$" / "&" / "'" / "(" /
# ")" / "*" / "+" / "," / ";" / "="), plus "%" introducing a percent-escape.
# Anything else (e.g. a raw space) must have been percent-encoded.
URL_LEGAL_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~:/?#[]@!$&'()*+,;=%"
)


def base_url() -> str:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))["base_url"]


def parse_sitemap(path: Path) -> list[str]:
    """Parse a sitemap.xml as XML and return its <loc> values.

    Raises (AssertionError) if the file is not well-formed XML, is not a
    sitemap <urlset>, or contains no <url> entries.
    """
    raw = path.read_text(encoding="utf-8")
    assert raw.startswith("<?xml"), "sitemap.xml must start with the XML declaration"
    root = ET.fromstring(raw)  # raises ParseError if not well-formed XML
    assert root.tag == f"{{{SITEMAP_NS}}}urlset", (
        f"sitemap root element must be a urlset in the {SITEMAP_NS} namespace, got {root.tag!r}"
    )
    locs = []
    for url in root.findall(f"{{{SITEMAP_NS}}}url"):
        loc_el = url.find(f"{{{SITEMAP_NS}}}loc")
        assert loc_el is not None and loc_el.text, "every <url> must contain a non-empty <loc>"
        locs.append(loc_el.text)
    assert locs, "sitemap.xml must contain at least one <url><loc> entry"
    return locs


def assert_locs_percent_encoded(locs: list[str], base: str) -> None:
    """Every <loc> must be a URL-legal, fully percent-encoded absolute URL on
    the canonical host, ending with a trailing slash."""
    for loc in locs:
        assert set(loc) <= URL_LEGAL_CHARS, (
            f"<loc> contains characters that must be percent-encoded (e.g. raw spaces): {loc!r}"
        )
        assert not any(ch.isspace() for ch in loc), f"<loc> contains raw whitespace: {loc!r}"
        assert loc.startswith(base + "/"), f"<loc> must be on the canonical host {base}: {loc!r}"
        assert loc.endswith("/"), f"<loc> must end with a trailing slash: {loc!r}"


def assert_locs_resolve_to_built_pages(locs: list[str], public_dir: Path) -> None:
    """Percent-decoding each <loc> path must yield a page that was actually
    generated under public/ — the encoded URLs are the reachable ones."""
    for loc in locs:
        path = urllib.parse.unquote(urllib.parse.urlparse(loc).path)
        target = public_dir / path.lstrip("/") / "index.html"
        assert target.is_file(), (
            f"<loc> {loc!r} decodes to {path!r} but public/{path.lstrip('/')}/index.html "
            "was not generated"
        )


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
def built_site(tmp_path_factory):
    """A throwaway copy of ``iplayed_ssg`` with one flagged game generated
    through the project's own ``completions_to_markdown`` pipeline, built with
    ``zola build``. Returns the site directory; the sitemap is at
    ``<site>/public/sitemap.xml``."""
    site_dir = tmp_path_factory.mktemp("sitemap_site") / "iplayed_ssg"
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

    _zola_build(site_dir)
    return site_dir


class TestSitemapTemplateSource:
    """The custom sitemap template must percent-encode every <loc>."""

    def test_custom_sitemap_template_overrides_zola_builtin(self):
        assert SITEMAP_TEMPLATE.is_file(), (
            "iplayed_ssg/templates/sitemap.xml must exist to override Zola's built-in "
            "sitemap template (which emits permalinks verbatim)"
        )

    def test_loc_is_built_from_urlencode_of_the_permalink_path(self):
        text = SITEMAP_TEMPLATE.read_text(encoding="utf-8")
        # Ignore Tera comments ({#- ... -#}) so only real template code is checked.
        code = re.sub(r"\{#-.*?-#\}", "", text, flags=re.DOTALL)
        loc_lines = [line for line in code.splitlines() if "<loc>" in line]
        assert loc_lines, "the sitemap template must render a <loc> element"
        code_lines = code.splitlines()
        assert any(
            "sitemap_entry.permalink" in line and "urlencode" in line for line in code_lines
        ), (
            "the <loc> value must be built by percent-encoding sitemap_entry.permalink with "
            "the urlencode filter (raw spaces are invalid in sitemap URLs); template:\n" + code
        )


class TestRegeneratedSitemap:
    """A freshly built site must emit a valid, fully percent-encoded sitemap."""

    def test_sitemap_is_valid_xml_urlset(self, built_site):
        sitemap = built_site / "public" / "sitemap.xml"
        assert sitemap.is_file(), "zola build must generate public/sitemap.xml"
        parse_sitemap(sitemap)  # raises if not well-formed XML / not a urlset

    def test_all_locs_are_percent_encoded(self, built_site):
        locs = parse_sitemap(built_site / "public" / "sitemap.xml")
        assert_locs_percent_encoded(locs, base_url())

    def test_flags_term_loc_uses_percent_encoded_spaces(self, built_site):
        locs = parse_sitemap(built_site / "public" / "sitemap.xml")
        expected = f"{base_url()}/flags/all%20achievements%20unlocked/"
        assert expected in locs, (
            f"the 'all achievements unlocked' flags page must be listed as {expected!r}; "
            f"got {[loc for loc in locs if '/flags/' in loc]}"
        )
        raw_space_loc = f"{base_url()}/flags/all achievements unlocked/"
        assert raw_space_loc not in locs, "the sitemap must not contain a <loc> with a raw space"

    def test_every_loc_resolves_to_a_generated_page(self, built_site):
        locs = parse_sitemap(built_site / "public" / "sitemap.xml")
        assert_locs_resolve_to_built_pages(locs, built_site / "public")

    def test_encoded_flags_url_serves_the_generated_flag_page(self, built_site):
        public = built_site / "public"
        loc = f"{base_url()}/flags/all%20achievements%20unlocked/"
        decoded_path = urllib.parse.unquote(urllib.parse.urlparse(loc).path)
        assert (public / decoded_path.lstrip("/") / "index.html").is_file(), (
            f"the encoded URL {loc!r} must serve public/{decoded_path.lstrip('/')}/index.html"
        )

    def test_locs_cover_sections_taxonomies_and_pages(self, built_site):
        locs = parse_sitemap(built_site / "public" / "sitemap.xml")
        for expected in (
            f"{base_url()}/",
            f"{base_url()}/games/",
            f"{base_url()}/games/flagged-game/",
            f"{base_url()}/flags/",
            f"{base_url()}/platforms/pc%20%28microsoft%20windows%29/",
            f"{base_url()}/genres/card%20%26%20board%20game/",
        ):
            assert expected in locs, f"expected sitemap entry {expected!r} missing from {locs}"


class TestBuiltOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), its
    sitemap must satisfy the same contract. Skipped when public/ does not
    exist (it is gitignored and only produced by a local build)."""

    def test_built_sitemap_locs_are_percent_encoded(self):
        sitemap = PUBLIC_DIR / "sitemap.xml"
        if not sitemap.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but sitemap.xml is missing"
            return
        locs = parse_sitemap(sitemap)
        assert_locs_percent_encoded(locs, base_url())
        assert_locs_resolve_to_built_pages(locs, PUBLIC_DIR)
