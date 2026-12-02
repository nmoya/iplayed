"""Pilot-driven startup tests for the IPlayedCLI Textual app.

``app.has_pending_deploy`` is monkeypatched in the importing module
(``iplayed_cli/app.py``) so the tests never depend on the real pending-deploy
marker file.
"""

import app as app_module
from screens.deploy_prompt_screen import DeployPromptScreen
from screens.main_menu_screen import MainMenuScreen


async def test_startup_pushes_main_menu_screen(monkeypatch):
    monkeypatch.setattr(app_module, "has_pending_deploy", lambda: False)
    cli = app_module.IPlayedCLI()
    async with cli.run_test() as pilot:
        await pilot.pause()
        assert isinstance(cli.screen, MainMenuScreen)
        assert not any(isinstance(screen, DeployPromptScreen) for screen in cli.screen_stack)


async def test_startup_pushes_deploy_prompt_when_deploy_pending(monkeypatch):
    monkeypatch.setattr(app_module, "has_pending_deploy", lambda: True)
    cli = app_module.IPlayedCLI()
    async with cli.run_test() as pilot:
        await pilot.pause()
        assert isinstance(cli.screen, DeployPromptScreen)
        assert any(isinstance(screen, MainMenuScreen) for screen in cli.screen_stack)
