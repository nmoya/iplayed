"""Contract tests for the frame-busting (clickjacking) protection of ``iplayed_ssg``.

GitHub Pages sends no ``X-Frame-Options`` response header, and a ``<meta>``
Content-Security-Policy cannot express ``frame-ancestors``, so the site relies on
``iplayed_ssg/static/js/frame-bust.js`` — referenced from
``iplayed_ssg/templates/base.html`` — to break any page out of a cross-origin
``<iframe>``.

These tests lock that wiring in place:

 - the script exists, is plain external JS (no inline script in the templates),
   and contains the ``window.top !== window.self`` guard plus the
   ``window.top.location.replace(...)`` breakout,
 - ``base.html`` loads it through ``assets::asset_url()`` like every other
   subresource (so the rendered src is self-relative and satisfies the
   ``script-src 'self'`` CSP), and no ``<script>`` tag in ``base.html`` is
   inline (the tightened CSP has no ``'unsafe-inline'``).

Pure stdlib (``re``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_frame_busting.py
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
BASE_HTML = SSG_DIR / "templates" / "base.html"
FRAME_BUST_JS = SSG_DIR / "static" / "js" / "frame-bust.js"


class TestFrameBustScript:
    def test_script_exists(self):
        assert FRAME_BUST_JS.is_file(), f"missing frame-busting script: {FRAME_BUST_JS}"

    def test_script_busts_out_of_a_frame(self):
        src = FRAME_BUST_JS.read_text(encoding="utf-8")
        assert "window.top !== window.self" in src, (
            "frame-bust.js must compare window.top with window.self to detect framing"
        )
        assert re.search(r"window\.top\.location\.replace\(\s*window\.self\.location\.href\s*\)", src), (
            "frame-bust.js must replace the top-level location with the framed page's own URL"
        )

    def test_script_is_a_single_guard_without_inline_handlers(self):
        src = FRAME_BUST_JS.read_text(encoding="utf-8")
        # No event-handler attributes or inline HTML: the file must stay a plain
        # external script so it satisfies script-src 'self'.
        assert "onload" not in src and "onclick" not in src


class TestBaseHtmlWiring:
    def test_base_html_loads_frame_bust_via_asset_macro(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        scripts = re.findall(r"<script\b[^>]*>", text, re.S)
        frame_bust = [
            tag for tag in scripts
            if "js/frame-bust.js" in tag and "assets::asset_url(" in tag
        ]
        assert frame_bust, (
            "base.html must reference js/frame-bust.js through assets::asset_url() "
            "so the rendered src is self-relative (satisfies script-src 'self')"
        )

    def test_base_html_has_no_inline_scripts(self):
        """The tightened CSP has no 'unsafe-inline' in script-src, so every
        <script> tag in base.html must carry a src (inline JS would be blocked)."""
        text = BASE_HTML.read_text(encoding="utf-8")
        # Strip HTML comments first so commented-out tags are not counted.
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        inline = [
            tag for tag in re.findall(r"<script\b[^>]*>", text, re.S)
            if not re.search(r"\bsrc\s*=", tag)
        ]
        assert not inline, f"base.html must not contain inline <script> tags: {inline}"

    def test_every_script_src_is_self_relative_via_asset_macro(self):
        text = BASE_HTML.read_text(encoding="utf-8")
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        for tag in re.findall(r"<script\b[^>]*>", text, re.S):
            m = re.search(r'src="(\{\{.*?\}\})"', tag, re.S)
            assert m, f"script tag must use a template expression for src: {tag!r}"
            assert "assets::asset_url(" in m.group(1), (
                f"script src must go through assets::asset_url(): {tag!r}"
            )

    def test_referenced_script_file_exists(self):
        """Every js/*.js path referenced from base.html must exist in static/js."""
        text = BASE_HTML.read_text(encoding="utf-8")
        for path in re.findall(r'assets::asset_url\(\s*path="(js/[^"]+)"', text):
            assert (SSG_DIR / "static" / path).is_file(), (
                f"base.html references {path} but static/{path} does not exist"
            )
