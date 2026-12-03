"""Contract tests for the hardened meta Content-Security-Policy of ``iplayed_ssg``.

The site delivers its CSP through
``iplayed_ssg/templates/partials/content_security_policy.html``, whose directives
come from ``[extra.content_security_policy]`` in ``iplayed_ssg/config.toml``.

These tests lock the hardening in place:

- no ``'unsafe-inline'`` anywhere in the policy (in particular not in
  ``style-src-attr``), and no apex-domain (``https://nikolasmoya.com``) allowlist,
- ``base-uri 'self'``, ``form-action 'self'`` and ``upgrade-insecure-requests`` are
  present,
- the ``img-src`` entries for IGDB and GitHub user content are kept,
- every font/stylesheet/script asset reference in the templates is self-relative
  (served from the site's own origin) instead of absolute ``https://nikolasmoya.com``
  URLs,
- no inline ``style=""`` attributes remain in the templates (dynamic widths use
  ``--<percent>`` modifier classes defined in the Sass),
- Chart.js is self-hosted from ``static/js/chart.umd.min.js`` (sha384 SRI pin
  recorded in ``static/js/chart.umd.min.js.sha384``), so no CDN host such as
  cdn.jsdelivr.net is allowlisted in script-src; see tests/test_chartjs_selfhost.py.

Pure stdlib (``tomllib``, ``re``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_csp.py
"""

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
TEMPLATES_DIR = SSG_DIR / "templates"
SASS_DIR = SSG_DIR / "sass"
CSP_PARTIAL = TEMPLATES_DIR / "partials" / "content_security_policy.html"
ASSETS_MACRO = TEMPLATES_DIR / "macros" / "assets.html"
BASE_HTML = TEMPLATES_DIR / "base.html"
INDEX_HTML = TEMPLATES_DIR / "index.html"
APEX_DOMAIN = "nikolasmoya.com"

# Templates whose <link>/<script>/<img> subresource references must be self-relative.
ASSET_TEMPLATES = [
    BASE_HTML,
    INDEX_HTML,
    TEMPLATES_DIR / "taxonomy_list.html",
    TEMPLATES_DIR / "partials" / "games_list.html",
]


def csp_config() -> dict:
    config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
    return config["extra"]["content_security_policy"]


def effective_csp() -> str:
    """Reproduce the meta CSP the partial renders for `zola build`.

    Mirrors templates/partials/content_security_policy.html: start from
    ``default-src 'self'``, then append every configured directive with its
    de-duplicated domain list (directives without domains, such as
    ``upgrade-insecure-requests``, are emitted bare).
    """
    allowed = csp_config()["allowed_domains"]
    by_directive: dict[str, list[str]] = {}
    for entry in allowed:
        by_directive.setdefault(entry["directive"], []).extend(entry.get("domains", []))
    parts = ["default-src 'self'"]
    for directive, domains in by_directive.items():
        unique = sorted(set(domains))
        parts.append(directive + " " + " ".join(unique) if unique else directive)
    return "; ".join(parts)


class TestCspConfig:
    def test_no_unsafe_inline_in_any_directive(self):
        for entry in csp_config()["allowed_domains"]:
            for domain in entry.get("domains", []):
                assert "unsafe-inline" not in domain, (
                    f"CSP directive {entry['directive']!r} must not allow 'unsafe-inline', got {domain!r}"
                )

    def test_no_apex_domain_allowlist(self):
        for entry in csp_config()["allowed_domains"]:
            for domain in entry.get("domains", []):
                assert APEX_DOMAIN not in domain, (
                    f"CSP directive {entry['directive']!r} must not allowlist the apex domain, got {domain!r}"
                )

    def test_hardening_directives_present(self):
        csp = effective_csp()
        assert "base-uri 'self'" in csp, "CSP must contain base-uri 'self'"
        assert "form-action 'self'" in csp, "CSP must contain form-action 'self'"
        assert re.search(r"(^|; )upgrade-insecure-requests(;|$)", csp), (
            "CSP must contain the value-less upgrade-insecure-requests directive"
        )

    def test_default_src_self_and_img_src_entries_kept(self):
        csp = effective_csp()
        assert csp.startswith("default-src 'self'")
        img_src = next(p for p in csp.split("; ") if p.startswith("img-src "))
        assert "https://images.igdb.com" in img_src, "img-src must keep IGDB covers"
        assert "https://*.githubusercontent.com" in img_src, "img-src must keep GitHub user content"

    def test_effective_csp_is_fully_hardened(self):
        csp = effective_csp()
        assert "unsafe-inline" not in csp
        assert APEX_DOMAIN not in csp
        # style-src / style-src-elem must not carry extra hosts beyond 'self'
        for directive in ("style-src", "style-src-elem"):
            part = next(p for p in csp.split("; ") if p.startswith(directive + " "))
            assert part == f"{directive} 'self'", f"{directive} must be exactly 'self', got {part!r}"


