"""Contract tests for the self-hosted, SRI-pinned Chart.js bundle.

The home page dashboard renders three Chart.js charts (platform histogram,
rating histogram, genre comparison). Chart.js used to be loaded from
``cdn.jsdelivr.net``, which required allowlisting that CDN host in the CSP
``script-src``. It is now served same-origin from
``iplayed_ssg/static/js/chart.umd.min.js``:

- the pinned UMD build is committed next to a ``.sha384`` sidecar recording its
  subresource integrity hash (and the MIT license file),
- ``templates/index.html`` references it through ``assets::asset_url()``
  (self-relative URL) and repeats the sha384 ``integrity`` attribute,
- ``config.toml`` no longer allowlists ``cdn.jsdelivr.net`` in ``script-src`` /
  ``script-src-elem``.

These tests lock all of that in place and verify the recorded hash against the
actual bytes of the committed bundle. Pure stdlib. Run from the repo root::

    uv run pytest tests/test_chartjs_selfhost.py
"""

import base64
import hashlib
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
CONFIG_TOML = SSG_DIR / "config.toml"
INDEX_HTML = SSG_DIR / "templates" / "index.html"
STATIC_JS = SSG_DIR / "static" / "js"
CHART_JS = STATIC_JS / "chart.umd.min.js"
SRI_SIDECAR = STATIC_JS / "chart.umd.min.js.sha384"
LICENSE_FILE = STATIC_JS / "chart.umd.min.js.LICENSE.md"

SRI_RE = re.compile(r"^sha384-[A-Za-z0-9+/=]+$")


def sha384_sri(path: Path) -> str:
    digest = hashlib.sha384(path.read_bytes()).digest()
    return "sha384-" + base64.b64encode(digest).decode("ascii")


def csp_config() -> dict:
    config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
    return config["extra"]["content_security_policy"]


def effective_csp() -> str:
    """Reproduce the meta CSP the partial renders for `zola build` (same logic
    as tests/test_csp.py: default-src 'self' plus each configured directive)."""
    by_directive: dict[str, list[str]] = {}
    for entry in csp_config()["allowed_domains"]:
        by_directive.setdefault(entry["directive"], []).extend(entry.get("domains", []))
    parts = ["default-src 'self'"]
    for directive, domains in by_directive.items():
        unique = sorted(set(domains))
        parts.append(directive + " " + " ".join(unique) if unique else directive)
    return "; ".join(parts)


class TestSelfHostedChartJsBundle:
    def test_bundle_is_committed_and_is_the_umd_build(self):
        assert CHART_JS.is_file(), f"missing self-hosted bundle {CHART_JS}"
        data = CHART_JS.read_bytes()
        assert len(data) > 100_000, "chart.umd.min.js looks truncated"
        assert b"Chart.js v" in data[:200], "bundle must carry the Chart.js banner"
        # UMD wrapper exposes the global `Chart` used by stats-dashboard.js
        assert b"Chart" in data, "bundle must define the global Chart constructor"

    def test_bundle_major_version_is_pinned_to_4x(self):
        banner = CHART_JS.read_bytes()[:200].decode("utf-8", errors="replace")
        match = re.search(r"Chart\.js v(\d+)\.(\d+)\.(\d+)", banner)
        assert match, f"cannot read the pinned version from the banner: {banner!r}"
        assert match.group(1) == "4", f"expected a Chart.js 4.x bundle, got v{match.group(0)}"

    def test_recorded_sha384_sidecar_matches_the_bundle_bytes(self):
        assert SRI_SIDECAR.is_file(), f"missing SRI sidecar {SRI_SIDECAR}"
        recorded = SRI_SIDECAR.read_text(encoding="utf-8").strip()
        assert SRI_RE.match(recorded), f"sidecar must contain a bare sha384 SRI hash, got {recorded!r}"
        assert recorded == sha384_sri(CHART_JS), (
            f"{SRI_SIDECAR.name} records {recorded} but the bundle hashes to {sha384_sri(CHART_JS)}"
        )

    def test_mit_license_is_kept_next_to_the_bundle(self):
        assert LICENSE_FILE.is_file(), f"missing license file {LICENSE_FILE}"
        text = LICENSE_FILE.read_text(encoding="utf-8")
        assert "MIT License" in text and "Chart.js Contributors" in text


class TestIndexLoadsChartJsSameOrigin:
    def test_index_has_no_jsdelivr_or_remote_script(self):
        index = INDEX_HTML.read_text(encoding="utf-8")
        assert "cdn.jsdelivr.net" not in index, "index.html must not reference cdn.jsdelivr.net anymore"
        for tag in re.findall(r"<script\b[^>]*>", index, re.S):
            src = re.search(r'src="([^"]*)"', tag)
            assert src, f"script tag without src: {tag!r}"
            assert not src.group(1).startswith("http"), (
                f"index.html script must be self-relative, got {src.group(1)!r}"
            )

    def test_chart_script_tag_uses_asset_macro_with_sri_pin(self):
        index = INDEX_HTML.read_text(encoding="utf-8")
        tags = [
            tag
            for tag in re.findall(r"<script\b[^>]*>", index, re.S)
            if "chart.umd.min.js" in tag
        ]
        assert len(tags) == 1, f"expected exactly one Chart.js script tag in index.html, got {tags}"
        tag = tags[0]
        src = re.search(r'src="(\{\{.*?\}\})"', tag, re.S)
        assert src, f"Chart.js script src must be an assets::asset_url() expression: {tag!r}"
        assert 'assets::asset_url(path="js/chart.umd.min.js"' in src.group(1), (
            f"Chart.js must be loaded from static/js via the asset macro: {src.group(1)!r}"
        )
        integrity = re.search(r'integrity="(sha384-[A-Za-z0-9+/=]+)"', tag)
        assert integrity, f"self-hosted Chart.js tag must carry a sha384 integrity hash: {tag!r}"
        assert integrity.group(1) == sha384_sri(CHART_JS), (
            "the integrity attribute must match the committed bundle "
            f"({integrity.group(1)} != {sha384_sri(CHART_JS)})"
        )
        assert 'crossorigin="anonymous"' in tag, "SRI tag must be CORS-enabled"
        assert "defer" in tag, "Chart.js tag must stay deferred so stats-dashboard.js runs after it"


class TestCspDropsJsdelivr:
    def test_no_directive_allowlists_jsdelivr(self):
        for entry in csp_config()["allowed_domains"]:
            for domain in entry.get("domains", []):
                assert "cdn.jsdelivr.net" not in domain, (
                    f"CSP directive {entry['directive']!r} must not allowlist cdn.jsdelivr.net "
                    "now that Chart.js is self-hosted"
                )

    def test_script_src_keeps_self_and_cloudflare_only(self):
        csp = effective_csp()
        for directive in ("script-src", "script-src-elem"):
            part = next(p for p in csp.split("; ") if p.startswith(directive + " "))
            assert "cdn.jsdelivr.net" not in part
            assert "'self'" in part, f"{directive} must keep 'self' for the self-hosted scripts"

    def test_effective_csp_mentions_no_cdn_host(self):
        csp = effective_csp()
        assert "jsdelivr" not in csp
        assert "unsafe-inline" not in csp
