"""Unit tests for the repo-root main.py developer helper."""

import subprocess
from pathlib import Path

import pytest

import main


class TestBuildParser:
    def test_has_serve_subcommand(self):
        args = main.build_parser().parse_args(["serve"])
        assert args.command == "serve"
        assert args.func is main.serve_zola

    def test_has_cli_subcommand(self):
        args = main.build_parser().parse_args(["cli"])
        assert args.command == "cli"
        assert args.func is main.run_cli

    def test_subcommand_is_required(self):
        with pytest.raises(SystemExit):
            main.build_parser().parse_args([])


class TestMainDispatch:
    def test_main_dispatches_serve(self, monkeypatch):
        calls = []

        def fake_run_command(command, description):
            calls.append((command, description))
            return 0

        monkeypatch.setattr(main, "run_command", fake_run_command)

        assert main.main(["serve"]) == 0
        assert calls == [(["zola", "serve"], "serve the Zola site")]

    def test_main_dispatches_cli(self, monkeypatch):
        calls = []

        def fake_run_command(command, description):
            calls.append((command, description))
            return 0

        monkeypatch.setattr(main, "run_command", fake_run_command)

        assert main.main(["cli"]) == 0
        assert calls == [(["uv", "run", str(Path("iplayed_cli") / "app.py")], "start the CLI tool")]

    def test_main_propagates_handler_exit_code(self, monkeypatch):
        monkeypatch.setattr(main, "run_command", lambda command, description: 7)
        assert main.main(["serve"]) == 7


class TestRunCommand:
    def test_missing_executable_returns_1_and_prints_to_stderr(self, monkeypatch, capsys):
        monkeypatch.setattr(main.shutil, "which", lambda name: None)

        code = main.run_command(["definitely-missing-tool", "--flag"], "do the thing")

        assert code == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "definitely-missing-tool" in captured.err
        assert "not available on PATH" in captured.err
        assert "do the thing" in captured.err

    def test_keyboard_interrupt_returns_1(self, monkeypatch, capsys):
        monkeypatch.setattr(main.shutil, "which", lambda name: f"/usr/bin/{name}")

        def raise_interrupt(command, check=False):
            raise KeyboardInterrupt

        monkeypatch.setattr(main.subprocess, "run", raise_interrupt)

        code = main.run_command(["some-tool"], "run it")

        assert code == 1
        captured = capsys.readouterr()
        assert "cancelled" in captured.out.lower()

    def test_returns_subprocess_exit_code(self, monkeypatch):
        monkeypatch.setattr(main.shutil, "which", lambda name: f"/usr/bin/{name}")
        seen = []

        def fake_run(command, check=False):
            seen.append((command, check))
            return subprocess.CompletedProcess(command, 3)

        monkeypatch.setattr(main.subprocess, "run", fake_run)

        code = main.run_command(["some-tool", "--flag"], "run it")

        assert code == 3
        assert seen == [(["some-tool", "--flag"], False)]

    def test_zero_exit_code_is_propagated(self, monkeypatch):
        monkeypatch.setattr(main.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(
            main.subprocess,
            "run",
            lambda command, check=False: subprocess.CompletedProcess(command, 0),
        )
        assert main.run_command(["some-tool"], "run it") == 0
