"""Synthetic regression tests for the 2026-05-23 hobbies review remediation.

These tests use throwaway temp git repos and synthetic strings only -- no
personal data is read, written, or asserted on. They lock in the deterministic
code fixes:

  * argv (no shell) command execution -> command injection is not possible
  * git add stages only reported paths (no blanket `git add -A`)
  * WORKSPACE_HUB_ROOT / __file__-derived base path (no hard-coded /mnt/github)
  * deprecated shim derives its subcommand from the filename (no dead branch)
  * rev-list ahead/behind parsing is whitespace-agnostic and guarded
  * git_pr aborts when push fails
  * SHA-256 is used for content hashing (not MD5)
  * git.py status/sync/etc. accept a cwd and never call os.chdir
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(module_name: str, rel_path: str):
    """Import a module that lives under a dotted directory (.git-commands etc.)."""
    spec = importlib.util.spec_from_file_location(module_name, REPO_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


git_manager = _load("hobbies_git_manager", ".git-commands/git_manager.py")
slash_commands = _load("hobbies_slash_commands", ".git-commands/slash_commands.py")


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)


# --------------------------------------------------------------------------
# Finding #2 / #5: argv (no shell) -> injection-safe run_command
# --------------------------------------------------------------------------

def test_run_command_uses_argv_no_shell_injection(tmp_path):
    _init_repo(tmp_path)
    sentinel = tmp_path / "PWNED"
    mgr = git_manager.GitManager(base_path=str(tmp_path))

    # A "branch name" carrying a shell metacharacter payload. Under shell=True
    # this would create the sentinel file; with argv it is just a bad ref.
    payload = f"x; touch {sentinel}; echo"
    mgr.run_command(["git", "branch", payload], tmp_path)

    assert not sentinel.exists(), "shell payload executed -> run_command still uses a shell"


def test_local_run_command_argv_no_injection(tmp_path):
    _init_repo(tmp_path)
    sentinel = tmp_path / "PWNED2"
    cmds = slash_commands.LocalGitCommands()
    # run_command here takes no cwd; drive it via an argv that cannot inject.
    cmds.run_command(["git", "-C", str(tmp_path), "tag", f"v; touch {sentinel}; echo"])
    assert not sentinel.exists()


def test_run_command_string_fallback_is_split_not_shelled(tmp_path):
    _init_repo(tmp_path)
    sentinel = tmp_path / "PWNED3"
    mgr = git_manager.GitManager(base_path=str(tmp_path))
    # Legacy string callers are shlex-split, never handed to a shell.
    ok, _ = mgr.run_command(f"git tag safe;touch{sentinel}", tmp_path)
    assert not sentinel.exists()


# --------------------------------------------------------------------------
# Finding #4: stage only reported paths, not `git add -A`
# --------------------------------------------------------------------------

def test_commit_stages_reported_paths_via_pathspec(tmp_path):
    # Lay out base_path/<repo> so commit_all_changes resolves correctly.
    base = tmp_path
    repo = base / "myrepo"
    repo.mkdir()
    _init_repo(repo)
    (repo / "keep.txt").write_text("tracked change\n")
    (repo / "weird name.txt").write_text("path with a space\n")

    mgr = git_manager.GitManager(base_path=str(base))
    res = mgr.commit_all_changes("myrepo", message="synthetic: commit reported paths")

    assert res["status"] == "committed", res
    # Both reported paths (including one with a space) must have been staged and
    # committed -- proving the pathspec staging handles them correctly.
    files = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", "HEAD"],
        cwd=repo, capture_output=True, text=True,
    ).stdout
    assert "keep.txt" in files
    assert "weird name.txt" in files


# --------------------------------------------------------------------------
# Finding #6: base path from env / __file__, not hard-coded /mnt/github
# --------------------------------------------------------------------------

def test_base_path_honours_env(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKSPACE_HUB_ROOT", str(tmp_path))
    mgr = git_manager.GitManager()
    assert mgr.base_path == tmp_path


def test_base_path_default_is_not_hardcoded_mnt_github(monkeypatch):
    monkeypatch.delenv("WORKSPACE_HUB_ROOT", raising=False)
    mgr = git_manager.GitManager()
    assert str(mgr.base_path) != "/mnt/github/github"
    # Falls back to a path derived from the source file location.
    assert mgr.base_path.exists()


# --------------------------------------------------------------------------
# Finding #11: rev-list ahead/behind parsing is whitespace-agnostic + guarded
# --------------------------------------------------------------------------

def test_git_status_handles_no_upstream(tmp_path, capsys):
    _init_repo(tmp_path)
    (tmp_path / "f.txt").write_text("x\n")
    subprocess.run(["git", "add", "f.txt"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path, check=True)

    cmds = slash_commands.LocalGitCommands()
    cmds.repo_path = tmp_path
    cmds.repo_name = tmp_path.name
    old = os.getcwd()
    os.chdir(tmp_path)
    try:
        # No upstream configured -> must not raise ValueError on a bad split.
        cmds.git_status()
    finally:
        os.chdir(old)
    # Reached here without an unhandled exception.


# --------------------------------------------------------------------------
# Finding #10: git_pr aborts when push fails
# --------------------------------------------------------------------------

def test_git_pr_aborts_when_push_fails(monkeypatch):
    cmds = slash_commands.LocalGitCommands()
    monkeypatch.setattr(cmds, "git_push", lambda: False)
    called = {"pr": False}

    def _fake_run(cmd):
        if cmd and cmd[0] == "gh":
            called["pr"] = True
        return True, ""

    monkeypatch.setattr(cmds, "run_command", _fake_run)
    result = cmds.git_pr("title")
    assert result is False
    assert called["pr"] is False, "gh pr create ran even though push failed"


# --------------------------------------------------------------------------
# Finding #7: deprecated shim derives subcommand from filename (no dead branch)
# --------------------------------------------------------------------------

def test_deprecated_shim_maps_filename_to_subcommand(tmp_path, monkeypatch):
    shim = REPO_ROOT / ".agent-os" / "commands" / "git-trunk-sync-all.py"
    # Run the shim but redirect git.py to a stub that just echoes its argv,
    # so we observe the derived subcommand without touching any real repo.
    stub = tmp_path / "git.py"
    stub.write_text("import sys; print('ARGS=' + ' '.join(sys.argv[1:]))\n")
    monkeypatch.setenv("WORKSPACE_HUB_ROOT", str(tmp_path))
    (tmp_path / ".agent-os" / "commands").mkdir(parents=True)
    (tmp_path / ".agent-os" / "commands" / "git.py").write_text(stub.read_text())

    out = subprocess.run(
        [sys.executable, str(shim)], capture_output=True, text=True
    ).stdout
    assert "ARGS=sync --all" in out, out


# --------------------------------------------------------------------------
# Finding #12: SHA-256 (not MD5) used for content hashing
# --------------------------------------------------------------------------

def test_engineering_context_uses_sha256_not_md5():
    src = (REPO_ROOT / ".agent-os" / "commands" / "engineering_data_context.py").read_bytes()
    assert b"hashlib.md5(" not in src
    assert b"hashlib.sha256(" in src


# --------------------------------------------------------------------------
# Finding #3 / #9: git.py uses cwd= (no os.chdir) and narrowed excepts
# --------------------------------------------------------------------------

def test_unified_git_has_no_oschdir_and_no_bare_except():
    src = (REPO_ROOT / ".agent-os" / "commands" / "git.py").read_text()
    # No live os.chdir calls (comments mentioning os.chdir are fine).
    for line in src.splitlines():
        code = line.split("#", 1)[0]
        assert "os.chdir(" not in code, f"live os.chdir remains: {line!r}"
    assert "\n            except:\n" not in src
    assert "\n                    except:\n" not in src
