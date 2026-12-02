"""Pilot-driven UI tests for the key iplayed screens (main menu, data entry).

Screens are mounted in minimal Textual apps and driven through
``async with app.run_test() as pilot:``. Persistence is isolated by
monkeypatching the names in the importing modules
(``screens.main_menu_screen.has_pending_deploy`` and
``screens.data_entry_screen.completions_db``).
"""

import asyncio
from datetime import datetime
from unittest.mock import MagicMock

from textual.app import App
from textual.containers import VerticalScroll
from textual.widgets import Input, SelectionList

import screens.data_entry_screen as data_entry_screen_module
import screens.main_menu_screen as main_menu_screen_module
from data_schema import BaseIGDBPlatform, BaseIGDBReference
from screens.completions_screen import CompletionsScreen
from screens.config_review_screen import ConfigurationRevisionScreen
from screens.data_entry_screen import DataEntryScreen
from screens.deploy_prompt_screen import DeployPromptScreen
from screens.generation_screen import GenerationScreen
from screens.main_menu_screen import MainMenuScreen
from widgets.hours_played_input import HoursPlayedInput
from widgets.platform_picker import CheckboxInput
from widgets.star_rating_bar import StarRating
from widgets.text_input import TextInput


class MenuApp(App):
    """Minimal app that opens straight into the main menu."""

    def on_mount(self) -> None:
        self.push_screen(MainMenuScreen())


