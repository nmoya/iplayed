"""Contract tests for the mobile accessibility of the nav menu popover.

At viewports <= 684px the nav collapses into a "Menu" button that toggles the
``#nav-menu`` popover via the Popover API (``popovertarget="nav-menu"``).
The Popover API does not maintain ARIA state on its own, so the contract
locked here:

- ``templates/partials/menu.html`` renders the button with
  ``popovertarget="nav-menu"``, ``aria-controls="nav-menu"`` and an initial
  ``aria-expanded="false"``, and the popover element carries
  ``id="nav-menu"`` + ``popover``,
- ``static/js/auto-close-popover-on-resize.js`` (loaded on every page through
  ``templates/base.html`` because ``config.toml`` sets
  ``close_responsive_menu_on_resize = true``) keeps the button's
  ``aria-expanded`` in sync with the popover's ``toggle`` (show/hide) events,
- ``sass/css/_menu.scss`` gives ``.main-menu-dropdown-button`` a
  ``min-height: 44px`` touch target and ``sass/css/_post.scss`` does the same
  for the ``.games-search__chip`` rating filter buttons, each inside a media
  query covering mobile (``max-width: 684px``) and coarse-pointer (touch)
  viewports,
- when ``iplayed_ssg/public`` exists (after a local ``zola build``), the
  generated pages expose the ARIA attributes and the compiled stylesheet
  carries the 44px rules. Skipped when public/ does not exist (it is
  gitignored and only produced by a local build).

Pure stdlib (``re``, ``tomllib``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_mobile_a11y.py
"""

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
MENU_PARTIAL = SSG_DIR / "templates" / "partials" / "menu.html"
BASE_TEMPLATE = SSG_DIR / "templates" / "base.html"
CONFIG_TOML = SSG_DIR / "config.toml"
POPOVER_JS = SSG_DIR / "static" / "js" / "auto-close-popover-on-resize.js"
MENU_SCSS = SSG_DIR / "sass" / "css" / "_menu.scss"
POST_SCSS = SSG_DIR / "sass" / "css" / "_post.scss"
PUBLIC_DIR = SSG_DIR / "public"

BUTTON_TAG_RE = re.compile(r"<button\b[^>]*>", re.IGNORECASE)
UL_TAG_RE = re.compile(r"<ul\b[^>]*>", re.IGNORECASE)

# The scss nests the button under `.main-menu` as `&-dropdown-button`.
MENU_BUTTON_SELECTOR_RE = r"&-dropdown-button\s*\{"
CHIP_SELECTOR_RE = r"\.games-search__chip\b[^{]*\{"

TOUCH_TARGET = 44
MOBILE_OR_COARSE_RE = re.compile(r"max-width:\s*684px|pointer:\s*coarse")


def _strip_scss_comments(text: str) -> str:
    """Drop // line comments so prose in comments cannot trip the checks."""
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def _rule_block(text: str, selector_re: str, source: Path) -> str:
    """The brace-matched block of the first rule matching ``selector_re``."""
    match = re.search(selector_re, text)
    assert match, f"{source.name} must define a rule matching /{selector_re}/"
    start = text.find("{", match.end() - 1)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise AssertionError(f"{source.name}: unbalanced braces in the {selector_re} block")


def _assert_touch_target(block: str, source: Path) -> None:
    """The block must set min-height 44px under a mobile/coarse-pointer media query."""
    media_queries = re.findall(r"@media([^{]*)", block)
    assert media_queries, f"{source.name}: the rule must sit inside a @media block"
    assert any(MOBILE_OR_COARSE_RE.search(q) for q in media_queries), (
        f"{source.name}: the @media queries must cover mobile or coarse-pointer viewports, "
        f"got {media_queries!r}"
    )
    assert re.search(rf"min-height:\s*{TOUCH_TARGET}px", block), (
        f"{source.name}: the rule must set min-height: {TOUCH_TARGET}px as a touch target"
    )


class TestMenuButtonAria:
    def test_button_carries_popovertarget_aria_controls_and_initial_aria_expanded(self):
        text = MENU_PARTIAL.read_text(encoding="utf-8")
        buttons = [tag for tag in BUTTON_TAG_RE.findall(text) if "popovertarget" in tag]
        assert len(buttons) == 1, f"menu.html must render exactly one popovertarget button, got {buttons!r}"
        tag = buttons[0]
        assert 'popovertarget="nav-menu"' in tag, f"the button must target the nav popover, got {tag!r}"
        assert 'aria-controls="nav-menu"' in tag, f"the button must have aria-controls=\"nav-menu\", got {tag!r}"
        assert 'aria-expanded="false"' in tag, (
            f"the button must start collapsed with aria-expanded=\"false\", got {tag!r}"
        )

    def test_popover_element_has_matching_id(self):
        text = MENU_PARTIAL.read_text(encoding="utf-8")
        uls = [tag for tag in UL_TAG_RE.findall(text) if "popover" in tag]
        assert len(uls) == 1, f"menu.html must render exactly one popover <ul>, got {uls!r}"
        assert 'id="nav-menu"' in uls[0], (
            f"the popover must have id=\"nav-menu\" to match aria-controls, got {uls[0]!r}"
        )


