"""Contract tests for the generated Zola content of ``iplayed_ssg``.

These tests keep four artifacts consistent:

- the generated Markdown pages in ``iplayed_ssg/content/games/*.md`` (the
  ``+++``-delimited TOML frontmatter contract),
- the completion data in ``iplayed_cli/data/completions.json`` (and the copy
  the site serves from ``iplayed_ssg/static/completions.json``),
- the templates in ``iplayed_ssg/templates/`` (which ``page.extra`` keys and
  taxonomy kinds they read),
- the site configuration in ``iplayed_ssg/config.toml`` (the declared
  taxonomies).

The game pages are generated (and gitignored), so when they are not present
in ``iplayed_ssg/content/games`` the tests generate them from the real
``completions.json`` with the project's own generator into a tmp dir and run
the same contract over that corpus; the generator-parity test then checks the
files in the content directory byte-for-byte whenever they exist.

Pure stdlib (``tomllib``, ``json``, ``pathlib``) plus the project's generator
module. Run from the repo root::

    uv run pytest tests/test_ssg_content.py
"""

import json
import re
import tomllib
from datetime import datetime
from pathlib import Path

import pytest

import completions_to_markdown as ctm
import public_completions
from data_schema import DataEntry
from utils import read_and_validate_json

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
GAMES_CONTENT_DIR = SSG_DIR / "content" / "games"
STATIC_DIR = SSG_DIR / "static"
TEMPLATES_DIR = SSG_DIR / "templates"
CONFIG_TOML = SSG_DIR / "config.toml"
COMPLETIONS_JSON = REPO_ROOT / "iplayed_cli" / "data" / "completions.json"

# The four taxonomies the generated frontmatter uses and config.toml declares.
TAXONOMY_NAMES = {"platforms", "genres", "rating", "flags"}

# page.extra keys read by the game templates (game.html, partials/games_list.html,
# ...); completion_to_frontmatter must emit every one of them.
GAME_EXTRA_KEYS = {
    "subtitle",
    "playtime",
    "completed_at",
    "url_cover_small",
    "url_cover_big",
    "all_achievements_unlocked",
    "backseat_gaming",
    "comments",
    "blurb",
    "blurb_author",
    "additional_content",
}

# page.extra keys that templates only read behind a `| default(...)` or
# `is defined` guard, so the generator is not required to emit them.
GUARDED_PAGE_EXTRA_KEYS = {"backseat_mode", "copy_button", "social_media_image", "stylesheets"}

# Templates that render game pages / taxonomy terms and therefore drive which
# page.extra keys and taxonomy kinds the generated frontmatter must provide.
GAME_TEMPLATES = [
    TEMPLATES_DIR / "game.html",
    TEMPLATES_DIR / "games.html",
    TEMPLATES_DIR / "taxonomy_single.html",
    TEMPLATES_DIR / "index.html",
    TEMPLATES_DIR / "partials" / "games_list.html",
]


