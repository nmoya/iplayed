"""Contract tests for the removed runtime theme switcher of ``iplayed_ssg``.

The site used to ship ``static/js/theme-switcher.js``, which injected a
``.theme-selector`` dropdown into the nav menu, switched a ``data-theme``
attribute on ``<html>`` and persisted the choice in localStorage. Its script
tag in ``templates/base.html`` was commented out, so the switcher was dead
code on a site that is dark-only (``<meta name="color-scheme" content="dark">``).

The switcher was removed (not re-enabled), keeping only the default dark
theme. The contract locked here:

- ``static/js/theme-switcher.js`` and ``tests-js/theme-switcher.test.js`` are
  gone, and no code file under ``iplayed_ssg`` (templates, Sass, static JS,
  config) references the switcher or its ``.theme-selector`` menu anymore,
- ``templates/base.html`` contains no HTML comment at all (no commented-out
  tags) and renders exactly one ``<meta name="color-scheme" content="dark">``,
  plus a ``theme-color`` meta matching the default palette background,
- ``sass/css/_theme-selector.scss`` is gone, ``sass/css/style.scss`` no longer
  ``@use``s it, and no ``.scss`` file under ``sass/`` defines ``.theme-selector``
  rules or a ``[data-theme=...]`` selector,
- ``sass/colors/_palettes.scss`` carries only the default ``current`` palette
  (emitted on ``:root``), and the alternate palette files are deleted,
- no shipped ``static/js/*.js`` script switches themes at runtime (no
  ``data-theme``, ``prefers-color-scheme``, ``localStorage`` or ``theme-color``
  handling),
- when ``iplayed_ssg/public`` exists (after ``zola build``), the generated
  pages reference no theme-switcher script, render the dark ``color-scheme``
  meta, and the compiled stylesheets carry no ``.theme-selector`` or
  ``[data-theme`` rules. Skipped when public/ does not exist (it is gitignored
  and only produced by a local build).

Pure stdlib (``re``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_no_theme_switcher.py
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
TEMPLATES_DIR = SSG_DIR / "templates"
BASE_HTML = TEMPLATES_DIR / "base.html"
SASS_DIR = SSG_DIR / "sass"
STYLE_SCSS = SASS_DIR / "css" / "style.scss"
THEME_SELECTOR_SCSS = SASS_DIR / "css" / "_theme-selector.scss"
PALETTES_SCSS = SASS_DIR / "colors" / "_palettes.scss"
COLORS_DIR = SASS_DIR / "colors"
STATIC_JS_DIR = SSG_DIR / "static" / "js"
TESTS_JS_DIR = SSG_DIR / "tests-js"
PUBLIC_DIR = SSG_DIR / "public"

THEME_SWITCHER_JS = STATIC_JS_DIR / "theme-switcher.js"
THEME_SWITCHER_TEST_JS = TESTS_JS_DIR / "theme-switcher.test.js"

# Code suffixes scanned for leftover switcher references (docs are excluded).
CODE_SUFFIXES = {".html", ".scss", ".js", ".toml", ".css", ".xml", ".json"}
# Directories that are not the site's own sources (pinned submodules, build
# output, installed node modules).
EXCLUDED_DIRS = {"themes", "public", "node_modules"}

SWITCHER_REF_RE = re.compile(r"theme-switcher|theme-selector|theme-trigger|theme-dropdown|theme-option")
DATA_THEME_RE = re.compile(r"data-theme")
RUNTIME_THEMING_RE = re.compile(r"data-theme|prefers-color-scheme|localStorage|theme-color")
THEME_SELECTOR_SELECTOR_RE = re.compile(r"\.theme-(?:selector|trigger|dropdown|option)")
COLOR_SCHEME_META_RE = re.compile(r"<meta\b[^>]*name\s*=\s*[\"']color-scheme[\"'][^>]*>", re.IGNORECASE)
COLOR_SCHEME_CONTENT_RE = re.compile(r"content\s*=\s*[\"']([^\"']*)[\"']")
THEME_COLOR_META_RE = re.compile(r"<meta\b[^>]*name\s*=\s*[\"']theme-color[\"'][^>]*>", re.IGNORECASE)

ALTERNATE_PALETTE_FILES = [
    "_gruvbox-dark.scss",
    "_nord.scss",
    "_one-dark.scss",
    "_solarized-dark.scss",
    "_tokyo-night.scss",
]
ALTERNATE_PALETTE_NAMES = [
    "gruvbox-dark",
    "nord",
    "one-dark",
    "solarized-dark",
    "tokyo-night",
    "oled-abyss",
    "solar-flare",
]


def _site_code_files():
    """Every code file of the site's own sources (submodules/build output excluded)."""
    for path in sorted(SSG_DIR.rglob("*")):
        if not path.is_file() or path.suffix not in CODE_SUFFIXES:
            continue
        if any(part in EXCLUDED_DIRS for part in path.relative_to(SSG_DIR).parts):
            continue
        yield path


