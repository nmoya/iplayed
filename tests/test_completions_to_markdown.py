"""Unit tests for iplayed_cli/completions_to_markdown.py."""

import os
import runpy
import sys
from pathlib import Path

import pytest

import completions_to_markdown as ctm
from data_schema import BaseIGDBAsset, BaseIGDBNamedEntity, BaseIGDBReference

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_cover(image_id: str = "codaac") -> BaseIGDBAsset:
    return BaseIGDBAsset(id=1, image_id=image_id, url=f"//images.igdb.com/igdb/image/upload/t_thumb/{image_id}.jpg")


def make_platform_ref(pid: int, name: str) -> BaseIGDBReference:
    return BaseIGDBReference(_id=pid, name=name)


def make_genre(gid: int, name: str) -> BaseIGDBNamedEntity:
    slug = name.lower().replace(" ", "-")
    return BaseIGDBNamedEntity(_id=gid, name=name, slug=slug, url=f"https://www.igdb.com/genres/{slug}", updated_at=1, created_at=1)


class TestRenderValue:
    def test_plain_values_are_quoted(self):
        assert ctm.render_value("title", "Hello") == 'title = "Hello"'
        assert ctm.render_value("n", 5) == 'n = "5"'
        assert ctm.render_value("f", 1.5) == 'f = "1.5"'
        assert ctm.render_value("nothing", None) == 'nothing = "None"'

    def test_booleans_render_lowercase(self):
        assert ctm.render_boolean_value("flag", True) == "flag = true"
        assert ctm.render_boolean_value("flag", False) == "flag = false"
        assert ctm.render_value("flag", True) == "flag = true"
        assert ctm.render_value("flag", False) == "flag = false"

    def test_empty_list(self):
        assert ctm.render_list_value("tags", []) == "tags = []"
        assert ctm.render_value("tags", []) == "tags = []"

    def test_list_of_strings_uses_list_repr(self):
        assert ctm.render_list_value("tags", ["a", "b"]) == "tags = ['a', 'b']"
        assert ctm.render_value("tags", ["a", "b"]) == "tags = ['a', 'b']"

    def test_list_of_other_scalars_is_double_quoted(self):
        assert ctm.render_list_value("nums", [1, 2]) == 'nums = ["1", "2"]'
        assert ctm.render_list_value("mixed", [1, "a"]) == 'mixed = ["1", "a"]'

    def test_list_of_dicts_renders_table_blocks(self):
        result = ctm.render_list_value("items", [{"a": 1, "b": "x"}, {"a": 2}])
        assert result == '[[items]]\na = "1"\nb = "x"\n[[items]]\na = "2"'

    def test_list_of_dicts_with_prefix(self):
        result = ctm.render_list_value("items", [{"a": 1}], prefix="extra.")
        assert result == '[[extra.items]]\na = "1"'


class TestDictToFrontmatter:
    def test_flat_dict(self):
        lines = ctm.dict_to_frontmatter({"title": "Hello", "flag": True, "n": 5, "empty": []})
        assert lines == ['title = "Hello"', "flag = true", 'n = "5"', "empty = []"]

    def test_nested_dicts_render_dotted_headers(self):
        lines = ctm.dict_to_frontmatter({"a": {"b": {"c": "x"}, "d": 1}})
        assert lines == ["[a]", "[a.b]", 'c = "x"', 'd = "1"']

    def test_list_of_dicts_renders_prefixed_table_blocks(self):
        lines = ctm.dict_to_frontmatter({"extra": {"items": [{"a": 1, "b": True}]}})
        assert lines == ["[extra]", "[[extra.items]]", 'a = "1"', "b = true"]

    def test_top_level_list_of_dicts(self):
        lines = ctm.dict_to_frontmatter({"items": [{"a": 1}]})
        assert lines == ["[[items]]", 'a = "1"']


