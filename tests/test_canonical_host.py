"""Contract tests for the single canonical host of the ``iplayed_ssg`` site.

The site is reachable on two hosts — ``https://iplayed.nikolasmoya.com`` (the
subdomain pinned by the repo-root ``CNAME`` and ``iplayed_ssg/static/CNAME``)
and the apex path ``https://nikolasmoya.com/iplayed/`` — but only the subdomain
is canonical. These tests lock that decision in place:

- ``base_url`` in ``iplayed_ssg/config.toml`` is exactly the canonical subdomain
  origin, and its host matches both ``CNAME`` files,
- the nav ``main_menu`` entries in ``config.toml`` are relative paths, so the
  rendered menu links follow ``base_url`` instead of hardcoding a host,
- no template or content file hardcodes either host (they must build URLs from
  ``config.base_url`` / ``get_url()`` / ``permalink`` so they track the
  canonical host automatically),
- when ``iplayed_ssg/public`` exists (after ``zola build``), the generated
  ``robots.txt`` ``Sitemap:`` line, every ``sitemap.xml`` ``<loc>``, and every
  ``canonical`` / ``og:url`` link in the built HTML use the canonical host, and
  no generated file references the non-canonical apex host
  ``https://nikolasmoya.com``.

Pure stdlib (``tomllib``, ``re``, ``pathlib``, ``urllib``). Run from the repo
root::

    uv run pytest tests/test_canonical_host.py
"""

import re
import tomllib
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
TEMPLATES_DIR = SSG_DIR / "templates"
CONTENT_DIR = SSG_DIR / "content"
STATIC_DIR = SSG_DIR / "static"
PUBLIC_DIR = SSG_DIR / "public"
ROOT_CNAME = REPO_ROOT / "CNAME"
STATIC_CNAME = STATIC_DIR / "CNAME"

CANONICAL_HOST = "iplayed.nikolasmoya.com"
CANONICAL_BASE_URL = f"https://{CANONICAL_HOST}"
# The non-canonical host: the apex domain must never be a link target in the
# generated site. Matched with the scheme so the canonical subdomain (whose
# netloc merely contains "nikolasmoya.com") is not caught by this marker.
APEX_URL = "https://nikolasmoya.com"

ABSOLUTE_URL_RE = re.compile(r"https://[A-Za-z0-9.-]+")


def config() -> dict:
    return tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))


def base_url() -> str:
    return config()["base_url"]


class TestCanonicalBaseUrl:
    """config.toml must declare the canonical subdomain as base_url."""

    def test_base_url_is_the_canonical_subdomain_origin(self):
        assert base_url() == CANONICAL_BASE_URL, (
            f"base_url must be exactly {CANONICAL_BASE_URL!r} (the canonical host), got {base_url()!r}"
        )

    def test_base_url_is_https_without_trailing_slash_or_path(self):
        parsed = urlparse(base_url())
        assert parsed.scheme == "https", f"base_url must use https, got {parsed.scheme!r}"
        assert parsed.netloc == CANONICAL_HOST, f"base_url host must be {CANONICAL_HOST!r}, got {parsed.netloc!r}"
        assert parsed.path in ("", "/"), f"base_url must be a bare origin (the site is served at the subdomain root), got path {parsed.path!r}"
        assert not base_url().endswith("/"), "base_url must not end with a trailing slash"

    def test_base_url_host_matches_repo_root_cname(self):
        cname = ROOT_CNAME.read_text(encoding="utf-8").strip()
        assert cname == CANONICAL_HOST, f"repo-root CNAME must pin the canonical host {CANONICAL_HOST!r}, got {cname!r}"
        assert urlparse(base_url()).netloc == cname, "base_url host and CNAME host must agree"

    def test_base_url_host_matches_static_cname(self):
        """iplayed_ssg/static/CNAME is what GitHub Pages reads from gh-pages."""
        cname = STATIC_CNAME.read_text(encoding="utf-8").strip()
        assert cname == CANONICAL_HOST, f"iplayed_ssg/static/CNAME must pin {CANONICAL_HOST!r}, got {cname!r}"
        assert urlparse(base_url()).netloc == cname, "base_url host and static CNAME host must agree"


class TestNavMenuStaysRelative:
    """The nav menu must use relative paths so menu.html renders links on
    whatever host base_url declares (the canonical subdomain)."""

    def test_main_menu_entries_are_relative_paths(self):
        menu = config()["extra"]["main_menu"]
        assert menu, "config.toml extra.main_menu must not be empty"
        for item in menu:
            url = item["url"]
            assert not url.startswith(("http://", "https://", "//")), (
                f"main_menu entry {item.get('name')!r} must be a relative path, not an absolute URL: {url!r}"
            )
            assert "nikolasmoya.com" not in url, f"main_menu entry {item.get('name')!r} must not hardcode a host: {url!r}"


