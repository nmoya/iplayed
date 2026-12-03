"""WCAG AA contrast contract tests for the ``iplayed_ssg`` sass sources.

The Completions-per-Month heatmap cells (``.stats-heatmap__cell``) paint
``var(--accent-color)`` at a per-cell alpha over the ``.stats-card``
backdrop, and the active games-search chip
(``.games-search__chip.is-active``) paints the accent at 22% over the page
background. Both used ``var(--background-color)`` as text color, which
measures well below the WCAG AA minimum of 4.5:1.

These tests keep the sass rules and the selectable palettes
(``sass/colors/_palettes.scss``) honest:

- the active chip's declared text color must reach >= 4.5:1 against its
  declared background in **every** palette, and
- the heatmap cell rules must offer a foreground variant that reaches
  >= 4.5:1 at **every** alpha level (8%..100%) in **every** palette, which
  is what ``static/js/stats-dashboard.js`` picks per cell via
  ``data-heat-fg``.

Pure stdlib. Run from the repo root::

    uv run pytest tests/test_sass_contrast.py
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
PALETTES_SCSS = SSG_DIR / "sass" / "colors" / "_palettes.scss"
POST_SCSS = SSG_DIR / "sass" / "css" / "_post.scss"
STATS_SCSS = SSG_DIR / "sass" / "css" / "_stats.scss"
STATS_JS = SSG_DIR / "static" / "js" / "stats-dashboard.js"

WCAG_AA = 4.5

NAMED_COLORS = {
    "whitesmoke": (245, 245, 245),
    "white": (255, 255, 255),
    "black": (0, 0, 0),
}


def parse_color(value: str) -> tuple[int, int, int]:
    """Parse the color literals used by the palettes (hex, rgb(), named)."""
    value = value.strip()
    if value.startswith("#"):
        hexpart = value[1:]
        if len(hexpart) == 3:
            hexpart = "".join(c * 2 for c in hexpart)
        n = int(hexpart, 16)
        return ((n >> 16) & 255, (n >> 8) & 255, n & 255)
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", value)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return NAMED_COLORS[value.lower()]


def parse_palettes() -> dict[str, dict[str, tuple[int, int, int]]]:
    """Read the palette map out of sass/colors/_palettes.scss."""
    src = PALETTES_SCSS.read_text(encoding="utf-8")
    palettes: dict[str, dict[str, tuple[int, int, int]]] = {}
    for m in re.finditer(r'"([\w-]+)":\s*\((.*?)\),\s*\n', src, re.S):
        name, body = m.group(1), m.group(2)

        def field(key: str) -> str:
            fm = re.search(key + r":\s*(.+?)\s*,?\s*$", body, re.M)
            assert fm is not None, f"palette {name!r} has no {key} token"
            return fm.group(1).strip()

        palettes[name] = {
            "background": parse_color(field("background")),
            "text": parse_color(field("text")),
            "accent": parse_color(field("accent")),
        }
    assert palettes, "no palettes parsed from _palettes.scss"
    return palettes


# --- WCAG 2.x math (https://www.w3.org/TR/WCAG21/#dfn-contrast-ratio) ------


def _channel(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(l1: float, l2: float) -> float:
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def composite_over(top: tuple[int, int, int], bottom: tuple[int, int, int], alpha: float) -> tuple[int, int, int]:
    """sRGB alpha compositing, like the browser painting color-mix(..., transparent)."""
    return tuple(round(top[i] * alpha + bottom[i] * (1 - alpha)) for i in range(3))  # type: ignore[return-value]


def mix_srgb(a: tuple[int, int, int], b: tuple[int, int, int], a_percent: float) -> tuple[int, int, int]:
    """color-mix(in srgb, a P%, b)."""
    return tuple(round(a[i] * a_percent / 100 + b[i] * (100 - a_percent) / 100) for i in range(3))  # type: ignore[return-value]


# --- sass rule extraction ---------------------------------------------------


def chip_active_text_color() -> tuple[int, int, int] | str:
    """Evaluate the `color:` declaration of `.games-search__chip.is-active`.

    Returns either an explicit RGB tuple or the literal ``"text"`` meaning
    ``var(--text-color)``. Raises for anything this test cannot evaluate, so
    a changed rule has to be re-derived here instead of silently passing.
    """
    src = POST_SCSS.read_text(encoding="utf-8")
    chip = re.search(r"\.games-search__chip\s*\{", src)
    assert chip, "no .games-search__chip rule in _post.scss"
    active = re.search(r"&\.is-active\s*\{([^}]*)\}", src[chip.start():])
    assert active, "no &.is-active block in .games-search__chip"
    decl = re.search(r"(?<![\w-])color:\s*([^;]+);", active.group(1))
    assert decl, "no color declaration in .games-search__chip.is-active"
    value = decl.group(1).strip()
    if value == "var(--text-color)":
        return "text"
    m = re.match(
        r"color-mix\(\s*in srgb,\s*var\(--text-color\)\s+([\d.]+)%\s*,\s*(#[0-9a-fA-F]{3,8}|white)\s*\)",
        value,
    )
    assert m, f"unsupported chip color rule: {value!r}"
    other = parse_color(m.group(2))
    return ("mix", float(m.group(1)), other)  # type: ignore[return-value]


def resolve_chip_fg(rule, palette):
    if rule == "text":
        return palette["text"]
    kind, pct, other = rule
    assert kind == "mix"
    return mix_srgb(palette["text"], other, pct)


# .stats-card backdrop: color-mix(in srgb, var(--background-color) 75%, #050505)
CARD_DARKEN = (5, 5, 5)
CARD_MIX = 0.75


def heatmap_backdrop(palette):
    return composite_over(palette["background"], CARD_DARKEN, CARD_MIX)


PALETTES = parse_palettes()


# --- tests ------------------------------------------------------------------


def test_active_chip_reaches_wcag_aa_in_every_palette():
    rule = chip_active_text_color()
    for name, palette in PALETTES.items():
        # chip background: color-mix(in srgb, var(--accent-color) 22%, transparent)
        # painted over the page background
        effective_bg = composite_over(palette["accent"], palette["background"], 0.22)
        fg = resolve_chip_fg(rule, palette)
        ratio = contrast(luminance(effective_bg), luminance(fg))
        assert ratio >= WCAG_AA, f"theme {name!r}: active chip contrast {ratio:.2f}:1 < 4.5:1"


def test_heatmap_cell_rules_pick_foreground_per_cell():
    src = STATS_SCSS.read_text(encoding="utf-8")
    cell = re.search(r"\.stats-heatmap__cell\s*\{([^{}]*)", src)
    assert cell, "no .stats-heatmap__cell rule in _stats.scss"
    # top-level declarations of the cell rule, before any nested block
    head = cell.group(1)
    # default (low-alpha / dark cells): theme text color
    assert re.search(r"(?<![\w-])color:\s*var\(--text-color\)\s*;", head), (
        "cell default color must be var(--text-color)"
    )
    # the old, unreadable dark-on-dark default must be gone
    assert not re.search(r"(?<![\w-])color:\s*var\(--background-color\)\s*;", head), (
        "cell default color must not be var(--background-color)"
    )
    # the variants static/js/stats-dashboard.js selects via data-heat-fg
    assert re.search(r'&\[data-heat-fg="bg"\]\s*\{\s*color:\s*var\(--background-color\)', src), "missing data-heat-fg=bg variant"
    assert re.search(r'&\[data-heat-fg="white"\]\s*\{\s*color:\s*#f{3,6}\b', src, re.I), "missing data-heat-fg=white variant"
    assert re.search(r'&\[data-heat-fg="black"\]\s*\{\s*color:\s*#0{3,6}\b', src, re.I), "missing data-heat-fg=black variant"


def test_heatmap_fg_candidates_reach_wcag_aa_at_every_alpha_in_every_palette():
    # The script prefers a theme color and otherwise falls back to pure
    # white/black (data-heat-fg), so at least one of the four candidates the
    # sass exposes must reach 4.5:1 for every alpha the heatmap can produce.
    js = STATS_JS.read_text(encoding="utf-8")
    assert "dataset.heatFg" in js, "stats-dashboard.js must set data-heat-fg per cell"
    for name, palette in PALETTES.items():
        backdrop = heatmap_backdrop(palette)
        candidates = [palette["text"], palette["background"], (255, 255, 255), (0, 0, 0)]
        for pct in range(8, 101):
            effective_bg = composite_over(palette["accent"], backdrop, pct / 100)
            best = max(contrast(luminance(effective_bg), luminance(c)) for c in candidates)
            assert best >= WCAG_AA, f"theme {name!r} @ {pct}%: best foreground contrast {best:.2f}:1 < 4.5:1"


def test_heatmap_default_foreground_reaches_wcag_aa_on_faintest_cells():
    # Cells start out (and stay, without data-heat-fg) at var(--text-color).
    # Zero-completion months get the faintest background (8% accent), so the
    # default foreground must reach 4.5:1 there in every palette — this is
    # what keeps the old dark-on-dark default from coming back.
    for name, palette in PALETTES.items():
        backdrop = heatmap_backdrop(palette)
        effective_bg = composite_over(palette["accent"], backdrop, 0.08)
        ratio = contrast(luminance(effective_bg), luminance(palette["text"]))
        assert ratio >= WCAG_AA, f"theme {name!r} @ 8%: default text fg contrast {ratio:.2f}:1 < 4.5:1"