def read_frontmatter(path: Path) -> dict:
    """Parse the ``+++``-delimited TOML frontmatter of a Zola content file."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines and lines[0] == "+++", f"{path.name}: file must start with a '+++' frontmatter delimiter"
    assert "+++" in lines[1:], f"{path.name}: missing closing '+++' frontmatter delimiter"
    end = lines.index("+++", 1)
    frontmatter_text = "\n".join(lines[1:end])
    try:
        return tomllib.loads(frontmatter_text)
    except tomllib.TOMLDecodeError as exc:
        raise AssertionError(f"{path.name}: frontmatter is not valid TOML: {exc}") from exc


def game_pages(directory: Path) -> list[Path]:
    """Game pages in a content directory (everything but the section _index.md)."""
    return sorted(p for p in directory.glob("*.md") if p.name != "_index.md")


def completion_date(entry: dict) -> str:
    """The %Y-%m-%d completion date of a raw completions.json entry."""
    completed_at = entry["completion"]["completed_at"]
    assert completed_at, f"completion.completed_at missing for game {entry['game']['slug']!r}"
    return datetime.fromisoformat(completed_at).strftime("%Y-%m-%d")


def _completion_slugs() -> list[str]:
    data = json.loads(COMPLETIONS_JSON.read_text(encoding="utf-8"))
    return sorted({entry["game"]["slug"] for entry in data})


@pytest.fixture(params=_completion_slugs())
def slug(request) -> str:
    """Every game slug present in iplayed_cli/data/completions.json."""
    return request.param


@pytest.fixture(scope="module")
def completions() -> list[dict]:
    return json.loads(COMPLETIONS_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def completions_by_slug(completions) -> dict[str, dict]:
    by_slug = {entry["game"]["slug"]: entry for entry in completions}
    assert len(by_slug) == len(completions), "completions.json contains duplicate game slugs"
    return by_slug


@pytest.fixture(scope="module")
def on_disk_game_files() -> list[Path]:
    """Game pages present in iplayed_ssg/content/games (generated, gitignored)."""
    return game_pages(GAMES_CONTENT_DIR)


@pytest.fixture(scope="module")
def generated_games_dir(tmp_path_factory) -> Path:
    """The real generator run on the real completions.json into a tmp dir."""
    target = tmp_path_factory.mktemp("generated_games")
    ctm.generate_markdown_files(str(COMPLETIONS_JSON), str(target))
    assert sorted(target.glob("*.md")), "generate_markdown_files produced no game pages"
    return target


@pytest.fixture(scope="module")
def game_content_dir(on_disk_game_files, generated_games_dir) -> Path:
    """Directory holding the game pages under test.

    The files in ``iplayed_ssg/content/games`` when the documented generation
    step has been run there; otherwise the same pages freshly generated from
    the real completions.json (identical bytes, see the parity test).
    """
    if on_disk_game_files:
        return GAMES_CONTENT_DIR
    return generated_games_dir


@pytest.fixture(scope="module")
def game_content_files(game_content_dir) -> list[Path]:
    return game_pages(game_content_dir)


class TestFrontmatterContract:
    """Every game page's +++ frontmatter must be valid TOML with the keys the
    templates and config rely on."""

    def test_frontmatter_parses_as_toml(self, slug, game_content_dir):
        path = game_content_dir / f"{slug}.md"
        assert path.exists(), f"no content file for slug {slug!r} in {game_content_dir}"
        frontmatter = read_frontmatter(path)
        assert isinstance(frontmatter, dict)

    def test_required_top_level_keys(self, slug, game_content_dir):
        frontmatter = read_frontmatter(game_content_dir / f"{slug}.md")
        for key in ("title", "date", "updated"):
            assert key in frontmatter, f"{slug}.md: frontmatter missing {key!r}"
            assert (
                isinstance(frontmatter[key], str) and frontmatter[key]
            ), f"{slug}.md: {key!r} must be a non-empty string"
        # date and updated must be ISO calendar dates (Zola parses them as dates)
        datetime.strptime(frontmatter["date"], "%Y-%m-%d")
        datetime.strptime(frontmatter["updated"], "%Y-%m-%d")

    def test_taxonomies_keys_and_list_of_strings(self, slug, game_content_dir):
        frontmatter = read_frontmatter(game_content_dir / f"{slug}.md")
        assert "taxonomies" in frontmatter, f"{slug}.md: frontmatter missing 'taxonomies'"
        taxonomies = frontmatter["taxonomies"]
        assert (
            set(taxonomies) == TAXONOMY_NAMES
        ), f"{slug}.md: taxonomies must be exactly {sorted(TAXONOMY_NAMES)}, got {sorted(taxonomies)}"
        for name, values in taxonomies.items():
            assert isinstance(values, list), f"{slug}.md: taxonomies.{name} must be a list"
            assert all(isinstance(v, str) for v in values), f"{slug}.md: taxonomies.{name} must be a list of strings"

    def test_extra_has_all_keys_the_templates_read(self, slug, game_content_dir):
        frontmatter = read_frontmatter(game_content_dir / f"{slug}.md")
        assert "extra" in frontmatter, f"{slug}.md: frontmatter missing 'extra'"
        extra = frontmatter["extra"]
        missing = GAME_EXTRA_KEYS - set(extra)
        assert not missing, f"{slug}.md: extra is missing keys read by the templates: {sorted(missing)}"
        # type contract for the keys game.html / games_list.html render
        for key in ("all_achievements_unlocked", "backseat_gaming"):
            assert isinstance(extra[key], bool), f"{slug}.md: extra.{key} must be a boolean"
        for key in (
            "subtitle",
            "playtime",
            "completed_at",
            "url_cover_small",
            "url_cover_big",
            "comments",
            "blurb",
            "blurb_author",
        ):
            assert isinstance(extra[key], str), f"{slug}.md: extra.{key} must be a string"
        assert isinstance(extra["additional_content"], list), f"{slug}.md: extra.additional_content must be a list"
        for addon in extra["additional_content"]:
            assert set(addon) == {
                "name",
                "completed",
            }, f"{slug}.md: extra.additional_content entries need name/completed"
            assert isinstance(addon["name"], str) and isinstance(addon["completed"], bool)


class TestCompletionsCorrespondence:
    """Content files correspond 1:1 with completions.json entries."""

    def test_filename_matches_slug_and_fields_match_entry(self, slug, game_content_dir, completions_by_slug):
        path = game_content_dir / f"{slug}.md"
        assert path.exists(), f"no content file for slug {slug!r} in {game_content_dir}"
        entry = completions_by_slug[slug]
        game, completion = entry["game"], entry["completion"]
        frontmatter = read_frontmatter(path)

        assert path.stem == game["slug"]
        assert frontmatter["title"] == game["name"], f"{slug}.md: title != game.name"

        expected_date = completion_date(entry)
        assert frontmatter["date"] == expected_date, f"{slug}.md: date != completion date {expected_date}"
        assert frontmatter["updated"] == expected_date, f"{slug}.md: updated != completion date {expected_date}"
        assert frontmatter["extra"]["completed_at"] == expected_date

        expected_platforms = [p["name"].lower() for p in completion["played_platforms"]]
        assert (
            frontmatter["taxonomies"]["platforms"] == expected_platforms
        ), f"{slug}.md: taxonomies.platforms != lowercased played platform names {expected_platforms}"
        expected_genres = [g["name"].lower() for g in game["genres"]]
        assert (
            frontmatter["taxonomies"]["genres"] == expected_genres
        ), f"{slug}.md: taxonomies.genres != lowercased game genres"
        expected_rating = [str(float(completion["rating"]))] if completion["rating"] else []
        assert (
            frontmatter["taxonomies"]["rating"] == expected_rating
        ), f"{slug}.md: taxonomies.rating != completion rating"

    def test_content_files_match_completions_one_to_one(self, game_content_files, completions):
        expected_names = {f"{entry['game']['slug']}.md" for entry in completions}
        actual_names = {p.name for p in game_content_files}
        assert actual_names == expected_names, (
            "content files and completions.json entries differ: "
            f"missing={sorted(expected_names - actual_names)[:5]} extra={sorted(actual_names - expected_names)[:5]}"
        )
        assert len(game_content_files) == len(completions)


class TestConfigToml:
    """iplayed_ssg/config.toml must declare exactly the taxonomies the
    generated frontmatter uses."""

    def test_config_parses_and_declares_the_four_taxonomies(self):
        config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
        assert "taxonomies" in config, "config.toml must declare taxonomies"
        taxonomies = config["taxonomies"]
        assert isinstance(taxonomies, list) and taxonomies, "config.toml taxonomies must be a non-empty list"
        names = {t["name"] for t in taxonomies}
        assert (
            names == TAXONOMY_NAMES
        ), f"config.toml taxonomy names must be exactly {sorted(TAXONOMY_NAMES)}, got {sorted(names)}"

    def test_frontmatter_taxonomies_match_config(self, game_content_files):
        config = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
        configured = {t["name"] for t in config["taxonomies"]}
        used = set()
        for path in game_content_files:
            used |= set(read_frontmatter(path)["taxonomies"])
        assert used == TAXONOMY_NAMES, f"generated frontmatter uses taxonomies {sorted(used)}"
        assert (
            used == configured
        ), f"frontmatter taxonomies {sorted(used)} do not match config.toml taxonomies {sorted(configured)}"


class TestTemplatesContract:
    """The templates must only reference page.extra keys and taxonomy kinds
    that the generated frontmatter / config.toml provide."""

    def test_page_extra_references_are_covered_by_frontmatter(self):
        referenced = set()
        for template in sorted(TEMPLATES_DIR.rglob("*.html")):
            text = template.read_text(encoding="utf-8")
            referenced |= set(re.findall(r"page\.extra\.(\w+)", text))
        unknown = referenced - GAME_EXTRA_KEYS - GUARDED_PAGE_EXTRA_KEYS
        assert not unknown, f"templates reference page.extra keys the frontmatter never provides: {sorted(unknown)}"

    def test_game_templates_use_only_configured_taxonomies(self):
        kinds = set()
        for template in GAME_TEMPLATES:
            assert template.exists(), f"missing template {template}"
            text = template.read_text(encoding="utf-8")
            kinds |= set(re.findall(r'kind\s*=\s*"(\w+)"', text))
            kinds |= set(re.findall(r"page\.taxonomies\.(\w+)", text))
        assert kinds, "game templates should reference taxonomy kinds"
        assert (
            kinds <= TAXONOMY_NAMES
        ), f"game templates use taxonomy kinds not declared in config.toml: {sorted(kinds - TAXONOMY_NAMES)}"

    def test_index_template_loads_completions_json_from_static(self):
        index_html = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
        assert (
            'get_url(path="completions.json")' in index_html
        ), "index.html must load completions.json from the site root (iplayed_ssg/static)"

    def test_static_completions_json_copy_is_the_trimmed_projection(self):
        """The dashboard copy served by the site must be the trimmed projection
        of the CLI data (public_completions.py), never the full IGDB records."""
        static_copy = STATIC_DIR / "completions.json"
        source_entries = read_and_validate_json(str(COMPLETIONS_JSON), DataEntry)
        expected = public_completions.dump_public_completions(source_entries) + "\n"
        if static_copy.exists():
            assert static_copy.read_text(encoding="utf-8") == expected, (
                "iplayed_ssg/static/completions.json differs from the trimmed projection of "
                "iplayed_cli/data/completions.json (regenerate it with: uv run python "
                "iplayed_cli/public_completions.py)"
            )
            blob = static_copy.read_text(encoding="utf-8")
            for private_key in ("keywords", "artworks", "summary", "releases", '"platforms"'):
                assert private_key not in blob, f"static completions.json still embeds private field {private_key!r}"
        else:
            # Not generated in this checkout; the source of the projection must exist and be valid.
            assert COMPLETIONS_JSON.exists()
            json.loads(COMPLETIONS_JSON.read_text(encoding="utf-8"))


class TestCompletionsJsonShape:
    """completions.json entries must carry the fields stats-dashboard.js reads."""

    def test_entries_have_dashboard_fields(self, completions):
        assert completions, "completions.json is empty"
        for entry in completions:
            game, completion = entry["game"], entry["completion"]
            assert game["slug"] and game["name"], f"game entry missing slug/name: {game.get('slug')!r}"
            assert isinstance(game["genres"], list)
            for genre in game["genres"]:
                assert genre["name"], f"game {game['slug']!r} has a genre without a name"
            datetime.fromisoformat(completion["completed_at"])  # dashboard does new Date(completed_at)
            assert "hours_played" in completion
            assert isinstance(completion["played_platforms"], list)
            for platform in completion["played_platforms"]:
                assert platform["name"], f"game {game['slug']!r} has a played platform without a name"
            assert "rating" in completion


class TestGeneratorParity:
    """generate_markdown_files on the real completions.json must reproduce the
    content files byte-for-byte (locks the generator contract)."""

    def test_regeneration_reproduces_content_files_byte_for_byte(self, tmp_path, game_content_dir, completions):
        ctm.generate_markdown_files(str(COMPLETIONS_JSON), str(tmp_path))

        expected_names = {f"{entry['game']['slug']}.md" for entry in completions}
        regenerated = {p.name: p for p in tmp_path.glob("*.md")}
        assert set(regenerated) == expected_names, (
            "regenerated file set differs from completions.json slugs: "
            f"missing={sorted(expected_names - set(regenerated))[:5]} extra={sorted(set(regenerated) - expected_names)[:5]}"
        )

        for path in game_pages(game_content_dir):
            assert path.name in regenerated, f"{path.name} was not regenerated"
            assert (
                regenerated[path.name].read_bytes() == path.read_bytes()
            ), f"{path.name}: regenerated content differs from the file in {game_content_dir}"

    def test_regeneration_is_deterministic(self, tmp_path, generated_games_dir):
        """Two generator runs on the same input produce identical bytes."""
        ctm.generate_markdown_files(str(COMPLETIONS_JSON), str(tmp_path))
        first = {p.name: p.read_bytes() for p in generated_games_dir.glob("*.md")}
        second = {p.name: p.read_bytes() for p in tmp_path.glob("*.md")}
        assert first == second, "generate_markdown_files is not deterministic across runs"
