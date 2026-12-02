"""Shared pytest scaffolding for the iplayed test suite.

This module runs before any test module is imported, so the environment and
``sys.path`` setup below happens before any project module (which reads env
vars and relative paths at import time) is loaded.
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
IPLAYED_CLI_DIR = REPO_ROOT / "iplayed_cli"

# iplayed_cli/config.py reads these via os.environ[...] at import time and
# load_dotenv() does not override variables that are already set, so dummy
# values must be in place before any project module is imported. Tests never
# depend on the values of the real .env file.
os.environ.setdefault("IGDB_CLIENT_ID", "test-igdb-client-id")
os.environ.setdefault("IGDB_CLIENT_SECRET", "test-igdb-client-secret")
os.environ.setdefault("SSG_DIRECTORY", "./tests/.test_ssg")
os.environ.setdefault("SSG_CONTENT_DIRECTORY", "./tests/.test_ssg/content/games")

# iplayed_cli modules use flat imports (import config, from data_schema import
# ...), so iplayed_cli/ must be on sys.path before tests import them.
if str(IPLAYED_CLI_DIR) not in sys.path:
    sys.path.insert(0, str(IPLAYED_CLI_DIR))

# The repo-root main.py is imported by tests as a top-level module as well.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def data_entry_factory():
    """Build a minimal valid DataEntry (BaseIGDBGame + PersonalCompletion).

    BaseIGDBGame requires _id, slug, name, game_type and url; cover,
    platforms, genres and dlcs may be empty or omitted.
    """
    from data_schema import BaseIGDBGame, DataEntry, PersonalCompletion

    def _make_data_entry(
        game_id: int = 1,
        slug: str = "test-game",
        name: str = "Test Game",
        game_kwargs: dict | None = None,
        completion_kwargs: dict | None = None,
    ) -> DataEntry:
        game_kwargs = dict(game_kwargs or {})
        game = BaseIGDBGame(
            _id=game_id,
            slug=slug,
            name=name,
            game_type=0,
            url=f"https://www.igdb.com/games/{slug}",
            **game_kwargs,
        )
        completion_kwargs = {
            "completed_at": datetime(2024, 1, 1, 12, 0, 0),
            "hours_played": 1.0,
            **(completion_kwargs or {}),
        }
        completion = PersonalCompletion(**completion_kwargs)
        return DataEntry(game=game, completion=completion)

    return _make_data_entry


@pytest.fixture
def write_completions():
    """Return a helper that serializes entries into <directory>/completions.json."""

    def _write_completions(directory: Path | str, entries: list) -> Path:
        path = Path(directory) / "completions.json"
        payload = [entry.model_dump(mode="json") for entry in entries]
        path.write_text(json.dumps(payload, indent=4, ensure_ascii=True), encoding="utf-8")
        return path

    return _write_completions


@pytest.fixture
def completions_db(tmp_path, monkeypatch, write_completions):
    """Return a CompletionsDatabase backed by tmp paths instead of the repo data.

    Imports file_persistence (its module-level CompletionsDatabase reads
    ./iplayed_cli/data/completions.json relative to the repo root, which is the
    documented way to run pytest), then repoints the returned instance at a tmp
    completions.json and redirects all write locations (pending-deploy marker,
    SSG directory and SSG content directory) into tmp_path.
    """
    import config
    import file_persistence

    ssg_directory = tmp_path / "iplayed_ssg"
    content_directory = ssg_directory / "content" / "games"
    content_directory.mkdir(parents=True)
    (ssg_directory / "static").mkdir(parents=True)

    monkeypatch.setattr(config, "SSG_DIRECTORY", str(ssg_directory))
    monkeypatch.setattr(config, "SSG_CONTENT_DIRECTORY", str(content_directory))
    monkeypatch.setattr(file_persistence.config, "SSG_DIRECTORY", str(ssg_directory))
    monkeypatch.setattr(file_persistence.config, "SSG_CONTENT_DIRECTORY", str(content_directory))
    monkeypatch.setattr(file_persistence, "PENDING_DEPLOY_FILE", str(tmp_path / ".pending_deploy"))

    completions_path = write_completions(tmp_path, [])
    db = file_persistence.CompletionsDatabase.__new__(file_persistence.CompletionsDatabase)
    db.completions_filepath = str(completions_path)
    db.completions = db.read_completions_file()
    return db
