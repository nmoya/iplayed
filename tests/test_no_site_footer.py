"""Contract tests for the removed site footer of ``iplayed_ssg``.

Every page used to render an empty ``<footer class="footer">`` element:
``iplayed_ssg/templates/base.html`` included ``templates/partials/footer.html``
inside that element, and the Sass sources compiled the matching ``.footer`` /
``.socials`` / ``.copyright`` rules via ``sass/css/_footer.scss``.

The contract locked here:

- ``templates/base.html`` renders no ``<footer>`` element and no longer
  includes the footer partial (no ``block footer`` either),
- ``templates/partials/footer.html`` is gone and no template includes it,
- ``config.toml`` no longer enables a footer (``[extra.home] footer`` is not
  ``true``),
- the Sass sources no longer compile footer rules: ``sass/css/_footer.scss``
  is gone, ``sass/css/style.scss`` no longer ``@use``s it, and no ``.scss``
  file under ``sass/`` defines ``.footer`` / ``.socials`` / ``.copyright``,
- when ``iplayed_ssg/public`` exists (after ``zola build``), no generated page
  contains a ``<footer>`` element and the compiled stylesheet carries no
  ``.footer`` selector. Skipped when public/ does not exist (it is gitignored
  and only produced by a local build).

Pure stdlib (``re``, ``tomllib``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_no_site_footer.py
"""

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
TEMPLATES_DIR = SSG_DIR / "templates"
BASE_HTML = TEMPLATES_DIR / "base.html"
FOOTER_PARTIAL = TEMPLATES_DIR / "partials" / "footer.html"
CONFIG_TOML = SSG_DIR / "config.toml"
SASS_DIR = SSG_DIR / "sass"
STYLE_SCSS = SASS_DIR / "css" / "style.scss"
FOOTER_SCSS = SASS_DIR / "css" / "_footer.scss"
PUBLIC_DIR = SSG_DIR / "public"

FOOTER_TAG_RE = re.compile(r"<footer\b", re.IGNORECASE)
FOOTER_SELECTOR_RE = re.compile(r"\.footer(?![-\w])")
FOOTER_CLASS_RE = re.compile(r'class\s*=\s*"[^"]*\bfooter\b[^"]*"')


class TestBaseTemplate:
    def test_base_html_renders_no_footer_element(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        assert not FOOTER_TAG_RE.search(text), "base.html must not render a <footer> element"
        assert "block footer" not in text, "base.html must not define a footer block anymore"

    def test_base_html_does_not_include_the_footer_partial(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        assert "partials/footer.html" not in text, "base.html must not include partials/footer.html"

    def test_footer_partial_is_deleted(self):
        assert not FOOTER_PARTIAL.exists(), (
            "templates/partials/footer.html must be deleted now that nothing includes it"
        )

    def test_no_template_includes_the_footer_partial(self):
        offenders = []
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            if "partials/footer.html" in template.read_text(encoding="utf-8"):
                offenders.append(template.relative_to(SSG_DIR))
        assert not offenders, f"templates still include the deleted footer partial: {offenders}"

    def test_no_template_renders_the_site_footer_class(self):
        offenders = []
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            if FOOTER_TAG_RE.search(text) and FOOTER_CLASS_RE.search(text):
                offenders.append(template.relative_to(SSG_DIR))
        assert not offenders, f"templates still render <footer class=\"...footer...\">: {offenders}"


class TestConfig:
    def test_home_footer_option_is_not_enabled(self):
        config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
        home_footer = config.get("extra", {}).get("home", {}).get("footer")
        assert home_footer is not True, f"[extra.home] footer must not be enabled, got {home_footer!r}"


class TestSassSources:
    def test_footer_scss_is_deleted(self):
        assert not FOOTER_SCSS.exists(), "sass/css/_footer.scss must be deleted"

    def test_style_scss_does_not_use_footer(self):
        text = STYLE_SCSS.read_text(encoding="utf-8")
        assert not re.search(r"@use\s+['\"]footer['\"]", text), "style.scss must not @use 'footer'"

    def test_no_sass_file_defines_footer_rules(self):
        selectors = (FOOTER_SELECTOR_RE, re.compile(r"\.socials\b"), re.compile(r"\.copyright\b"))
        offenders = []
        for scss in sorted(SASS_DIR.rglob("*.scss")):
            text = scss.read_text(encoding="utf-8")
            if any(sel.search(text) for sel in selectors):
                offenders.append(scss.relative_to(SSG_DIR))
        assert not offenders, f"sass files still define footer-related rules: {offenders}"


class TestBuiltOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), the
    generated pages and compiled stylesheet must carry no footer. Skipped when
    public/ does not exist (it is gitignored and only produced by a local
    build)."""

    def test_no_footer_element_in_any_generated_page(self):
        if not PUBLIC_DIR.is_dir():
            return
        files = sorted(PUBLIC_DIR.rglob("*.html"))
        assert files, "public/ exists but contains no HTML pages"
        offenders = [
            f.relative_to(PUBLIC_DIR)
            for f in files
            if FOOTER_TAG_RE.search(f.read_text(encoding="utf-8"))
        ]
        assert not offenders, f"generated pages still render a <footer> element: {offenders}"

    def test_compiled_stylesheet_has_no_footer_rules(self):
        if not PUBLIC_DIR.is_dir():
            return
        css_files = sorted(PUBLIC_DIR.rglob("*.css"))
        assert css_files, "public/ exists but contains no compiled stylesheet"
        offenders = [
            f.relative_to(PUBLIC_DIR)
            for f in css_files
            if FOOTER_SELECTOR_RE.search(f.read_text(encoding="utf-8"))
        ]
        assert not offenders, f"compiled stylesheets still carry .footer rules: {offenders}"
