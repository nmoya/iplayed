"""Smoke test proving the pytest scaffolding (conftest, fixtures, sys.path) works."""


def test_utils_importable():
    import utils

    assert utils.humanize_hours(2.5) == "2 hours"
    assert utils.humanize_hours(None) == "N/A"


def test_data_entry_factory(data_entry_factory):
    entry = data_entry_factory(game_id=42, slug="smoke-test-game", name="Smoke Test Game")

    assert entry.game.id == 42
    assert entry.game.slug == "smoke-test-game"
    assert entry.game.name == "Smoke Test Game"
    assert entry.game.url == "https://www.igdb.com/games/smoke-test-game"
    assert entry.completion is not None
    assert entry.completion.completed_at is not None

    payload = entry.model_dump(mode="json")
    assert payload["game"]["id"] == 42
    assert payload["completion"]["hours_played"] == 1.0
