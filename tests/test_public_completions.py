"""Tests for iplayed_cli/public_completions.py (the trimmed public completions.json).

The site dashboard (iplayed_ssg/templates/index.html +
static/js/stats-dashboard.js) fetches ``iplayed_ssg/static/completions.json``
and reads only a few fields per game. These tests lock the projection contract:
exactly those fields are published, values are preserved, and the full IGDB
records in ``iplayed_cli/data/completions.json`` stay private to the CLI.
"""

import gzip
import json
import runpy
import sys
from datetime import datetime
from pathlib import Path

import pytest

import public_completions as pc
from data_schema import BaseIGDBAsset, BaseIGDBNamedEntity, BaseIGDBReference

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPLETIONS_JSON = REPO_ROOT / "iplayed_cli" / "data" / "completions.json"

# Keys the dashboard and games list actually consume; nothing else may ship.
PUBLIC_GAME_KEYS = {"slug", "name", "cover", "genres"}
PUBLIC_COVER_KEYS = {"image_id", "url"}
PUBLIC_GENRE_KEYS = {"name"}
PUBLIC_COMPLETION_KEYS = {
    "completed_at",
    "hours_played",
    "rating",
    "played_platforms",
    "all_achievements_unlocked",
    "backseat_gaming",
    "blurb",
    "blurb_author",
}
PUBLIC_PLATFORM_KEYS = {"name"}

# Full-IGDB-record fields that must never leak into the public file.
PRIVATE_GAME_KEYS = {
    "id",
    "game_type",
    "game_status",
    "artworks",
    "platforms",
    "releases",
    "game_modes",
    "alternative_names",
    "parent_game",
    "version_parent",
    "rating",
    "rating_count",
    "summary",
    "dlcs",
    "keywords",
    "created_at",
    "updated_at",
    "url",
    "total_rating",
    "total_rating_count",
    "first_release_date",
}
PRIVATE_COMPLETION_KEYS = {"played_dlcs", "is_favorite", "comments"}


def make_cover(image_id: str = "codaac") -> BaseIGDBAsset:
    return BaseIGDBAsset(id=1, image_id=image_id, url=f"//images.igdb.com/igdb/image/upload/t_thumb/{image_id}.jpg")


def make_genre(gid: int, name: str) -> BaseIGDBNamedEntity:
    slug = name.lower().replace(" ", "-")
    return BaseIGDBNamedEntity(
        _id=gid, name=name, slug=slug, url=f"https://www.igdb.com/genres/{slug}", updated_at=1, created_at=1
    )


def full_game_kwargs() -> dict:
    """game_kwargs stuffed with IGDB fields the public file must drop."""
    return {
        "cover": make_cover("co4b2"),
        "artworks": [make_cover("arwork")],
        "platforms": [],
        "genres": [make_genre(8, "Platform"), make_genre(12, "Adventure")],
        "game_modes": [make_genre(1, "Single player")],
        "keywords": [BaseIGDBReference(_id=4205, name="motorsports")],
        "summary": "A long IGDB summary that must stay private.",
        "rating": 71.4,
        "rating_count": 13,
        "total_rating": 71.4,
        "total_rating_count": 13,
    }


