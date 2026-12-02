"""Unit tests for iplayed_cli/igdb.py — all HTTP traffic is mocked, no network."""

import time
from functools import cmp_to_key, partial

import httpx
import pytest

import igdb
from data_schema import BaseIGDBGame, BaseIGDBReference, BaseIGDBSearchResults


def make_game(name: str, **kwargs) -> BaseIGDBGame:
    defaults = {"_id": 1, "slug": "test-game", "game_type": 0, "url": "https://www.igdb.com/games/test-game"}
    defaults.update(kwargs)
    return BaseIGDBGame(name=name, **defaults)


GAME_ALPHA = {
    "_id": 123,
    "slug": "test-game",
    "name": "Test Game",
    "game_type": 0,
    "url": "https://www.igdb.com/games/test-game",
    "rating": 81.5,
    "rating_count": 42,
    "summary": "A test game.",
}
GAME_BETA = {
    "_id": 456,
    "slug": "another-game",
    "name": "Another Game",
    "game_type": 0,
    "url": "https://www.igdb.com/games/another-game",
}


@pytest.fixture
def mock_igdb_http(monkeypatch):
    """Patch httpx.Client/httpx.AsyncClient so igdb builds them with a MockTransport.

    Returns an installer: call it with the JSON list the /games endpoint should
    return, and it yields the list of requests seen by the mock transport.
    """
    seen = []
    state = {"games": []}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "id.twitch.tv":
            return httpx.Response(
                200, json={"access_token": "mock-token", "expires_in": 3600, "token_type": "bearer"}
            )
        if request.url.path.endswith("/games/count"):
            return httpx.Response(200, json={"count": 477})
        body = request.content.decode("utf-8")
        if "where id = 99999" in body:
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=state["games"])

    real_client = httpx.Client
    real_async_client = httpx.AsyncClient

    def install(games_payload):
        state["games"] = games_payload
        monkeypatch.setattr(
            igdb.httpx,
            "Client",
            lambda *args, **kwargs: real_client(*args, transport=httpx.MockTransport(handler), **kwargs),
        )
        monkeypatch.setattr(
            igdb.httpx,
            "AsyncClient",
            lambda *args, **kwargs: real_async_client(*args, transport=httpx.MockTransport(handler), **kwargs),
        )
        return seen

    return install


class TestLevenshteinDistance:
    @pytest.mark.parametrize(
        "a,b,expected",
        [
            ("", "", 0),
            ("abc", "abc", 0),
            ("", "abc", 3),
            ("abc", "", 3),
            ("abc", "abd", 1),  # replace
            ("abc", "abcd", 1),  # insert
            ("abcd", "abc", 1),  # delete
            ("kitten", "sitting", 3),
            ("flaw", "lawn", 2),
        ],
    )
    def test_known_values(self, a, b, expected):
        assert igdb.levenshtein_distance(a, b) == expected
        assert igdb.levenshtein_distance(b, a) == expected  # symmetric


class TestComputeRank:
    def test_exact_match_case_insensitive_is_zero(self):
        assert igdb.compute_rank("Test Game", make_game("test game")) == 0
        assert igdb.compute_rank("TEST GAME", make_game("Test Game")) == 0

    def test_rank_is_100_minus_levenshtein(self):
        assert igdb.compute_rank("abc", make_game("abd")) == 99
        assert igdb.compute_rank("abc", make_game("abxy")) == 98

    def test_penalties_for_summary_rating_rating_count_dlcs(self):
        dlc = BaseIGDBReference(_id=1, name="Some DLC")
        assert igdb.compute_rank("abc", make_game("abd")) == 99
        assert igdb.compute_rank("abc", make_game("abd", summary="s")) == 98
        assert igdb.compute_rank("abc", make_game("abd", rating=80.0)) == 98
        assert igdb.compute_rank("abc", make_game("abd", rating_count=10)) == 98
        assert igdb.compute_rank("abc", make_game("abd", dlcs=[dlc])) == 98
        assert (
            igdb.compute_rank("abc", make_game("abd", summary="s", rating=80.0, rating_count=10, dlcs=[dlc])) == 95
        )

    def test_exact_match_short_circuits_penalties(self):
        dlc = BaseIGDBReference(_id=1, name="Some DLC")
        game = make_game("abc", summary="s", rating=80.0, rating_count=10, dlcs=[dlc])
        assert igdb.compute_rank("abc", game) == 0


