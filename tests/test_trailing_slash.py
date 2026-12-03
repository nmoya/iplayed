"""Contract tests for canonical trailing-slash URLs in the ``iplayed_ssg`` site.

Every page is emitted as ``<path>/index.html``, so the canonical URL of a page
always ends with ``/`` (``/games/``, ``/games/factorio/``, ``/`` for the home
page). The non-slash variants are duplicate URLs, so:

- every ``get_url(...)`` call in ``iplayed_ssg/templates/`` that targets a page
  (a string-literal path without a file extension) must pass
  ``trailing_slash=true`` — otherwise Zola emits the non-slash URL,
- the nav ``main_menu`` entries in ``config.toml`` must set
  ``trailing_slash = true``, and ``partials/menu.html`` must default to it,
- no template may link to the bare ``config.base_url`` (which has no trailing
  slash); home links must go through ``get_url(path="", trailing_slash=true)``,
- ``templates/base.html`` must keep rendering ``<link rel="canonical">`` from
  ``current_url``,
- when ``iplayed_ssg/public`` exists (after ``zola build``), no generated
  ``href``/``src``/``content`` URL on the site's own host (absolute or
  root-relative) may point at a page without the trailing slash, and every
  canonical, ``og:url``, ``sitemap.xml`` ``<loc>``, and search-index permalink
  must end with ``/``.

Pure stdlib (``tomllib``, ``re``, ``json``, ``pathlib``). Run from the repo
root::

    uv run pytest tests/test_trailing_slash.py
"""

import json
import re
import tomllib
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
TEMPLATES_DIR = SSG_DIR / "templates"
PUBLIC_DIR = SSG_DIR / "public"

CANONICAL_HOST = "iplayed.nikolasmoya.com"
CANONICAL_BASE_URL = f"https://{CANONICAL_HOST}"

# A get_url(...) call with a string-literal path argument, e.g.
# get_url(path='games', trailing_slash=true) or get_url(path="/", lang=lang).
GET_URL_CALL_RE = re.compile(r"get_url\(([^)]*)\)")
PATH_LITERAL_RE = re.compile(r"""path\s*=\s*(?:"([^"]*)"|'([^']*)')""")

# File extensions: URLs pointing at static assets / feeds are files, not
# directory-style pages, so they legitimately have no trailing slash.
FILE_EXT_RE = re.compile(
    r"\.(css|js|mjs|json|xml|txt|png|jpe?g|gif|webp|svg|ico|woff2?|map)(\?[^\"']*)?$",
    re.IGNORECASE,
)


def config() -> dict:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))


def base_url() -> str:
    return config()["base_url"]


def template_files() -> list[Path]:
    return sorted(TEMPLATES_DIR.rglob("*.html"))


def string_literal_get_url_calls() -> list[tuple[Path, str, str]]:
    """All get_url() calls in templates whose path is a string literal.

    Returns (template, call_arguments, path_literal) triples. Calls with a
    variable path (``path=feed``, ``path=item.url``, ...) are skipped here and
    covered by the dedicated menu/asset macro tests.
    """
    calls = []
    for template in template_files():
        text = template.read_text(encoding="utf-8")
        for args in GET_URL_CALL_RE.findall(text):
            match = PATH_LITERAL_RE.search(args)
            if match:
                path_literal = match.group(1) if match.group(1) is not None else match.group(2)
                calls.append((template, args, path_literal))
    return calls


class TestNavMenuUsesTrailingSlash:
    """config.toml main_menu entries must opt into the canonical slash form."""

    def test_every_internal_menu_entry_sets_trailing_slash_true(self):
        menu = config()["extra"]["main_menu"]
        assert menu, "config.toml extra.main_menu must not be empty"
        for item in menu:
            url = item["url"]
            if url.startswith(("http://", "https://", "//")):
                continue  # external links have no slash form
            assert item.get("trailing_slash") is True, (
                f"main_menu entry {item.get('name')!r} ({url!r}) must set "
                "trailing_slash = true so the nav link uses the canonical URL"
            )

    def test_menu_partial_defaults_to_trailing_slash(self):
        """partials/menu.html must pass trailing_slash to get_url() and default
        it to true, so a menu entry without an explicit opt-out still gets the
        canonical slash URL."""
        text = (TEMPLATES_DIR / "partials" / "menu.html").read_text(encoding="utf-8")
        assert "get_url(path=item.url, trailing_slash=trailing_slash)" in text, (
            "menu.html must forward trailing_slash to get_url() for internal entries"
        )
        assert "default(value=true)" in text, (
            "menu.html must default trailing_slash to true (the canonical form)"
        )


