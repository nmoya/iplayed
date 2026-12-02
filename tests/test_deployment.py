"""Tests for iplayed_cli/deployment.py against a real temporary git repository (no network)."""

import json
import subprocess
import tempfile
from types import SimpleNamespace

import pytest

import deployment

COMPLETIONS_RELPATH = "iplayed_cli/data/completions.json"

INITIAL_COMPLETIONS = (
    json.dumps(
        [
            {
                "game": {"id": 1, "slug": "test-game", "name": "Test Game"},
                "completion": {"completed_at": "2024-01-01T12:00:00", "hours_played": 2.0},
            }
        ],
        indent=4,
    )
    + "\n"
)

MODIFIED_COMPLETIONS = (
    json.dumps(
        [
            {
                "game": {"id": 2, "slug": "other-game", "name": "Other Game"},
                "completion": {"completed_at": "2024-02-02T10:00:00", "hours_played": 5.0},
            }
        ],
        indent=4,
    )
    + "\n"
)


def run_git(cwd, *args):
    result = subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)
    return result.stdout.strip()


@pytest.fixture
def deploy_repo(tmp_path, monkeypatch):
    """A real temp repo on ``main`` with a local bare ``origin``; CWD is moved inside it.

    ``deployment`` resolves the repo root and the completions file relative to the
    CWD, and imports ``clear_pending_deploy`` from ``file_persistence``, so the
    marker is observed by monkeypatching that name in the ``deployment`` module.
    """
    repo = (tmp_path / "repo").resolve()
    origin = (tmp_path / "origin.git").resolve()
    repo.mkdir()
    run_git(repo, "init", "-b", "main")
    run_git(repo, "config", "user.email", "test@example.com")
    run_git(repo, "config", "user.name", "Test User")
    data_dir = repo / "iplayed_cli" / "data"
    data_dir.mkdir(parents=True)
    completions_file = data_dir / "completions.json"
    completions_file.write_text(INITIAL_COMPLETIONS, encoding="utf-8")
    (repo / "notes.txt").write_text("unrelated\n", encoding="utf-8")
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-m", "initial commit")
    run_git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    run_git(repo, "remote", "add", "origin", str(origin))
    run_git(repo, "push", "origin", "main")

    cleared = []
    monkeypatch.setattr(deployment, "clear_pending_deploy", lambda: cleared.append(True))
    monkeypatch.chdir(repo)
    return SimpleNamespace(repo=repo, origin=origin, completions_file=completions_file, cleared=cleared)


class TestDeployValidation:
    def test_empty_or_whitespace_message_raises_without_touching_git(self, deploy_repo):
        for message in ("", "   ", " \t\n "):
            with pytest.raises(deployment.DeployError, match="Deploy message is required"):
                deployment.deploy_completions(message)

        assert deploy_repo.cleared == []
        assert run_git(deploy_repo.repo, "rev-list", "--count", "HEAD") == "1"
        assert run_git(deploy_repo.origin, "rev-list", "--count", "main") == "1"
        assert deploy_repo.completions_file.read_text(encoding="utf-8") == INITIAL_COMPLETIONS

    def test_missing_completions_file_raises(self, deploy_repo):
        deploy_repo.completions_file.unlink()

        with pytest.raises(deployment.DeployError, match="does not exist"):
            deployment.deploy_completions("deploy something")

        assert deploy_repo.cleared == []