def _scss_code(text: str) -> str:
    """Strip // line comments so prose in comments cannot trip the selectors."""
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


class TestThemeSwitcherRemoved:
    def test_theme_switcher_js_is_deleted(self):
        assert not THEME_SWITCHER_JS.exists(), (
            "static/js/theme-switcher.js must be deleted (the switcher was removed, not re-enabled)"
        )

    def test_theme_switcher_js_test_is_deleted(self):
        assert not THEME_SWITCHER_TEST_JS.exists(), (
            "tests-js/theme-switcher.test.js must be deleted together with the script it tested"
        )

    def test_no_code_file_references_the_switcher(self):
        offenders = [
            str(path.relative_to(SSG_DIR))
            for path in _site_code_files()
            if SWITCHER_REF_RE.search(path.read_text(encoding="utf-8"))
        ]
        assert not offenders, f"site code still references the theme switcher: {offenders}"


class TestBaseHtml:
    def test_base_html_has_no_html_comments(self):
        """No commented-out tags (the switcher's script tag used to live here)."""
        text = BASE_HTML.read_text(encoding="utf-8")
        assert "<!--" not in text, "base.html must not contain HTML comments (no commented-out tags)"

    def test_base_html_renders_exactly_one_dark_color_scheme_meta(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        metas = COLOR_SCHEME_META_RE.findall(text)
        assert len(metas) == 1, f"base.html must render exactly one color-scheme meta, got {metas!r}"
        content = COLOR_SCHEME_CONTENT_RE.search(metas[0])
        assert content and content.group(1) == "dark", (
            f"the single remaining theme is dark, so color-scheme must be 'dark', got {metas[0]!r}"
        )

    def test_base_html_theme_color_matches_the_default_palette_background(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        metas = THEME_COLOR_META_RE.findall(text)
        assert len(metas) == 1, f"base.html must render exactly one theme-color meta, got {metas!r}"
        content = COLOR_SCHEME_CONTENT_RE.search(metas[0])
        assert content, f"theme-color meta must carry a content attribute: {metas[0]!r}"
        palettes = PALETTES_SCSS.read_text(encoding="utf-8")
        m = re.search(r"background:\s*(#[0-9a-fA-F]{3,8})\b", palettes)
        assert m, "the default palette in _palettes.scss must define a hex background"
        assert content.group(1).lower() == m.group(1).lower(), (
            f"theme-color meta ({content.group(1)!r}) must match the default palette "
            f"background ({m.group(1)!r})"
        )


class TestSassSources:
    def test_theme_selector_scss_is_deleted(self):
        assert not THEME_SELECTOR_SCSS.exists(), "sass/css/_theme-selector.scss must be deleted"

    def test_style_scss_does_not_use_theme_selector(self):
        text = STYLE_SCSS.read_text(encoding="utf-8")
        assert not re.search(r"@use\s+['\"]theme-selector['\"]", text), (
            "style.scss must not @use 'theme-selector'"
        )

    def test_no_sass_file_defines_theme_selector_rules(self):
        offenders = []
        for scss in sorted(SASS_DIR.rglob("*.scss")):
            if THEME_SELECTOR_SELECTOR_RE.search(_scss_code(scss.read_text(encoding="utf-8"))):
                offenders.append(str(scss.relative_to(SSG_DIR)))
        assert not offenders, f"sass files still define .theme-selector rules: {offenders}"

    def test_no_sass_file_defines_data_theme_selectors(self):
        offenders = []
        for scss in sorted(SASS_DIR.rglob("*.scss")):
            if DATA_THEME_RE.search(_scss_code(scss.read_text(encoding="utf-8"))):
                offenders.append(str(scss.relative_to(SSG_DIR)))
        assert not offenders, f"sass files still define [data-theme=...] selectors: {offenders}"

    def test_palettes_scss_keeps_only_the_default_palette(self):
        text = PALETTES_SCSS.read_text(encoding="utf-8")
        keys = re.findall(r'^\s{4}"([^"]+)":\s*\(', text, re.MULTILINE)
        assert keys == ["current"], f"only the default 'current' palette may remain, got {keys!r}"
        entry = text.split('"current"', 1)[1]
        assert 'selector: ":root"' in entry, "the default palette must be emitted on :root only"
        for name in ALTERNATE_PALETTE_NAMES:
            assert f'"{name}"' not in text, f"alternate palette {name!r} must be removed from _palettes.scss"

    def test_alternate_palette_files_are_deleted(self):
        for name in ALTERNATE_PALETTE_FILES:
            assert not (COLORS_DIR / name).exists(), f"sass/colors/{name} must be deleted"

    def test_no_palette_file_defines_an_alternate_theme(self):
        offenders = []
        for scss in sorted(COLORS_DIR.glob("*.scss")):
            text = scss.read_text(encoding="utf-8")
            if any(name in text for name in ALTERNATE_PALETTE_NAMES):
                offenders.append(scss.name)
        assert not offenders, f"palette files still define alternate themes: {offenders}"


class TestShippedScripts:
    def test_no_script_switches_themes_at_runtime(self):
        scripts = sorted(STATIC_JS_DIR.glob("*.js"))
        assert scripts, "static/js must still ship the site's scripts"
        offenders = [
            script.name
            for script in scripts
            if RUNTIME_THEMING_RE.search(script.read_text(encoding="utf-8"))
        ]
        assert not offenders, (
            f"static/js scripts must not switch themes at runtime "
            f"(data-theme / prefers-color-scheme / localStorage / theme-color): {offenders}"
        )


class TestBuiltOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), the
    generated pages and compiled stylesheet must carry no theme-switcher code.
    Skipped when public/ does not exist (it is gitignored and only produced by
    a local build)."""

    def test_no_generated_page_references_the_theme_switcher(self):
        if not PUBLIC_DIR.is_dir():
            return
        files = sorted(PUBLIC_DIR.rglob("*.html"))
        assert files, "public/ exists but contains no HTML pages"
        offenders = [
            str(f.relative_to(PUBLIC_DIR))
            for f in files
            if SWITCHER_REF_RE.search(f.read_text(encoding="utf-8"))
        ]
        assert not offenders, f"generated pages still reference the theme switcher: {offenders}"

    def test_generated_pages_render_the_dark_color_scheme_meta(self):
        if not PUBLIC_DIR.is_dir():
            return
        home = PUBLIC_DIR / "index.html"
        assert home.is_file(), "zola build must generate public/index.html"
        metas = COLOR_SCHEME_META_RE.findall(home.read_text(encoding="utf-8"))
        assert len(metas) == 1, f"public/index.html must render exactly one color-scheme meta, got {metas!r}"
        content = COLOR_SCHEME_CONTENT_RE.search(metas[0])
        assert content and content.group(1) == "dark", (
            f"generated pages must declare the dark color scheme, got {metas[0]!r}"
        )

    def test_compiled_stylesheets_have_no_theme_switcher_rules(self):
        if not PUBLIC_DIR.is_dir():
            return
        css_files = sorted(PUBLIC_DIR.rglob("*.css"))
        assert css_files, "public/ exists but contains no compiled stylesheet"
        offenders = []
        for css in css_files:
            text = css.read_text(encoding="utf-8")
            if THEME_SELECTOR_SELECTOR_RE.search(text) or DATA_THEME_RE.search(text):
                offenders.append(str(css.relative_to(PUBLIC_DIR)))
        assert not offenders, f"compiled stylesheets still carry theme-switcher rules: {offenders}"