class TestProjectEntry:
    def test_game_keys_are_exactly_the_public_set(self, data_entry_factory):
        entry = data_entry_factory(game_kwargs=full_game_kwargs())
        projected = pc.project_entry(entry)
        assert set(projected) == {"game", "completion"}
        assert set(projected["game"]) == PUBLIC_GAME_KEYS
        assert set(projected["completion"]) == PUBLIC_COMPLETION_KEYS

    def test_game_values_are_preserved_and_trimmed(self, data_entry_factory):
        entry = data_entry_factory(
            slug="celeste",
            name="Celeste",
            game_kwargs=full_game_kwargs(),
        )
        game = pc.project_entry(entry)["game"]
        assert game["slug"] == "celeste"
        assert game["name"] == "Celeste"
        assert game["cover"] == {
            "image_id": "co4b2",
            "url": "https://images.igdb.com/igdb/image/upload/t_cover_big/co4b2.jpg",
        }
        assert set(game["cover"]) == PUBLIC_COVER_KEYS
        assert game["genres"] == [{"name": "Platform"}, {"name": "Adventure"}]
        assert all(set(g) == PUBLIC_GENRE_KEYS for g in game["genres"])

    def test_completion_values_are_preserved(self, data_entry_factory):
        entry = data_entry_factory(
            completion_kwargs={
                "completed_at": datetime(2024, 1, 15, 12, 0, 0),
                "hours_played": 10.5,
                "rating": 9.0,
                "played_platforms": [BaseIGDBReference(_id=6, name="PC (Microsoft Windows)"), BaseIGDBReference(_id=130, name="Switch")],
                "played_dlcs": [BaseIGDBReference(_id=99, name="Some DLC")],
                "is_favorite": True,
                "comments": "private notes",
                "all_achievements_unlocked": True,
                "backseat_gaming": False,
                "blurb": "A short blurb.",
                "blurb_author": "Someone Else",
            },
        )
        completion = pc.project_entry(entry)["completion"]
        assert completion["completed_at"] == "2024-01-15T12:00:00"
        assert completion["hours_played"] == 10.5
        assert completion["rating"] == 9.0
        assert completion["played_platforms"] == [{"name": "PC (Microsoft Windows)"}, {"name": "Switch"}]
        assert all(set(p) == PUBLIC_PLATFORM_KEYS for p in completion["played_platforms"])
        assert completion["all_achievements_unlocked"] is True
        assert completion["backseat_gaming"] is False
        assert completion["blurb"] == "A short blurb."
        assert completion["blurb_author"] == "Someone Else"

    def test_private_fields_are_dropped(self, data_entry_factory):
        entry = data_entry_factory(
            game_kwargs=full_game_kwargs(),
            completion_kwargs={"played_dlcs": [BaseIGDBReference(_id=99, name="DLC")], "is_favorite": True, "comments": "secret"},
        )
        projected = pc.project_entry(entry)
        assert PRIVATE_GAME_KEYS.isdisjoint(projected["game"])
        assert PRIVATE_COMPLETION_KEYS.isdisjoint(projected["completion"])
        blob = json.dumps(projected)
        for needle in ("motorsports", "A long IGDB summary", "secret", "Some DLC", "is_favorite", "keywords", "artworks"):
            assert needle not in blob

    def test_missing_cover_projects_to_null(self, data_entry_factory):
        entry = data_entry_factory(game_kwargs={"cover": None})
        assert pc.project_entry(entry)["game"]["cover"] is None

    def test_empty_genres_and_platforms_project_to_empty_lists(self, data_entry_factory):
        entry = data_entry_factory(
            game_kwargs={"genres": []},
            completion_kwargs={"played_platforms": []},
        )
        projected = pc.project_entry(entry)
        assert projected["game"]["genres"] == []
        assert projected["completion"]["played_platforms"] == []

    def test_null_completion_fields_survive(self, data_entry_factory):
        entry = data_entry_factory(
            completion_kwargs={"completed_at": None, "hours_played": None, "rating": None}
        )
        completion = pc.project_entry(entry)["completion"]
        assert completion["completed_at"] is None
        assert completion["hours_played"] is None
        assert completion["rating"] is None


class TestProjectCompletions:
    def test_preserves_order_and_length(self, data_entry_factory):
        entries = [
            data_entry_factory(game_id=1, slug="a-game", name="A Game"),
            data_entry_factory(game_id=2, slug="b-game", name="B Game"),
            data_entry_factory(game_id=3, slug="c-game", name="C Game"),
        ]
        projected = pc.project_completions(entries)
        assert [p["game"]["slug"] for p in projected] == ["a-game", "b-game", "c-game"]

    def test_dump_is_valid_json_of_the_projection(self, data_entry_factory):
        entries = [data_entry_factory(game_id=1, slug="dump-game", name="Dump Game")]
        assert json.loads(pc.dump_public_completions(entries)) == pc.project_completions(entries)


class TestWritePublicCompletions:
    def test_writes_projection_and_creates_output_dir(self, tmp_path, data_entry_factory, write_completions):
        entries = [
            data_entry_factory(game_id=1, slug="one", name="One", game_kwargs=full_game_kwargs()),
            data_entry_factory(game_id=2, slug="two", name="Two"),
        ]
        completions_path = write_completions(tmp_path, entries)
        output_path = tmp_path / "nested" / "static" / "completions.json"

        returned = pc.write_public_completions(str(completions_path), str(output_path))

        assert returned == pc.project_completions(entries)
        on_disk = output_path.read_text(encoding="utf-8")
        assert on_disk.endswith("\n")
        assert json.loads(on_disk) == returned
        assert set(json.loads(on_disk)[0]["game"]) == PUBLIC_GAME_KEYS
        # the public file must not be the full-fidelity source
        assert on_disk != completions_path.read_text(encoding="utf-8")

    def test_main_argparse_writes_output(self, tmp_path, data_entry_factory, write_completions, monkeypatch):
        entry = data_entry_factory(game_id=7, slug="cli-game", name="CLI Game", game_kwargs=full_game_kwargs())
        completions_path = write_completions(tmp_path, [entry])
        output_path = tmp_path / "static" / "completions.json"

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "public_completions.py",
                "--completions",
                str(completions_path),
                "--output",
                str(output_path),
            ],
        )
        runpy.run_path(str(REPO_ROOT / "iplayed_cli" / "public_completions.py"), run_name="__main__")

        projected = json.loads(output_path.read_text(encoding="utf-8"))
        assert [p["game"]["slug"] for p in projected] == ["cli-game"]
        assert set(projected[0]["game"]) == PUBLIC_GAME_KEYS
        assert set(projected[0]["completion"]) == PUBLIC_COMPLETION_KEYS


