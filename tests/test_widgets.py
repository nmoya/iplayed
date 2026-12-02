"""Pilot-driven UI tests for the iplayed_cli widgets.

Every widget is mounted in a minimal Textual app and driven through
``async with app.run_test() as pilot:``. No network access happens here:
the HowLongToBeat client is monkeypatched in the importing module
(``widgets.hours_played_input``), as recommended for this codebase.
"""

from datetime import datetime

from textual.app import App, ComposeResult
from textual.coordinate import Coordinate
from textual.widgets import Input, SelectionList

import widgets.hours_played_input as hours_played_module
from data_schema import BaseIGDBPlatform, BaseIGDBReference
from widgets.date_picker import DatePicker
from widgets.game_data_table import CompletionsTable, SortType
from widgets.hours_played_input import HoursPlayedInput
from widgets.platform_picker import CheckboxInput
from widgets.star_rating_bar import StarRating


class WidgetApp(App):
    """Minimal app mounting a single widget under test."""

    def __init__(self, widget):
        super().__init__()
        self._widget = widget
        self.selected_ratings: list[int] = []

    def compose(self) -> ComposeResult:
        yield self._widget

    def on_star_rating_rating_selected(self, event: StarRating.RatingSelected) -> None:
        self.selected_ratings.append(event.rating)


def _stars(widget: StarRating) -> list:
    return list(widget.query(".star"))