async def _wait_for_exit(app: App, timeout: float = 5.0) -> bool:
    """Wait until the app processes its exit request (``App.exit``)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if app._exit:
            return True
        await asyncio.sleep(0.02)
    return app._exit


class TestMainMenuScreen:
    async def test_key_1_pushes_completions_screen(self):
        app = MenuApp()
        async with app.run_test() as pilot:
            await pilot.press("1")
            await pilot.pause()
            assert isinstance(app.screen, CompletionsScreen)

    async def test_key_2_pushes_configuration_revision_screen(self):
        app = MenuApp()
        async with app.run_test() as pilot:
            await pilot.press("2")
            await pilot.pause()
            assert isinstance(app.screen, ConfigurationRevisionScreen)

    async def test_key_3_pushes_generation_screen(self):
        app = MenuApp()
        async with app.run_test() as pilot:
            await pilot.press("3")
            await pilot.pause()
            assert isinstance(app.screen, GenerationScreen)

    async def test_escape_without_pending_deploy_exits_app(self, monkeypatch):
        monkeypatch.setattr(main_menu_screen_module, "has_pending_deploy", lambda: False)
        app = MenuApp()
        async with app.run_test() as pilot:
            await pilot.press("escape")
            assert await _wait_for_exit(app)

    async def test_escape_with_pending_deploy_pushes_prompt_and_exits_after_callback(self, monkeypatch):
        monkeypatch.setattr(main_menu_screen_module, "has_pending_deploy", lambda: True)
        app = MenuApp()
        async with app.run_test() as pilot:
            await pilot.press("escape")
            await pilot.pause()
            # the deploy prompt is on top of the main menu, and the app keeps running
            assert isinstance(app.screen, DeployPromptScreen)
            assert any(isinstance(screen, MainMenuScreen) for screen in app.screen_stack)
            assert not app._exit
            # postponing from the prompt dismisses it, which runs the quit callback
            await pilot.press("escape")
            assert await _wait_for_exit(app)


def _entry_with_content(data_entry_factory):
    """A DataEntry with platforms, DLCs and a mostly-filled completion."""
    platforms = [
        BaseIGDBPlatform(_id=6, name="PC (Microsoft Windows)"),
        BaseIGDBPlatform(_id=167, name="PlayStation 5"),
    ]
    dlcs = [
        BaseIGDBReference(_id=101, name="DLC One"),
        BaseIGDBReference(_id=102, name="DLC Two"),
    ]
    return data_entry_factory(
        game_id=42,
        slug="test-game",
        name="Test Game",
        game_kwargs={"platforms": platforms, "dlcs": dlcs},
        completion_kwargs={
            "completed_at": datetime(2024, 5, 10, 20, 30),
            "hours_played": 12.0,
            "played_platforms": [BaseIGDBReference(_id=6, name="PC (Microsoft Windows)")],
            "played_dlcs": [BaseIGDBReference(_id=101, name="DLC One")],
            "all_achievements_unlocked": True,
            "backseat_gaming": False,
            "comments": "original comment",
            "blurb": "original blurb",
            "blurb_author": "Original Author",
            "rating": 4,
        },
    )


class EntryApp(App):
    """Minimal app that opens the data entry screen for one entry."""

    def __init__(self, entry):
        super().__init__()
        self.entry = entry
        self.dismissed: list = []

    def on_mount(self) -> None:
        self.push_screen(DataEntryScreen(data=self.entry), self.dismissed.append)


class TestDataEntryScreen:
    async def test_save_builds_expected_completion_and_dismisses(self, data_entry_factory, monkeypatch):
        entry = _entry_with_content(data_entry_factory)
        db = MagicMock()
        monkeypatch.setattr(data_entry_screen_module, "completions_db", db)
        app = EntryApp(entry)
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DataEntryScreen)

            # toggle PlayStation 5 on in the platforms list
            platforms_list = screen.query_one("#platforms", CheckboxInput).query_one(SelectionList)
            platforms_list.focus()
            await pilot.press("down", "space")
            # toggle Backseat Gaming on in the details list
            details_list = screen.query_one("#details", CheckboxInput).query_one(SelectionList)
            details_list.focus()
            await pilot.press("down", "space")
            # toggle DLC Two on in the DLCs list
            dlcs_list = screen.query_one("#dlcs", CheckboxInput).query_one(SelectionList)
            dlcs_list.focus()
            await pilot.press("down", "space")
            # move the rating cursor from 4 to 7 and confirm with enter
            await pilot.press("r", "right", "right", "right", "enter")

            # edit the remaining widgets
            screen.query_one("#day", Input).value = "3"
            screen.query_one("#month", Input).value = "7"
            screen.query_one("#year", Input).value = "2025"
            screen.query_one("#hours_played", HoursPlayedInput).query_one(Input).value = "42.5"
            screen.query_one("#comments", TextInput).query_one(Input).value = "updated comment"
            screen.query_one("#blurb-blurb", TextInput).query_one(Input).value = "new blurb"
            screen.query_one("#blurb-author", TextInput).query_one(Input).value = "New Author"

            # scroll the form so the button row is visible, then click Save
            screen.query_one(VerticalScroll).scroll_end(animate=False)
            await pilot.pause()
            await pilot.click("#save")
            await pilot.pause()

            db.add_or_update_completion.assert_called_once()
            saved = db.add_or_update_completion.call_args.args[0]
            assert saved.game == entry.game
            completion = saved.completion
            assert completion.played_platforms == [
                BaseIGDBReference(_id=6, name="PC (Microsoft Windows)"),
                BaseIGDBReference(_id=167, name="PlayStation 5"),
            ]
            assert completion.played_dlcs == [
                BaseIGDBReference(_id=101, name="DLC One"),
                BaseIGDBReference(_id=102, name="DLC Two"),
            ]
            assert completion.all_achievements_unlocked is True
            assert completion.backseat_gaming is True
            assert completion.completed_at == datetime(2025, 7, 3)
            assert completion.hours_played == 42.5
            assert completion.rating == 7
            assert completion.comments == "updated comment"
            assert completion.blurb == "new blurb"
            assert completion.blurb_author == "New Author"
            assert completion.is_favorite is False
            # the screen dismisses with the saved entry
            assert app.dismissed == [saved]

    async def test_delete_calls_db_and_dismisses_with_game_id(self, data_entry_factory, monkeypatch):
        entry = _entry_with_content(data_entry_factory)
        db = MagicMock()
        monkeypatch.setattr(data_entry_screen_module, "completions_db", db)
        app = EntryApp(entry)
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            # scroll the form so the button row is visible, then click Delete
            screen.query_one(VerticalScroll).scroll_end(animate=False)
            await pilot.pause()
            await pilot.click("#delete")
            await pilot.pause()
            db.delete_completion.assert_called_once_with(entry.game.id)
            db.add_or_update_completion.assert_not_called()
            assert app.dismissed == [entry.game.id]

    async def test_ctrl_s_saves_like_the_save_button(self, data_entry_factory, monkeypatch):
        entry = _entry_with_content(data_entry_factory)
        db = MagicMock()
        monkeypatch.setattr(data_entry_screen_module, "completions_db", db)
        app = EntryApp(entry)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("ctrl+s")
            await pilot.pause()
            db.add_or_update_completion.assert_called_once()
            saved = db.add_or_update_completion.call_args.args[0]
            # untouched widgets round-trip the original completion values
            completion = saved.completion
            assert completion.played_platforms == [BaseIGDBReference(_id=6, name="PC (Microsoft Windows)")]
            assert completion.played_dlcs == [BaseIGDBReference(_id=101, name="DLC One")]
            assert completion.all_achievements_unlocked is True
            assert completion.backseat_gaming is False
            assert completion.completed_at == datetime(2024, 5, 10)  # date picker drops the time
            assert completion.hours_played == 12.0
            assert completion.rating == 4
            assert completion.comments == "original comment"
            assert completion.blurb == "original blurb"
            assert completion.blurb_author == "Original Author"
            assert app.dismissed == [saved]

    async def test_focus_shortcuts_move_focus_between_widgets(self, data_entry_factory):
        app = EntryApp(_entry_with_content(data_entry_factory))
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            await pilot.press("r")
            await pilot.pause()
            assert screen.query_one(StarRating).has_focus
            await pilot.press("p")
            await pilot.pause()
            assert screen.query_one("#platforms", CheckboxInput).has_focus
            await pilot.press("d")
            await pilot.pause()
            assert screen.query_one("#details", CheckboxInput).has_focus
            await pilot.press("l")
            await pilot.pause()
            assert screen.query_one("#dlcs", CheckboxInput).has_focus

    async def test_focus_shortcuts_are_ignored_while_comments_input_has_focus(self, data_entry_factory):
        app = EntryApp(_entry_with_content(data_entry_factory))
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            comments_input = screen.query_one("#comments", TextInput).query_one(Input)
            comments_input.focus()
            await pilot.pause()
            assert comments_input.has_focus
            for key in ("p", "d", "l", "t", "r", "c", "h"):
                await pilot.press(key)
                await pilot.pause()
                assert comments_input.has_focus
                assert app.focused is comments_input
            # the keys were typed into the comments input instead of triggering shortcuts
            assert comments_input.value == "pdltrch"