class TestDeployOnMain:
    def test_commits_and_pushes_only_the_completions_file(self, deploy_repo):
        repo, origin = deploy_repo.repo, deploy_repo.origin
        deploy_repo.completions_file.write_text(MODIFIED_COMPLETIONS, encoding="utf-8")
        (repo / "notes.txt").write_text("changed locally\n", encoding="utf-8")

        deployment.deploy_completions("  Deploy completions  ")

        # Commit on the working repo uses the stripped message and the new file content.
        assert run_git(repo, "log", "-1", "--format=%s") == "Deploy completions"
        assert run_git(repo, "show", f"HEAD:{COMPLETIONS_RELPATH}") == MODIFIED_COMPLETIONS.strip()
        # The unrelated modified file was not committed.
        assert run_git(repo, "show", "HEAD:notes.txt") == "unrelated"
        status = run_git(repo, "status", "--porcelain")
        assert "notes.txt" in status
        assert COMPLETIONS_RELPATH not in status

        # The push reached the bare origin.
        assert run_git(origin, "log", "-1", "--format=%s", "main") == "Deploy completions"
        assert run_git(origin, "show", f"main:{COMPLETIONS_RELPATH}") == MODIFIED_COMPLETIONS.strip()
        assert run_git(origin, "show", "main:notes.txt") == "unrelated"
        assert run_git(origin, "rev-list", "--count", "main") == "2"

        assert deploy_repo.cleared == [True]

    def test_unchanged_file_commits_nothing_but_clears_pending(self, deploy_repo):
        deployment.deploy_completions("nothing to deploy")

        assert run_git(deploy_repo.repo, "rev-list", "--count", "HEAD") == "1"
        assert run_git(deploy_repo.origin, "rev-list", "--count", "main") == "1"
        assert run_git(deploy_repo.origin, "log", "-1", "--format=%s", "main") == "initial commit"
        assert deploy_repo.cleared == [True]


class TestDeployOnOtherBranch:
    def test_uses_temp_worktree_of_main_and_cleans_up(self, deploy_repo, tmp_path, monkeypatch):
        repo, origin = deploy_repo.repo, deploy_repo.origin
        run_git(repo, "checkout", "-b", "feature")
        deploy_repo.completions_file.write_text(MODIFIED_COMPLETIONS, encoding="utf-8")

        # Keep the temp deploy dir inside tmp_path so its removal can be asserted.
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp_under_tmp(*args, **kwargs):
            kwargs["dir"] = str(tmp_path)
            return real_mkdtemp(*args, **kwargs)

        monkeypatch.setattr(deployment, "tempfile", SimpleNamespace(mkdtemp=mkdtemp_under_tmp))

        deployment.deploy_completions("Deploy from feature branch")

        # The commit landed on origin main through the temp worktree.
        assert run_git(origin, "log", "-1", "--format=%s", "main") == "Deploy from feature branch"
        assert run_git(origin, "show", f"main:{COMPLETIONS_RELPATH}") == MODIFIED_COMPLETIONS.strip()
        assert run_git(origin, "rev-list", "--count", "main") == "2"
        # The feature branch itself got no commit.
        assert run_git(repo, "branch", "--show-current") == "feature"
        assert run_git(repo, "log", "-1", "--format=%s") == "initial commit"
        assert run_git(repo, "show", f"HEAD:{COMPLETIONS_RELPATH}") == INITIAL_COMPLETIONS.strip()

        # The temp worktree and temp dir are gone.
        worktrees = run_git(repo, "worktree", "list", "--porcelain")
        assert "iplayed-deploy-" not in worktrees
        assert sum(1 for line in worktrees.splitlines() if line.startswith("worktree ")) == 1
        assert list(tmp_path.glob("iplayed-deploy-*")) == []

        assert deploy_repo.cleared == [True]


class TestDeployGitFailure:
    def test_failing_push_raises_deploy_error_with_git_output(self, deploy_repo):
        run_git(deploy_repo.repo, "remote", "remove", "origin")
        deploy_repo.completions_file.write_text(MODIFIED_COMPLETIONS, encoding="utf-8")

        with pytest.raises(deployment.DeployError) as excinfo:
            deployment.deploy_completions("deploy without remote")

        message = str(excinfo.value)
        assert "fatal" in message
        assert "origin" in message
        # The pending marker is only cleared after a successful push.
        assert deploy_repo.cleared == []
        assert run_git(deploy_repo.origin, "rev-list", "--count", "main") == "1"