class TestCompare:
    def test_orders_by_rank_exact_match_first(self):
        exact = make_game("abc")
        other = make_game("abd")
        assert igdb.compare("abc", exact, other) == -1
        assert igdb.compare("abc", other, exact) == 1
        assert igdb.compare("abc", other, make_game("abxy")) == 1  # rank 99 vs 98

    def test_equal_ranks_tie_break_rating_count_number_before_none(self):
        with_count = make_game("Same Name", rating_count=5)
        without_count = make_game("Same Name", rating_count=None)
        assert igdb.compare("q", with_count, without_count) == -1
        assert igdb.compare("q", without_count, with_count) == 1

    def test_equal_ranks_tie_break_between_numbers(self):
        five = make_game("Same Name", rating_count=5)
        hundred = make_game("Same Name", rating_count=100)
        assert igdb.compare("q", five, hundred) == -1
        assert igdb.compare("q", hundred, five) == 1

    def test_equal_everything_is_zero(self):
        assert igdb.compare("q", make_game("Same Name"), make_game("Same Name")) == 0

    def test_sorted_orders_results(self):
        none = make_game("Same Name", rating_count=None)
        hundred = make_game("Same Name", rating_count=100)
        five = make_game("Same Name", rating_count=5)
        ordered = sorted([none, hundred, five], key=cmp_to_key(partial(igdb.compare, "q")))
        assert [g.rating_count for g in ordered] == [5, 100, None]


class TestPayloadsAndUrls:
    def test_payload_for_search_appends_search_limit_offset(self):
        client = igdb.IGDBClient("cid", "secret")
        payload = client.payload_for_search("mario", 30, 0)
        assert payload.startswith(client.base_payload)
        assert payload.endswith('search "mario"; limit 30; offset 0;')

    def test_payload_for_search_custom_limit_offset(self):
        client = igdb.IGDBClient("cid", "secret")
        assert client.payload_for_search("zelda", 5, 10).endswith('search "zelda"; limit 5; offset 10;')

    def test_payload_for_id_appends_where(self):
        client = igdb.IGDBClient("cid", "secret")
        payload = client.payload_for_id(123)
        assert payload.startswith(client.base_payload)
        assert payload.endswith("where id = 123;")

    def test_build_url_encodes_query_params(self):
        client = igdb.IGDBClient("cid", "secret")
        url = client.build_url("https://api.igdb.com/v4", "/games", {"a": "b c", "q": 'x"y'})
        assert url == "https://api.igdb.com/v4/games?a=b+c&q=x%22y"

    def test_build_url_empty_params_omits_question_mark(self):
        client = igdb.IGDBClient("cid", "secret")
        assert client.build_url("https://base", "/uri", {}) == "https://base/uri"