@pytest.fixture(scope="module")
def real_entries():
    from utils import read_and_validate_json
    from data_schema import DataEntry

    return read_and_validate_json(str(COMPLETIONS_JSON), DataEntry)


@pytest.fixture(scope="module")
def real_projected(real_entries):
    return pc.project_completions(real_entries)


class TestRealCompletionsProjection:
    """The projection of the real 478-game dataset must stay dashboard-complete
    and small."""

    def test_every_entry_projects_with_exact_public_keys(self, real_projected):
        assert len(real_projected) == 478
        for entry in real_projected:
            assert set(entry) == {"game", "completion"}
            assert set(entry["game"]) == PUBLIC_GAME_KEYS
            assert set(entry["completion"]) == PUBLIC_COMPLETION_KEYS
            if entry["game"]["cover"] is not None:
                assert set(entry["game"]["cover"]) == PUBLIC_COVER_KEYS
            assert all(set(g) == PUBLIC_GENRE_KEYS for g in entry["game"]["genres"])
            assert all(set(p) == PUBLIC_PLATFORM_KEYS for p in entry["completion"]["played_platforms"])

    def test_dashboard_fields_match_the_source_data(self, real_entries, real_projected):
        source = json.loads(COMPLETIONS_JSON.read_text(encoding="utf-8"))
        assert len(source) == len(real_projected)
        for raw, projected in zip(source, real_projected):
            slug = raw["game"]["slug"]
            assert projected["game"]["slug"] == slug
            assert projected["game"]["name"] == raw["game"]["name"]
            raw_cover = raw["game"].get("cover")
            if raw_cover:
                assert projected["game"]["cover"]["image_id"] == raw_cover["image_id"]
                assert projected["game"]["cover"]["url"] == raw_cover["url"]
            else:
                assert projected["game"]["cover"] is None
            assert projected["game"]["genres"] == [{"name": g["name"]} for g in raw["game"]["genres"]]
            assert projected["completion"]["completed_at"] == raw["completion"]["completed_at"]
            assert projected["completion"]["hours_played"] == raw["completion"]["hours_played"]
            assert projected["completion"]["rating"] == raw["completion"]["rating"]
            assert projected["completion"]["played_platforms"] == [
                {"name": p["name"]} for p in raw["completion"]["played_platforms"]
            ]
            assert projected["completion"]["all_achievements_unlocked"] == raw["completion"]["all_achievements_unlocked"]
            assert projected["completion"]["backseat_gaming"] == raw["completion"]["backseat_gaming"]
            assert projected["completion"]["blurb"] == raw["completion"]["blurb"]
            assert projected["completion"]["blurb_author"] == raw["completion"]["blurb_author"]
            # every field stats-dashboard.js reads is present and non-missing
            datetime.fromisoformat(projected["completion"]["completed_at"])
            assert isinstance(projected["game"]["genres"], list)
            assert isinstance(projected["completion"]["played_platforms"], list)
            assert "hours_played" in projected["completion"]
            assert "rating" in projected["completion"]

    def test_no_private_igdb_fields_leak(self, real_projected):
        # "rating" is private at the game level but public at the completion
        # level, and cover.url is public while game.url is not, so check each
        # level against its own private set and scan the whole payload for keys
        # that are never public anywhere.
        never_public = (PRIVATE_GAME_KEYS | PRIVATE_COMPLETION_KEYS) - {"rating", "url"}
        for entry in real_projected:
            assert PRIVATE_GAME_KEYS.isdisjoint(entry["game"])
            assert PRIVATE_COMPLETION_KEYS.isdisjoint(entry["completion"])
        blob = json.dumps(real_projected)
        for key in sorted(never_public):
            assert f'"{key}"' not in blob, f"private field {key!r} leaked into the public projection"

    def test_gzipped_size_is_under_150kb(self, real_entries):
        payload = pc.dump_public_completions(real_entries).encode("utf-8")
        gzipped = gzip.compress(payload)
        assert len(gzipped) < 150 * 1024, f"public completions.json gzips to {len(gzipped)} bytes (target < 150 KB)"
        full_gzipped = gzip.compress(COMPLETIONS_JSON.read_bytes())
        assert len(gzipped) < len(full_gzipped) // 2, "projection should shrink the payload substantially"