class TestStarRating:
    async def test_initial_state_without_rating(self):
        app = WidgetApp(StarRating("Rate this", rating=None, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            assert widget.rating == 0
            assert widget.cursor_index == 0
            assert widget.value == 0
            assert not any(star.has_class("selected") for star in _stars(widget))

    async def test_initial_state_with_rating(self):
        app = WidgetApp(StarRating("Rate this", rating=3, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            assert widget.rating == 3
            assert widget.cursor_index == 3
            assert widget.value == 3
            selected = [star for star in _stars(widget) if star.has_class("selected")]
            assert len(selected) == 3

    async def test_left_clamps_at_zero(self):
        app = WidgetApp(StarRating("Rate this", rating=2, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            widget.focus()
            await pilot.pause()
            await pilot.press("left", "left", "left", "left")
            assert widget.cursor_index == 0
            assert widget.value == 0

    async def test_right_clamps_at_max_stars(self):
        app = WidgetApp(StarRating("Rate this", rating=None, max_stars=3))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            widget.focus()
            await pilot.pause()
            await pilot.press("right", "right", "right", "right", "right")
            assert widget.cursor_index == 3
            assert widget.value == 3

    async def test_hovered_classes_follow_cursor_while_focused(self):
        app = WidgetApp(StarRating("Rate this", rating=None, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            widget.focus()
            await pilot.pause()
            await pilot.press("right", "right")
            hovered = [i for i, star in enumerate(_stars(widget), start=1) if star.has_class("hovered")]
            assert hovered == [1, 2]

    async def test_enter_sets_rating_updates_classes_and_posts_message(self):
        app = WidgetApp(StarRating("Rate this", rating=1, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            widget.focus()
            await pilot.pause()
            await pilot.press("right", "right", "enter")
            assert widget.rating == 3
            assert widget.value == 3
            assert app.selected_ratings == [3]
            selected = [i for i, star in enumerate(_stars(widget), start=1) if star.has_class("selected")]
            hovered = [i for i, star in enumerate(_stars(widget), start=1) if star.has_class("hovered")]
            assert selected == [1, 2, 3]
            assert hovered == [1, 2, 3]

    async def test_space_also_confirms_rating(self):
        app = WidgetApp(StarRating("Rate this", rating=None, max_stars=5))
        async with app.run_test() as pilot:
            widget = app.query_one(StarRating)
            widget.focus()
            await pilot.pause()
            await pilot.press("right", "right", "space")
            assert widget.rating == 2
            assert widget.value == 2
            assert app.selected_ratings == [2]


class _FakeHLTBResult:
    """Mimics the attributes of howlongtobeatpy entries used by the widget."""

    def __init__(self, similarity: float, main_story: float):
        self.similarity = similarity
        self.main_story = main_story


class TestHoursPlayedInput:
    async def test_value_parses_inner_input_as_float(self):
        app = WidgetApp(HoursPlayedInput(default=0))
        async with app.run_test() as pilot:
            widget = app.query_one(HoursPlayedInput)
            input_field = widget.query_one(Input)
            input_field.value = "12.5"
            assert widget.value == 12.5
            input_field.value = "abc"
            assert widget.value == 0.0
            input_field.value = ""
            assert widget.value == 0.0

    async def test_hltb_button_is_noop_without_game_name(self, monkeypatch):
        instantiations = []

        class SpyHLTB:
            def __init__(self, *args, **kwargs):
                instantiations.append(True)

            def search(self, game_name):
                raise AssertionError("search must not be called without a game name")

        monkeypatch.setattr(hours_played_module, "HowLongToBeat", SpyHLTB)
        app = WidgetApp(HoursPlayedInput(default=7.0))
        async with app.run_test() as pilot:
            widget = app.query_one(HoursPlayedInput)
            await pilot.click("#default_hours")
            await pilot.pause()
            assert instantiations == []
            assert widget.query_one(Input).value == "7.0"
            assert widget.value == 7.0

    async def test_hltb_button_swallows_search_exceptions(self, monkeypatch):
        class FailingHLTB:
            def search(self, game_name):
                raise RuntimeError("HLTB is unreachable")

        monkeypatch.setattr(hours_played_module, "HowLongToBeat", FailingHLTB)
        app = WidgetApp(HoursPlayedInput(default=3.0, game_name="Some Game"))
        async with app.run_test() as pilot:
            widget = app.query_one(HoursPlayedInput)
            await pilot.click("#default_hours")
            await pilot.pause()
            assert widget.query_one(Input).value == "3.0"
            assert widget.value == 3.0

    async def test_hltb_button_uses_highest_similarity_result(self, monkeypatch):
        results = [
            _FakeHLTBResult(similarity=0.5, main_story=10.0),
            _FakeHLTBResult(similarity=0.95, main_story=25.5),
            _FakeHLTBResult(similarity=0.7, main_story=99.0),
        ]

        class FakeHLTB:
            def search(self, game_name):
                return results

        monkeypatch.setattr(hours_played_module, "HowLongToBeat", FakeHLTB)
        app = WidgetApp(HoursPlayedInput(default=3.0, game_name="Some Game"))
        async with app.run_test() as pilot:
            widget = app.query_one(HoursPlayedInput)
            await pilot.click("#default_hours")
            await pilot.pause()
            assert widget.query_one(Input).value == "25.5"
            assert widget.value == 25.5

    async def test_hltb_button_ignores_empty_results(self, monkeypatch):
        class EmptyHLTB:
            def search(self, game_name):
                return []

        monkeypatch.setattr(hours_played_module, "HowLongToBeat", EmptyHLTB)
        app = WidgetApp(HoursPlayedInput(default=3.0, game_name="Some Game"))
        async with app.run_test() as pilot:
            widget = app.query_one(HoursPlayedInput)
            await pilot.click("#default_hours")
            await pilot.pause()
            assert widget.query_one(Input).value == "3.0"


class TestDatePicker:
    async def test_none_default_yields_none_value(self):
        app = WidgetApp(DatePicker("Completion date", default_date=None))
        async with app.run_test() as pilot:
            widget = app.query_one(DatePicker)
            assert widget.query_one("#day", Input).value == ""
            assert widget.query_one("#month", Input).value == ""
            assert widget.query_one("#year", Input).value == ""
            assert widget.value is None

    async def test_default_date_prefills_inputs(self):
        app = WidgetApp(DatePicker("Completion date", default_date=datetime(2024, 3, 9)))
        async with app.run_test() as pilot:
            widget = app.query_one(DatePicker)
            assert widget.query_one("#day", Input).value == "9"
            assert widget.query_one("#month", Input).value == "3"
            assert widget.query_one("#year", Input).value == "2024"
            assert widget.value == datetime(2024, 3, 9)

    async def test_value_is_assembled_from_day_month_year_inputs(self):
        app = WidgetApp(DatePicker("Completion date", default_date=None))
        async with app.run_test() as pilot:
            widget = app.query_one(DatePicker)
            widget.query_one("#day", Input).value = "15"
            widget.query_one("#month", Input).value = "6"
            widget.query_one("#year", Input).value = "2023"
            assert widget.value == datetime(2023, 6, 15)

    async def test_incomplete_date_returns_none(self):
        app = WidgetApp(DatePicker("Completion date", default_date=None))
        async with app.run_test() as pilot:
            widget = app.query_one(DatePicker)
            widget.query_one("#day", Input).value = "15"
            assert widget.value is None


def _platform_options() -> list[BaseIGDBPlatform]:
    return [
        BaseIGDBPlatform(_id=6, name="PC (Microsoft Windows)"),
        BaseIGDBPlatform(_id=167, name="PlayStation 5"),
    ]


class TestCheckboxInput:
    async def test_is_selected_by_option_id_and_selected_names(self):
        options = _platform_options()
        selected = [BaseIGDBReference(_id=167, name="PlayStation 5")]
        app = WidgetApp(CheckboxInput("Platforms", options, selected, id="platforms"))
        async with app.run_test() as pilot:
            widget = app.query_one(CheckboxInput)
            assert not widget.is_selected(options[0])
            assert widget.is_selected(options[1])
            assert widget.selected == ["PlayStation 5"]

    async def test_space_toggles_options_in_the_selection_list(self):
        options = _platform_options()
        selected = [BaseIGDBReference(_id=167, name="PlayStation 5")]
        app = WidgetApp(CheckboxInput("Platforms", options, selected, id="platforms"))
        async with app.run_test() as pilot:
            widget = app.query_one(CheckboxInput)
            selection_list = widget.query_one(SelectionList)
            selection_list.focus()
            await pilot.pause()
            await pilot.press("space")  # toggle the first option (PC) on
            assert sorted(widget.selected) == ["PC (Microsoft Windows)", "PlayStation 5"]
            await pilot.press("down", "space")  # move to PlayStation 5 and toggle it off
            assert widget.selected == ["PC (Microsoft Windows)"]


def _sortable_entries(data_entry_factory) -> list:
    return [
        data_entry_factory(
            game_id=1,
            slug="zelda",
            name="Zelda",
            completion_kwargs={"rating": 9.0, "hours_played": 10.0, "completed_at": datetime(2024, 1, 1)},
        ),
        data_entry_factory(
            game_id=2,
            slug="mario",
            name="Mario",
            completion_kwargs={"rating": 5.0, "hours_played": 50.0, "completed_at": datetime(2023, 6, 15)},
        ),
        data_entry_factory(
            game_id=3,
            slug="asteroids",
            name="asteroids",
            completion_kwargs={"rating": None, "hours_played": 30.0, "completed_at": datetime(2022, 12, 31)},
        ),
    ]


def _row_keys(table: CompletionsTable) -> list:
    return [
        table.table.coordinate_to_cell_key(Coordinate(row=row, column=0)).row_key.value
        for row in range(table.table.row_count)
    ]


class TestGameDataTableSorting:
    async def test_sort_by_name_and_reverse_toggle(self, data_entry_factory):
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(_sortable_entries(data_entry_factory))
            table.action_sort_by_name()
            assert [entry.game.name for entry in table.data] == ["asteroids", "Mario", "Zelda"]
            assert table.last_sort_type is SortType.NAME
            assert table.last_sort_reverse is False
            assert _row_keys(table) == [3, 2, 1]
            table.action_sort_by_name()
            assert [entry.game.name for entry in table.data] == ["Zelda", "Mario", "asteroids"]
            assert table.last_sort_reverse is True
            assert _row_keys(table) == [1, 2, 3]

    async def test_sort_by_rating_starts_reversed(self, data_entry_factory):
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(_sortable_entries(data_entry_factory))
            table.action_sort_by_rating()
            assert [entry.game.id for entry in table.data] == [1, 2, 3]  # 9, 5, None->0
            assert table.last_sort_type is SortType.RATING
            assert table.last_sort_reverse is True
            assert _row_keys(table) == [1, 2, 3]
            table.action_sort_by_rating()
            assert [entry.game.id for entry in table.data] == [3, 2, 1]
            assert table.last_sort_reverse is False

    async def test_sort_by_completion_date_starts_reversed(self, data_entry_factory):
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(_sortable_entries(data_entry_factory))
            table.action_sort_by_completion_date()
            # newest first: 2024-01-01, 2023-06-15, 2022-12-31
            assert [entry.game.id for entry in table.data] == [1, 2, 3]
            assert table.last_sort_type is SortType.COMPLETION_DATE
            assert table.last_sort_reverse is True
            table.action_sort_by_completion_date()
            assert [entry.game.id for entry in table.data] == [3, 2, 1]
            assert table.last_sort_reverse is False

    async def test_sort_by_hours_played_starts_reversed(self, data_entry_factory):
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(_sortable_entries(data_entry_factory))
            table.action_sort_by_hours_played()
            # most hours first: 50, 30, 10
            assert [entry.game.id for entry in table.data] == [2, 3, 1]
            assert table.last_sort_type is SortType.HOURS_PLAYED
            assert table.last_sort_reverse is True
            assert _row_keys(table) == [2, 3, 1]
            table.action_sort_by_hours_played()
            assert [entry.game.id for entry in table.data] == [1, 3, 2]
            assert table.last_sort_reverse is False

    async def test_switching_sort_type_resets_reverse_to_initial(self, data_entry_factory):
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(_sortable_entries(data_entry_factory))
            table.action_sort_by_name()
            table.action_sort_by_name()  # now reversed
            assert table.last_sort_reverse is True
            table.action_sort_by_rating()  # different sort type -> initial reverse (True)
            assert table.last_sort_type is SortType.RATING
            assert table.last_sort_reverse is True
            assert [entry.game.id for entry in table.data] == [1, 2, 3]

    async def test_get_selected_entry_returns_entry_under_cursor(self, data_entry_factory):
        entries = _sortable_entries(data_entry_factory)
        app = WidgetApp(CompletionsTable(id="completions"))
        async with app.run_test() as pilot:
            table = app.query_one(CompletionsTable)
            table.load(entries)
            assert table.get_selected_entry() is entries[0]
