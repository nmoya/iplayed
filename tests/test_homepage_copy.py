"""Contract tests for the user-visible copy on the home page of ``iplayed_ssg``.

These tests lock the copy pass in place:

- the month heatmap's screen-reader count pluralizes correctly
  (``1 completion`` / ``N completions``) in ``static/js/stats-dashboard.js``,
  so "1 completions" never renders,
- the heatmap hint is input-agnostic (mouse, touch and keyboard all "select"):
  "Select a month to see the games you wrapped up.",
- the totals card uses the clear label "Total time played" instead of the
  awkward "Hours / Days - Total",
- the home tagline rendered from ``content/_index.md`` is identical to the
  ``description`` in ``config.toml`` that renders as the meta description.

Pure stdlib (``tomllib``, ``re``, ``pathlib``). Run from the repo root::

    uv run pytest tests/test_homepage_copy.py
"""

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
INDEX_HTML = SSG_DIR / "templates" / "index.html"
HOME_CONTENT = SSG_DIR / "content" / "_index.md"
CONFIG_TOML = SSG_DIR / "config.toml"
STATS_JS = SSG_DIR / "static" / "js" / "stats-dashboard.js"

TEXT_SUFFIXES = {".js", ".html", ".md", ".toml", ".scss", ".css", ".xml", ".json"}


def test_heatmap_sr_only_count_pluralizes():
    src = STATS_JS.read_text(encoding="utf-8")
    assert "1 completions" not in src
    assert "completion${value === 1 ? '' : 's'}" in src, (
        "stats-dashboard.js must pluralize the heatmap count: "
        "`1 completion` vs `N completions`"
    )


def test_no_broken_plural_anywhere_in_the_site():
    offenders = []
    for path in SSG_DIR.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            if "1 completions" in text:
                offenders.append(str(path.relative_to(SSG_DIR)))
    assert not offenders, f"'1 completions' found in: {offenders}"


def test_heatmap_hint_is_input_agnostic():
    index_html = INDEX_HTML.read_text(encoding="utf-8")
    assert "Select a month to see the games you wrapped up." in index_html
    assert "Tap a month" not in index_html


def test_totals_card_label_is_clear():
    index_html = INDEX_HTML.read_text(encoding="utf-8")
    assert "Total time played" in index_html
    assert "Hours / Days" not in index_html


def _home_body_without_front_matter() -> str:
    text = HOME_CONTENT.read_text(encoding="utf-8")
    parts = text.split("+++")
    # front matter is delimited by +++ ... +++; the body follows the second one
    return parts[2] if len(parts) >= 3 else text


def test_home_tagline_matches_meta_description():
    config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
    description = config["description"]
    body = _home_body_without_front_matter()
    assert description in body, (
        "the meta description (config.toml `description`) must be identical "
        "to the tagline rendered on the home page (content/_index.md)"
    )
    assert not re.search(r"life so I brought", body), (
        "the home tagline must not diverge from the meta description again"
    )
