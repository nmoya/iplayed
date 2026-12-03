"""Tests for iplayed_cli/file_persistence.py (pending-deploy marker + CompletionsDatabase)."""

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import config
import file_persistence
import public_completions
from data_schema import BaseIGDBGame, DataEntry


class TestPendingDeployMarker:
    def test_mark_creates_file_and_has_reflects_it(self, tmp_path, monkeypatch):
        marker = tmp_path / ".pending_deploy"
        monkeypatch.setattr(file_persistence, "PENDING_DEPLOY_FILE", str(marker))

        assert file_persistence.has_pending_deploy() is False

        file_persistence.mark_pending_deploy()

        assert marker.is_file()
        assert "pending deploy" in marker.read_text(encoding="utf-8")
        assert file_persistence.has_pending_deploy() is True

    def test_clear_removes_marker(self, tmp_path, monkeypatch):
        marker = tmp_path / ".pending_deploy"
        monkeypatch.setattr(file_persistence, "PENDING_DEPLOY_FILE", str(marker))
        file_persistence.mark_pending_deploy()

        file_persistence.clear_pending_deploy()

        assert not marker.exists()
        assert file_persistence.has_pending_deploy() is False

    def test_clear_is_noop_when_absent(self, tmp_path, monkeypatch):
        marker = tmp_path / ".pending_deploy"
        monkeypatch.setattr(file_persistence, "PENDING_DEPLOY_FILE", str(marker))

        file_persistence.clear_pending_deploy()

        assert not marker.exists()
        assert file_persistence.has_pending_deploy() is False


class TestReadAndSearch:
    def test_read_completions_file_returns_validated_entries(self, completions_db, tmp_path, write_completions, data_entry_factory):
        entries = [
            data_entry_factory(game_id=10, slug="ten-game", name="Ten Game"),
            data_entry_factory(game_id=20, slug="twenty-game", name="Twenty Game"),
        ]
        write_completions(tmp_path, entries)

        loaded = completions_db.read_completions_file()

        assert len(loaded) == 2
        assert all(isinstance(entry, DataEntry) for entry in loaded)
        assert [entry.game.id for entry in loaded] == [10, 20]

    def test_empty_or_whitespace_query_returns_all(self, completions_db, data_entry_factory):
        entries = [
            data_entry_factory(game_id=1, name="Hades"),
            data_entry_factory(game_id=2, name="Celeste"),
        ]
        completions_db.completions = entries

        assert completions_db.search("") == entries
        assert completions_db.search("   ") == entries
        assert completions_db.search(" \t\n ") == entries

    def test_query_is_stripped_lowercased_and_matches_case_insensitive_substrings(self, completions_db, data_entry_factory):
        completions_db.completions = [
            data_entry_factory(game_id=1, name="Super Mario Odyssey"),
            data_entry_factory(game_id=2, name="celeste"),
            data_entry_factory(game_id=3, name="Mario Kart 8"),
        ]

        assert [e.game.id for e in completions_db.search("  MARIO ")] == [1, 3]
        assert [e.game.id for e in completions_db.search("Celeste")] == [2]
        assert completions_db.search("zelda") == []


class TestAddOrUpdateCompletion:
    def test_appends_new_game_commits_and_writes_markdown(self, completions_db, data_entry_factory, monkeypatch):
        commit_calls = []
        original_commit = completions_db.commit
        monkeypatch.setattr(completions_db, "commit", lambda: (commit_calls.append(1), original_commit()))

        entry = data_entry_factory(game_id=1, slug="alpha-game", name="Alpha Game")
        result = completions_db.add_or_update_completion(entry)

        assert result is entry
        assert completions_db.completions == [entry]
        assert commit_calls == [1]

        on_disk = json.loads(Path(completions_db.completions_filepath).read_text(encoding="utf-8"))
        assert [e["game"]["id"] for e in on_disk] == [1]

        markdown = Path(config.SSG_CONTENT_DIRECTORY) / "alpha-game.md"
        assert markdown.is_file()
        assert 'title = "Alpha Game"' in markdown.read_text(encoding="utf-8")

        assert file_persistence.has_pending_deploy() is True

    def test_replaces_existing_game_with_same_id(self, completions_db, data_entry_factory):
        first = data_entry_factory(game_id=1, slug="old-slug", name="Old Name")
        completions_db.add_or_update_completion(first)

        second = data_entry_factory(
            game_id=1,
            slug="new-slug",
            name="New Name",
            completion_kwargs={"completed_at": datetime(2025, 5, 5, 10, 0, 0)},
        )
        completions_db.add_or_update_completion(second)

        assert len(completions_db.completions) == 1
        assert completions_db.completions[0].game.name == "New Name"
        assert completions_db.completions[0].game.slug == "new-slug"

        on_disk = json.loads(Path(completions_db.completions_filepath).read_text(encoding="utf-8"))
        assert len(on_disk) == 1
        assert on_disk[0]["game"]["name"] == "New Name"

        assert (Path(config.SSG_CONTENT_DIRECTORY) / "new-slug.md").is_file()