class TestCspPartial:
    def test_partial_never_adds_unsafe_inline(self):
        text = CSP_PARTIAL.read_text(encoding="utf-8")
        assert "unsafe-inline" not in text, (
            "content_security_policy.html must not add 'unsafe-inline' (e.g. for syntax highlighting)"
        )
        assert "style-src-attr" not in text, "the partial must not emit a style-src-attr directive"

    def test_partial_keeps_default_src_self(self):
        text = CSP_PARTIAL.read_text(encoding="utf-8")
        assert '"default-src \'self\'"' in text

    def test_partial_supports_value_less_directives(self):
        """Directives configured without domains (upgrade-insecure-requests) must
        still be emitted instead of being dropped by the empty-domains guard."""
        text = CSP_PARTIAL.read_text(encoding="utf-8")
        assert re.search(r"csp_content\s*~\s*\"; \"\s*~\s*directive\s*-", text), (
            "the partial must append the bare directive name when it has no domains"
        )


class TestSelfRelativeAssets:
    def test_asset_macro_strips_base_url(self):
        text = ASSETS_MACRO.read_text(encoding="utf-8")
        assert "config.base_url" in text
        assert "replace(" in text, "the asset macro must strip config.base_url from get_url() output"

    def test_no_template_hardcodes_the_apex_domain(self):
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            assert APEX_DOMAIN not in text, f"{template.name} must not hardcode {APEX_DOMAIN} URLs"

    def test_link_and_script_subresources_use_the_asset_macro(self):
        """Every <link href>/<script src> in the asset templates must go through
        assets::asset_url() so it renders as a root-relative (same-origin) URL."""
        tag_re = re.compile(r"<(link|script)\b[^>]*>", re.S)
        attr_re = re.compile(r'(?:href|src)="(\{\{.*?\}\})"', re.S)
        checked = 0
        for path in ASSET_TEMPLATES:
            text = path.read_text(encoding="utf-8")
            for tag in tag_re.finditer(text):
                for attr in attr_re.finditer(tag.group(0)):
                    expr = attr.group(1)
                    if "assets::asset_url(" in expr:
                        checked += 1
                    elif "get_url(" in expr:
                        checked += 1
                        assert "assets::asset_url(" in expr, (
                            f"{path.name}: subresource {tag.group(0)[:80]!r} must use assets::asset_url() "
                            "so it is self-relative, not an absolute base_url URL"
                        )
        assert checked > 0, "expected to find get_url()-based subresource references to check"


class TestNoInlineStyles:
    def test_no_inline_style_attributes_in_templates(self):
        offenders = []
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            if re.search(r"\sstyle\s*=\s*\"", text):
                offenders.append(template.name)
        assert not offenders, f"templates still contain inline style= attributes: {offenders}"

    def test_rating_widths_use_modifier_classes(self):
        game = (TEMPLATES_DIR / "game.html").read_text(encoding="utf-8")
        listing = (TEMPLATES_DIR / "partials" / "games_list.html").read_text(encoding="utf-8")
        assert "terminal-rating__fill--{{" in game, "game.html must size the rating fill via a --<pct> class"
        assert "game-entry__badge-scale__fill--{{" in listing, (
            "games_list.html must size the badge scale fill via a --<pct> class"
        )

    def test_sass_defines_the_width_modifier_classes(self):
        post_scss = (SASS_DIR / "css" / "_post.scss").read_text(encoding="utf-8")
        # one @for loop per fill element, generating .<fill>--<pct> { width: <pct>% }
        loops = re.findall(r"&--#\{\$p\}\s*\{\s*width:\s*\$p\s*\*\s*1%;", post_scss)
        assert len(loops) >= 2, (
            "_post.scss must generate width modifier classes for both "
            "terminal-rating__fill and game-entry__badge-scale__fill"
        )

    def test_fontface_urls_are_stylesheet_relative(self):
        fonts_scss = (SASS_DIR / "css" / "_fonts.scss").read_text(encoding="utf-8")
        urls = re.findall(r"url\(([^)]*)\)", fonts_scss)
        assert urls, "_fonts.scss must reference the woff2 files"
        for url in urls:
            assert not url.strip("'\"").startswith("/"), (
                f"@font-face src must be relative to the stylesheet (../fonts/...), got {url}"
            )
            assert "fonts/" in url


class TestCdnScriptIntegrity:
    def test_jsdelivr_allowed_only_with_sri_pinned_script(self):
        """cdn.jsdelivr.net may stay in script-src only because the Chart.js CDN
        variant is pinned with a subresource integrity hash."""
        csp = effective_csp()
        script_src = next(p for p in csp.split("; ") if p.startswith("script-src "))
        index = INDEX_HTML.read_text(encoding="utf-8")
        if "cdn.jsdelivr.net" in script_src:
            scripts = re.findall(r"<script\b[^>]*cdn\.jsdelivr[^>]*>", index, re.S)
            assert scripts, "index.html must load Chart.js from cdn.jsdelivr.net when script-src allows it"
            for tag in scripts:
                assert re.search(r'integrity="sha384-[A-Za-z0-9+/=]+"', tag), (
                    f"CDN script must carry a sha384 integrity hash: {tag!r}"
                )
                assert 'crossorigin="anonymous"' in tag, f"CDN script must be CORS-enabled for SRI: {tag!r}"
                assert "chart.umd.min.js" not in tag, (
                    "chart.umd.min.js on jsDelivr is dynamically generated and cannot be SRI-pinned; "
                    "use the published dist/chart.umd.js file"
                )
        else:
            assert "cdn.jsdelivr.net" not in index, (
                "script-src no longer allows cdn.jsdelivr.net, so index.html must not load Chart.js from it"
            )