class TestAuth:
    def test_auth_token_refreshes_once_then_reuses_while_valid(self, monkeypatch):
        client = igdb.IGDBClient("cid", "secret")
        refresh_calls = []

        def fake_refresh(self):
            refresh_calls.append(1)
            return {
                "access_token": f"token-{len(refresh_calls)}",
                "expires_in": 3600,
                "expires_at": time.time() + 3600,
            }

        monkeypatch.setattr(igdb.IGDBClient, "refresh_access_token", fake_refresh)

        assert client.auth is None
        assert not client.auth_valid()
        assert client.auth_token() == "token-1"
        assert client.auth_valid()
        assert client.auth_token() == "token-1"  # reused, no second refresh
        assert len(refresh_calls) == 1

    def test_auth_token_refreshes_after_expiry(self, monkeypatch):
        client = igdb.IGDBClient("cid", "secret")
        refresh_calls = []

        def fake_refresh(self):
            refresh_calls.append(1)
            return {
                "access_token": f"token-{len(refresh_calls)}",
                "expires_in": 3600,
                "expires_at": time.time() + 3600,
            }

        monkeypatch.setattr(igdb.IGDBClient, "refresh_access_token", fake_refresh)

        assert client.auth_token() == "token-1"
        client.auth["expires_at"] = time.time() - 1  # force expiry
        assert not client.auth_valid()
        assert client.auth_token() == "token-2"
        assert len(refresh_calls) == 2

    def test_refresh_access_token_over_mock_http(self, mock_igdb_http):
        seen = mock_igdb_http([])
        client = igdb.IGDBClient("cid", "secret")

        before = time.time()
        auth = client.refresh_access_token()
        after = time.time()

        assert auth["access_token"] == "mock-token"
        assert auth["expires_in"] == 3600
        assert before + 3600 <= auth["expires_at"] <= after + 3600
        assert client.auth is auth
        assert client.auth_valid()
        assert client.auth_token() == "mock-token"

        auth_request = seen[0]
        assert auth_request.url.host == "id.twitch.tv"
        assert "client_id=cid" in str(auth_request.url)
        assert "client_secret=secret" in str(auth_request.url)
        assert "grant_type=client_credentials" in str(auth_request.url)


class TestClientEndpoints:
    async def test_game_search_validates_and_sorts_results(self, mock_igdb_http):
        seen = mock_igdb_http([GAME_BETA, GAME_ALPHA])  # exact match listed second on purpose
        client = igdb.IGDBClient("test-client-id", "test-client-secret")

        results = await client.game_search("test game")

        assert isinstance(results, BaseIGDBSearchResults)
        assert results.limit == 30
        assert results.offset == 0
        assert all(isinstance(game, BaseIGDBGame) for game in results.results)
        # exact (case-insensitive) match ranks first
        assert [game.name for game in results.results] == ["Test Game", "Another Game"]
        assert results.results[0].id == 123
        assert results.results[0].rating == 81.5

        game_request = [r for r in seen if r.url.path == "/v4/games"][0]
        assert game_request.headers["Client-ID"] == "test-client-id"
        assert game_request.headers["Authorization"] == "Bearer mock-token"
        assert 'search "test game"; limit 30; offset 0;' in game_request.content.decode("utf-8")

    async def test_game_search_custom_limit_and_offset(self, mock_igdb_http):
        mock_igdb_http([GAME_ALPHA])
        client = igdb.IGDBClient("cid", "secret")

        results = await client.game_search("mario", offset=10, limit=5)

        assert results.limit == 5
        assert results.offset == 10
        assert [game.id for game in results.results] == [123]

    def test_game_by_id_returns_validated_game(self, mock_igdb_http):
        seen = mock_igdb_http([GAME_ALPHA])
        client = igdb.IGDBClient("cid", "secret")

        game = client.game_by_id(123)

        assert isinstance(game, BaseIGDBGame)
        assert game.id == 123
        assert game.slug == "test-game"
        assert game.name == "Test Game"
        assert game.rating_count == 42

        game_request = [r for r in seen if r.url.path == "/v4/games"][0]
        assert "where id = 123;" in game_request.content.decode("utf-8")
        assert game_request.headers["Authorization"] == "Bearer mock-token"

    def test_game_by_id_returns_none_for_empty_result_list(self, mock_igdb_http):
        mock_igdb_http([GAME_ALPHA])
        client = igdb.IGDBClient("cid", "secret")

        assert client.game_by_id(99999) is None

    async def test_games_count(self, mock_igdb_http):
        seen = mock_igdb_http([])
        client = igdb.IGDBClient("cid", "secret")

        count = await client.games_count()

        assert count == 477
        count_request = [r for r in seen if r.url.path == "/v4/games/count"][0]
        assert count_request.headers["Client-ID"] == "cid"
        assert count_request.headers["Authorization"] == "Bearer mock-token"