class TestGetAndDelete:
    def test_get_game_by_id_hit_and_miss(self, completions_db, data_entry_factory):
        entry = data_entry_factory(game_id=7, slug="seven", name="Seven")
        completions_db.completions = [entry]

        assert completions_db.get_game_by_id(7) is entry
        assert completions_db.get_game_by_id(999) is None

    def test_delete_removes_entry_commits_and_deletes_markdown(self, completions_db, data_entry_factory, monkeypatch):
        keep = data_entry_factory(game_id=2, slug="keep-game", name="Keep Game")
        drop = data_entry_factory(game_id=1, slug="drop-game", name="Drop Game")
        completions_db.add_or_update_completion(keep)
        completions_db.add_or_update_completion(drop)
        drop_markdown = Path(config.SSG_CONTENT_DIRECTORY) / "drop-game.md"
        assert drop_markdown.is_file()

        commit_calls = []
        original_commit = completions_db.commit
        monkeypatch.setattr(completions_db, "commit", lambda: (commit_calls.append(1), original_commit()))

        remaining = completions_db.delete_completion(1)

        assert [e.game.id for e in remaining] == [2]
        assert [e.game.id for e in completions_db.completions] == [2]
        assert commit_calls == [1]
        assert not drop_markdown.exists()
        on_disk = json.loads(Path(completions_db.completions_filepath).read_text(encoding="utf-8"))
        assert [e["game"]["id"] for e in on_disk] == [2]
        assert file_persistence.has_pending_deploy() is True

    def test_delete_unknown_id_is_noop(self, completions_db, data_entry_factory, monkeypatch):
        entry = data_entry_factory(game_id=1, slug="only-game", name="Only Game")
        completions_db.add_or_update_completion(entry)
        before = Path(completions_db.completions_filepath).read_text(encoding="utf-8")

        commit_calls = []
        original_commit = completions_db.commit
        monkeypatch.setattr(completions_db, "commit", lambda: (commit_calls.append(1), original_commit()))

        remaining = completions_db.delete_completion(999)

        assert remaining == [entry]
        assert commit_calls == []
        assert Path(completions_db.completions_filepath).read_text(encoding="utf-8") == before
        assert (Path(config.SSG_CONTENT_DIRECTORY) / "only-game.md").is_file()


class TestCommit:
    def test_sorts_by_completed_at_descending_with_none_last(self, completions_db, data_entry_factory):
        aware = data_entry_factory(
            game_id=1,
            slug="aware",
            completion_kwargs={"completed_at": datetime(2024, 6, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))},
        )
        naive = data_entry_factory(game_id=2, slug="naive", completion_kwargs={"completed_at": datetime(2024, 3, 1, 9, 0)})
        no_date = data_entry_factory(game_id=3, slug="no-date", completion_kwargs={"completed_at": None})
        completions_db.completions = [no_date, naive, aware]

        completions_db.commit()

        on_disk = json.loads(Path(completions_db.completions_filepath).read_text(encoding="utf-8"))
        assert [e["game"]["id"] for e in on_disk] == [1, 2, 3]

    def test_writes_indent_4_ensure_ascii_json(self, completions_db, data_entry_factory):
        completions_db.completions = [data_entry_factory(game_id=1, slug="pokemon", name="Pokémon")]

        completions_db.commit()

        raw = Path(completions_db.completions_filepath).read_text(encoding="utf-8")
        assert "Pokémon" not in raw
        assert "\\u00e9" in raw
        assert raw == json.dumps(json.loads(raw), indent=4, ensure_ascii=True)
        assert raw.startswith("[\n    {")

    def test_marks_pending_deploy_and_syncs_ssg_copy(self, completions_db, data_entry_factory):
        static_dir = Path(config.SSG_DIRECTORY) / "static"
        shutil.rmtree(static_dir)  # commit() must recreate it
        completions_db.completions = [data_entry_factory(game_id=1, slug="sync-game", name="Sync Game")]

        completions_db.commit()

        assert file_persistence.has_pending_deploy() is True
        synced = static_dir / "completions.json"
        assert synced.is_file()
        # the synced file is the trimmed public projection, not the full-fidelity store
        assert synced.read_text(encoding="utf-8") == public_completions.dump_public_completions(
            completions_db.completions
        ) + "\n"
        projected = json.loads(synced.read_text(encoding="utf-8"))
        assert projected == public_completions.project_completions(completions_db.completions)
        assert set(projected[0]["game"]) == {"slug", "name", "cover", "genres"}
        assert set(projected[0]["completion"]) == {
            "completed_at",
            "hours_played",
            "rating",
            "played_platforms",
            "all_achievements_unlocked",
            "backseat_gaming",
            "blurb",
            "blurb_author",
        }
        assert synced.read_text(encoding="utf-8") != Path(completions_db.completions_filepath).read_text(encoding="utf-8")