class TestPopoverAriaSyncScript:
    def test_script_is_loaded_on_every_page(self):
        config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
        assert config["extra"]["close_responsive_menu_on_resize"] is True, (
            "config.toml must keep close_responsive_menu_on_resize = true so the popover "
            "script (which also syncs aria-expanded) loads on every page"
        )
        base = BASE_TEMPLATE.read_text(encoding="utf-8")
        assert "js/auto-close-popover-on-resize.js" in base, (
            "base.html must load js/auto-close-popover-on-resize.js"
        )

    def test_script_syncs_aria_expanded_on_popover_toggle(self):
        js = POPOVER_JS.read_text(encoding="utf-8")
        assert re.search(r"querySelector\(\s*[\"']\[popovertarget\][\"']\s*\)", js), (
            "the script must look up the [popovertarget] button"
        )
        assert re.search(r"addEventListener\(\s*[\"']toggle[\"']", js), (
            "the script must listen for the popover's toggle (show/hide) events"
        )
        assert "aria-expanded" in js, "the script must write the aria-expanded attribute"
        assert "newState" in js, "the script must read the toggle event's newState (open/closed)"


class TestTouchTargetSass:
    def test_menu_button_has_44px_touch_target(self):
        scss = _strip_scss_comments(MENU_SCSS.read_text(encoding="utf-8"))
        block = _rule_block(scss, MENU_BUTTON_SELECTOR_RE, MENU_SCSS)
        _assert_touch_target(block, MENU_SCSS)

    def test_rating_chips_have_44px_touch_target(self):
        scss = _strip_scss_comments(POST_SCSS.read_text(encoding="utf-8"))
        block = _rule_block(scss, CHIP_SELECTOR_RE, POST_SCSS)
        _assert_touch_target(block, POST_SCSS)


class TestBuiltOutput:
    """When ``iplayed_ssg/public`` exists (after a local ``zola build``), the
    generated pages and compiled stylesheet must carry the ARIA attributes and
    the 44px touch-target rules. Skipped when public/ does not exist (it is
    gitignored and only produced by a local build)."""

    def test_generated_pages_expose_menu_button_aria_state(self):
        if not PUBLIC_DIR.is_dir():
            return
        files = sorted(PUBLIC_DIR.rglob("*.html"))
        assert files, "public/ exists but contains no HTML pages"
        for page in files:
            text = page.read_text(encoding="utf-8")
            buttons = [tag for tag in BUTTON_TAG_RE.findall(text) if "popovertarget" in tag]
            assert len(buttons) == 1, f"{page.relative_to(PUBLIC_DIR)}: expected one popovertarget button"
            tag = buttons[0]
            assert 'aria-controls="nav-menu"' in tag and 'aria-expanded="false"' in tag, (
                f"{page.relative_to(PUBLIC_DIR)}: menu button must expose aria-controls/aria-expanded, got {tag!r}"
            )

    def test_compiled_stylesheet_has_44px_touch_targets(self):
        if not PUBLIC_DIR.is_dir():
            return
        css_files = sorted(PUBLIC_DIR.rglob("*.css"))
        assert css_files, "public/ exists but contains no compiled stylesheet"
        for selector in (r"\.main-menu-dropdown-button", r"\.games-search__chip"):
            # Only stylesheets that define the selector carry its touch-target rule.
            defining = [css for css in css_files if re.search(selector, css.read_text(encoding="utf-8"))]
            assert defining, f"no compiled stylesheet under public/ defines {selector}"
            for css in defining:
                text = css.read_text(encoding="utf-8")
                assert re.search(r"@media[^{]*pointer:\s*coarse", text), (
                    f"{css.relative_to(PUBLIC_DIR)}: compiled CSS must keep a coarse-pointer media query"
                )
                assert re.search(rf"{selector}\s*\{{[^}}]*min-height:\s*{TOUCH_TARGET}px", text), (
                    f"{css.relative_to(PUBLIC_DIR)}: {selector} must compile to a min-height: {TOUCH_TARGET}px rule"
                )