class TestCompletionToFrontmatter:
    def test_hours_and_minutes_playtime(self, data_entry_factory):
        entry = data_entry_factory(
            game_kwargs={"cover": make_cover(), "genres": [make_genre(10, "Racing")]},
            completion_kwargs={
                "hours_played": 2.5,
                "played_platforms": [make_platform_ref(6, "PC (Microsoft Windows)")],
                "rating": 4.5,
                "all_achievements_unlocked": True,
                "backseat_gaming": True,
            },
        )
        text = ctm.completion_to_frontmatter(entry)

        assert text.startswith("+++\n")
        assert text.endswith("+++")
        assert 'title = "Test Game"' in text
        assert 'description = "2 hours and 30 minutes - PC (Microsoft Windows)"' in text
        assert 'playtime = "2 hours and 30 minutes"' in text
        assert 'date = "2024-01-01"' in text
        assert "in_search_index = true" in text
        # taxonomies are lowercased
        assert "[taxonomies]" in text
        assert "platforms = ['pc (microsoft windows)']" in text
        assert "genres = ['racing']" in text
        assert "rating = ['4.5']" in text
        assert "flags = ['all achievements unlocked', 'backseat mode']" in text
        # cover urls come from sized_url
        assert 'url_cover_small = "https://images.igdb.com/igdb/image/upload/t_cover_small/codaac.jpg"' in text
        assert 'url_cover_big = "https://images.igdb.com/igdb/image/upload/t_cover_big/codaac.jpg"' in text
        assert "all_achievements_unlocked = true" in text
        assert "backseat_gaming = true" in text

    def test_whole_hours_playtime_omits_minutes(self, data_entry_factory):
        entry = data_entry_factory(
            completion_kwargs={
                "hours_played": 3.0,
                "played_platforms": [make_platform_ref(34, "Android")],
            }
        )
        text = ctm.completion_to_frontmatter(entry)
        assert 'description = "3 hours - Android"' in text
        assert 'playtime = "3 hours"' in text
        assert "minutes" not in text

    def test_no_playtime_subtitle_is_platforms_only(self, data_entry_factory):
        entry = data_entry_factory(
            completion_kwargs={
                "hours_played": None,
                "played_platforms": [make_platform_ref(34, "Android")],
            }
        )
        text = ctm.completion_to_frontmatter(entry)
        assert 'description = "Android"' in text
        assert 'playtime = ""' in text

    def test_zero_playtime_is_falsy(self, data_entry_factory):
        entry = data_entry_factory(completion_kwargs={"hours_played": 0})
        text = ctm.completion_to_frontmatter(entry)
        assert 'playtime = ""' in text
        assert 'description = ""' in text

    def test_rating_taxonomy_empty_when_falsy(self, data_entry_factory):
        for falsy_rating in (None, 0, 0.0):
            entry = data_entry_factory(completion_kwargs={"rating": falsy_rating})
            text = ctm.completion_to_frontmatter(entry)
            assert "rating = []" in text

    def test_rating_taxonomy_from_truthy_rating(self, data_entry_factory):
        entry = data_entry_factory(completion_kwargs={"rating": 4.5})
        assert "rating = ['4.5']" in ctm.completion_to_frontmatter(entry)

    def test_flags_empty_when_neither_flag_set(self, data_entry_factory):
        entry = data_entry_factory(
            completion_kwargs={"all_achievements_unlocked": False, "backseat_gaming": False}
        )
        text = ctm.completion_to_frontmatter(entry)
        assert "flags = []" in text
        assert "all_achievements_unlocked = false" in text
        assert "backseat_gaming = false" in text

    def test_individual_flags(self, data_entry_factory):
        entry = data_entry_factory(completion_kwargs={"all_achievements_unlocked": True})
        assert "flags = ['all achievements unlocked']" in ctm.completion_to_frontmatter(entry)

        entry = data_entry_factory(completion_kwargs={"backseat_gaming": True})
        assert "flags = ['backseat mode']" in ctm.completion_to_frontmatter(entry)

    def test_cover_urls_none_without_cover(self, data_entry_factory):
        entry = data_entry_factory()  # no cover
        text = ctm.completion_to_frontmatter(entry)
        assert 'url_cover_small = "None"' in text
        assert 'url_cover_big = "None"' in text

    def test_additional_content_marks_played_dlcs_completed(self, data_entry_factory):
        entry = data_entry_factory(
            game_kwargs={
                "dlcs": [
                    BaseIGDBReference(_id=10, name="DLC A"),
                    BaseIGDBReference(_id=11, name="DLC B"),
                ]
            },
            completion_kwargs={"played_dlcs": [BaseIGDBReference(_id=10, name="DLC A")]},
        )
        text = ctm.completion_to_frontmatter(entry)
        block = (
            "[[extra.additional_content]]\n"
            'name = "DLC A"\n'
            "completed = true\n"
            "[[extra.additional_content]]\n"
            'name = "DLC B"\n'
            "completed = false"
        )
        assert block in text

    def test_additional_content_empty_when_game_has_no_dlcs(self, data_entry_factory):
        entry = data_entry_factory()
        text = ctm.completion_to_frontmatter(entry)
        assert "additional_content = []" in text
        assert "[[extra.additional_content]]" not in text


class TestMarkdownFiles:
    def test_markdown_filename(self, tmp_path):
        assert ctm.markdown_filename("out", "my-game") == os.path.join("out", "my-game.md")
        assert ctm.markdown_filename(str(tmp_path), "slug") == str(tmp_path / "slug.md")

    def test_generate_markdown_files_end_to_end(self, tmp_path, data_entry_factory, write_completions):
        entries = [
            data_entry_factory(game_id=1, slug="first-game", name="First Game"),
            data_entry_factory(
                game_id=2,
                slug="second-game",
                name="Second Game",
                completion_kwargs={"hours_played": 5.0},
            ),
        ]
        completions_path = write_completions(tmp_path, entries)
        target_dir = tmp_path / "games"
        target_dir.mkdir()

        ctm.generate_markdown_files(str(completions_path), str(target_dir))

        files = sorted(p.name for p in target_dir.iterdir())
        assert files == ["first-game.md", "second-game.md"]

        first = (target_dir / "first-game.md").read_text(encoding="utf-8")
        assert first.startswith("+++\n")
        assert 'title = "First Game"' in first
        assert first.endswith("+++\n")  # frontmatter + newline + empty body

        second = (target_dir / "second-game.md").read_text(encoding="utf-8")
        assert 'title = "Second Game"' in second
        assert 'playtime = "5 hours"' in second

    def test_main_argparse_generates_files(self, tmp_path, data_entry_factory, write_completions, monkeypatch):
        entry = data_entry_factory(game_id=7, slug="cli-game", name="CLI Game")
        completions_path = write_completions(tmp_path, [entry])
        target_dir = tmp_path / "out"
        target_dir.mkdir()

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "completions_to_markdown.py",
                "--completions",
                str(completions_path),
                "--target-dir",
                str(target_dir),
            ],
        )
        runpy.run_path(str(REPO_ROOT / "iplayed_cli" / "completions_to_markdown.py"), run_name="__main__")

        generated = target_dir / "cli-game.md"
        assert generated.exists()
        assert 'title = "CLI Game"' in generated.read_text(encoding="utf-8")