class TestGenerateMarkdownFiles:
    def test_clears_content_dir_writes_one_md_per_entry_syncs_and_reports_progress(self, completions_db, data_entry_factory):
        first = data_entry_factory(game_id=1, slug="first-game", name="First Game", completion_kwargs={"completed_at": datetime(2024, 1, 2)})
        second = data_entry_factory(game_id=2, slug="second-game", name="Second Game", completion_kwargs={"completed_at": datetime(2024, 2, 3)})
        completions_db.completions = [first, second]
        completions_db.commit()

        content_dir = Path(config.SSG_CONTENT_DIRECTORY)
        (content_dir / "_index.md").write_text("keep me", encoding="utf-8")
        (content_dir / "stale.md").write_text("stale", encoding="utf-8")

        calls = []
        completions_db.generate_markdown_files(lambda i, n, msg: calls.append((i, n, msg)))

        assert sorted(p.name for p in content_dir.iterdir()) == ["_index.md", "first-game.md", "second-game.md"]
        assert (content_dir / "_index.md").read_text(encoding="utf-8") == "keep me"
        assert 'title = "First Game"' in (content_dir / "first-game.md").read_text(encoding="utf-8")
        assert 'title = "Second Game"' in (content_dir / "second-game.md").read_text(encoding="utf-8")

        synced = Path(config.SSG_DIRECTORY) / "static" / "completions.json"
        assert synced.read_text(encoding="utf-8") == public_completions.dump_public_completions(
            completions_db.completions
        ) + "\n"
        assert json.loads(synced.read_text(encoding="utf-8")) == public_completions.project_completions(
            completions_db.completions
        )

        assert calls == [(0, 2, "First Game"), (1, 2, "Second Game"), (2, 2, "")]

    def test_works_without_progress_fn(self, completions_db, data_entry_factory):
        completions_db.completions = [data_entry_factory(game_id=1, slug="solo-game", name="Solo Game")]

        completions_db.generate_markdown_files()

        assert (Path(config.SSG_CONTENT_DIRECTORY) / "solo-game.md").is_file()


class TestRefreshAllIgdbGames:
    def test_refreshed_not_found_and_error_progress_messages(self, completions_db, data_entry_factory, monkeypatch):
        one = data_entry_factory(game_id=1, slug="slug-one", name="Original One")
        two = data_entry_factory(game_id=2, slug="slug-two", name="Original Two")
        three = data_entry_factory(game_id=3, slug="slug-three", name="Original Three")
        completions_db.completions = [one, two, three]

        refreshed = BaseIGDBGame(
            _id=1, slug="slug-one", name="Refreshed One", game_type=0, url="https://www.igdb.com/games/slug-one"
        )

        def fake_get_igdb_game_by_id(game_id):
            if game_id == 1:
                return refreshed
            if game_id == 2:
                return None
            raise RuntimeError("boom")

        monkeypatch.setattr(file_persistence, "get_igdb_game_by_id", fake_get_igdb_game_by_id)

        calls = []
        completions_db.refresh_all_igdb_games(lambda i, n, msg: calls.append((i, n, msg)))

        assert calls == [
            (0, 3, "Refreshing Original One..."),
            (1, 3, "Refreshed One"),
            (1, 3, "Refreshing Original Two..."),
            (2, 3, "Original Two (2) not found in IGDB."),
            (2, 3, "Refreshing Original Three..."),
            (3, 3, "Error refreshing Original Three: boom"),
        ]

        assert completions_db.get_game_by_id(1).game.name == "Refreshed One"
        assert (Path(config.SSG_CONTENT_DIRECTORY) / "slug-one.md").is_file()
        on_disk = json.loads(Path(completions_db.completions_filepath).read_text(encoding="utf-8"))
        names = {e["game"]["id"]: e["game"]["name"] for e in on_disk}
        assert names == {1: "Refreshed One", 2: "Original Two", 3: "Original Three"}

    def test_no_completions_means_no_progress_calls(self, completions_db, monkeypatch):
        monkeypatch.setattr(file_persistence, "get_igdb_game_by_id", lambda game_id: None)

        calls = []
        completions_db.refresh_all_igdb_games(lambda i, n, msg: calls.append((i, n, msg)))

        assert calls == []