class TestNoHardcodedHosts:
    """Templates and content must build URLs from config.base_url / get_url /
    permalink, never hardcode either host, so the canonical host is the only
    one that can appear in the generated site."""

    def test_templates_do_not_hardcode_any_site_host(self):
        offenders = []
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            if APEX_URL in text or CANONICAL_BASE_URL in text:
                offenders.append(template.name)
        assert not offenders, (
            f"templates must not hardcode {APEX_URL} or {CANONICAL_BASE_URL} "
            f"(use config.base_url / get_url / permalink instead): {offenders}"
        )

    def test_content_files_do_not_hardcode_any_site_host(self):
        offenders = []
        for content in sorted(CONTENT_DIR.rglob("*.md")):
            text = content.read_text(encoding="utf-8")
            if APEX_URL in text or CANONICAL_BASE_URL in text:
                offenders.append(content.name)
        assert not offenders, (
            f"content files must not hardcode {APEX_URL} or {CANONICAL_BASE_URL}: {offenders}"
        )

    def test_menu_and_header_templates_derive_links_from_get_url(self):
        """The nav must render through get_url() so the links follow base_url
        (the canonical host) instead of a fixed URL. header.html wires the nav
        by including the menu and logo partials, which do the get_url() calls."""
        for name in ("partials/menu.html", "partials/logo.html"):
            text = (TEMPLATES_DIR / name).read_text(encoding="utf-8")
            assert "get_url(" in text, f"{name} must build its links with get_url() so they follow base_url"
        header = (TEMPLATES_DIR / "partials/header.html").read_text(encoding="utf-8")
        assert 'include "partials/menu.html"' in header, "header.html must include partials/menu.html for the nav"
        assert 'include "partials/logo.html"' in header, "header.html must include partials/logo.html for the logo link"


class TestBuiltOutput:
    """After ``zola build``, iplayed_ssg/public must contain exactly one host.

    Skipped when public/ does not exist (it is gitignored and only produced by
    a local ``zola build``); the source-level tests above always run.
    """

    def _built_text_files(self) -> list[Path]:
        if not PUBLIC_DIR.is_dir():
            return []
        return sorted(
            p for p in PUBLIC_DIR.rglob("*")
            if p.is_file() and p.suffix in {".html", ".xml", ".txt", ".json"}
        )

    def test_robots_txt_sitemap_line_points_at_canonical_host(self):
        robots = PUBLIC_DIR / "robots.txt"
        if not robots.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but robots.txt is missing"
            return
        sitemap_lines = [l for l in robots.read_text(encoding="utf-8").splitlines() if l.startswith("Sitemap:")]
        assert sitemap_lines, "generated robots.txt must contain a Sitemap: line"
        for line in sitemap_lines:
            assert line == f"Sitemap: {CANONICAL_BASE_URL}/sitemap.xml", (
                f"robots.txt Sitemap line must point at the canonical host, got {line!r}"
            )

    def test_sitemap_locs_all_use_the_canonical_host(self):
        sitemap = PUBLIC_DIR / "sitemap.xml"
        if not sitemap.is_file():
            assert not PUBLIC_DIR.is_dir(), "public/ exists but sitemap.xml is missing"
            return
        locs = re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8"))
        assert locs, "sitemap.xml must contain <loc> entries"
        for loc in locs:
            assert loc.startswith(CANONICAL_BASE_URL + "/"), (
                f"sitemap <loc> must be on the canonical host {CANONICAL_BASE_URL}, got {loc!r}"
            )

    def test_no_built_file_references_the_apex_host(self):
        files = self._built_text_files()
        if not files:
            return
        offenders = [p.name for p in files if APEX_URL in p.read_text(encoding="utf-8")]
        assert not offenders, (
            f"generated files must not reference the non-canonical apex {APEX_URL}: {offenders}"
        )

    def test_built_absolute_urls_use_exactly_one_site_host(self):
        """Every absolute URL in the generated output must be either on the
        canonical host or on an external (non-nikolasmoya) service."""
        files = self._built_text_files()
        if not files:
            return
        bad = []
        for path in files:
            for url in ABSOLUTE_URL_RE.findall(path.read_text(encoding="utf-8")):
                host = urlparse(url).netloc
                if host.endswith("nikolasmoya.com") and host != CANONICAL_HOST:
                    bad.append(f"{path.name}: {url}")
        assert not bad, f"generated URLs must not use a non-canonical nikolasmoya.com host: {bad[:10]}"

    def test_built_canonical_and_og_url_use_the_canonical_host(self):
        html_files = [p for p in self._built_text_files() if p.suffix == ".html"]
        if not html_files:
            return
        checked = 0
        for path in html_files:
            text = path.read_text(encoding="utf-8")
            for attr, pattern in (
                ("canonical", r'<link rel="canonical" href="([^"]+)"'),
                ("og:url", r'<meta property="og:url" content="([^"]+)"'),
            ):
                for value in re.findall(pattern, text):
                    checked += 1
                    assert value.startswith(CANONICAL_BASE_URL + "/") or value == CANONICAL_BASE_URL, (
                        f"{path.name}: <{attr}> must be on the canonical host, got {value!r}"
                    )
        assert checked > 0, "expected at least one canonical/og:url link in the built HTML"