class TestTemplatesEmitOnlySlashLinks:
    """No get_url() call for a page path may omit trailing_slash=true."""

    def test_page_path_get_url_calls_use_trailing_slash(self):
        offenders = []
        for template, args, path_literal in string_literal_get_url_calls():
            if FILE_EXT_RE.search(path_literal.split("#")[0]):
                continue  # static asset or feed file, not a page
            if "trailing_slash=true" not in args:
                offenders.append(f"{template.relative_to(SSG_DIR)}: get_url({args})")
        assert not offenders, (
            "get_url() calls that target a page (path without a file extension) "
            "must pass trailing_slash=true so they emit the canonical slash URL: "
            f"{offenders}"
        )

    def test_no_template_links_to_the_bare_base_url(self):
        """config.base_url has no trailing slash, so it must never be used
        directly as a link target."""
        offenders = []
        for template in template_files():
            text = template.read_text(encoding="utf-8")
            if re.search(r"""(?:href|src)\s*=\s*"\{\{\s*config\.base_url""", text):
                offenders.append(template.relative_to(SSG_DIR))
        assert not offenders, (
            f"templates must not link to the bare config.base_url (no trailing slash); "
            f"use get_url(path=\"\", trailing_slash=true) instead: {offenders}"
        )

    def test_home_links_use_the_slash_form(self):
        for name in ("partials/logo.html", "404.html"):
            text = (TEMPLATES_DIR / name).read_text(encoding="utf-8")
            assert "get_url(path=\"\", trailing_slash=true" in text or "get_url(path='', trailing_slash=true" in text, (
                f"{name} must link home via get_url(path=\"\", trailing_slash=true) "
                "so the emitted URL is the canonical root with a trailing slash"
            )

    def test_base_html_renders_canonical_from_current_url(self):
        text = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8")
        assert '<link rel="canonical" href="{{ current_url | safe }}">' in text, (
            "base.html must render <link rel=\"canonical\"> from current_url, which "
            "is the page's slash-terminated permalink"
        )

    def test_index_dashboard_games_base_url_uses_slash(self):
        """templates/index.html feeds data-games-base-url to stats-dashboard.js,
        which appends '<slug>/' to build game links."""
        text = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
        match = re.search(r"get_url\(path=['\"]games['\"]\s*,\s*trailing_slash=true\)", text)
        assert match, (
            "index.html must render data-games-base-url with "
            "get_url(path='games', trailing_slash=true) so the dashboard builds "
            "slash-terminated game permalinks"
        )


class TestBuiltOutput:
    """After ``zola build``, iplayed_ssg/public must contain no non-slash page URL.

    Skipped when public/ does not exist (it is gitignored and only produced by
    a local ``zola build``); the source-level tests above always run.
    """

    def _html_files(self) -> list[Path]:
        if not PUBLIC_DIR.is_dir():
            return []
        return sorted(PUBLIC_DIR.rglob("*.html"))

    def _site_page_urls(self, text: str) -> list[str]:
        """URLs in the built HTML that point at the site's own pages (absolute
        on the canonical host or root-relative), excluding anchors, external
        URLs, and file assets."""
        urls = []
        for value in re.findall(r'(?:href|src|content)="([^"]+)"', text):
            url = value.replace("&#x2F;", "/")
            if url.startswith(("#", "data:", "mailto:", "javascript:")):
                continue
            parsed = urlparse(url)
            if parsed.scheme and parsed.netloc != CANONICAL_HOST:
                continue  # external link
            if parsed.scheme == "http" and parsed.netloc == "":
                continue
            path = parsed.path or url.split("#")[0]
            if not (url.startswith(CANONICAL_BASE_URL) or url.startswith("/")):
                continue
            if FILE_EXT_RE.search(path.split("#")[0]):
                continue  # static asset / feed file
            urls.append(url)
        return urls

    def test_no_built_internal_link_lacks_trailing_slash(self):
        files = self._html_files()
        if not files:
            return
        bad = []
        for path in files:
            for url in self._site_page_urls(path.read_text(encoding="utf-8")):
                if not url.endswith("/"):
                    bad.append(f"{path.relative_to(PUBLIC_DIR)}: {url}")
        assert not bad, (
            "no internal link in the built site may point at a non-trailing-slash "
            f"URL (canonical form is the slash variant): {bad[:10]}"
        )

    def test_built_canonical_and_og_url_end_with_slash(self):
        files = self._html_files()
        if not files:
            return
        checked = 0
        bad = []
        for path in files:
            text = path.read_text(encoding="utf-8")
            values = re.findall(r'<link rel="canonical" href="([^"]+)"', text)
            values += re.findall(r'og:url" content="([^"]+)"', text)
            for value in values:
                checked += 1
                if not value.endswith("/"):
                    bad.append(f"{path.relative_to(PUBLIC_DIR)}: {value}")
        assert checked > 0, "expected at least one canonical/og:url in the built HTML"
        assert not bad, f"canonical and og:url must end with a trailing slash: {bad[:10]}"

    def test_sitemap_locs_end_with_slash(self):
        sitemap = PUBLIC_DIR / "sitemap.xml"
        if not sitemap.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but sitemap.xml is missing"
            return
        locs = re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8"))
        assert locs, "sitemap.xml must contain <loc> entries"
        bad = [loc for loc in locs if not loc.endswith("/")]
        assert not bad, f"every sitemap <loc> must end with a trailing slash: {bad[:10]}"

    def test_search_index_permalinks_end_with_slash(self):
        index_files = sorted(PUBLIC_DIR.glob("search_index*.json")) if PUBLIC_DIR.is_dir() else []
        if not index_files:
            return
        bad = []
        total = 0
        for index_file in index_files:
            data = json.loads(index_file.read_text(encoding="utf-8"))
            docs = data.get("documentStore", {}).get("docs", {})
            for doc_id in (doc.get("id", "") for doc in docs.values()):
                total += 1
                if not doc_id.endswith("/"):
                    bad.append(f"{index_file.name}: {doc_id}")
        assert total > 0, "search index must contain documents"
        assert not bad, f"every search-index permalink must end with a trailing slash: {bad[:10]}"

    def test_games_base_url_attribute_ends_with_slash(self):
        index = PUBLIC_DIR / "index.html"
        if not index.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but index.html is missing"
            return
        values = re.findall(r'data-games-base-url="([^"]*)"', index.read_text(encoding="utf-8"))
        assert values, "index.html must render the data-games-base-url attribute"
        for value in values:
            assert value.endswith("/"), (
                f"data-games-base-url must end with a trailing slash (the dashboard "
                f"appends '<slug>/' to it), got {value!r}"
            )
