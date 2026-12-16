"""Offline tests for the mkdir lock in mac/pob2/refresh_build.sh.

Uses a fake repository in tmp_path; never touches the real repository's state/.
"""
import os
import shutil
import subprocess

import pytest

SCRIPT_SRC = os.path.join(os.path.dirname(__file__), "..", "mac", "pob2", "refresh_build.sh")


def make_fake_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "mac" / "pob2").mkdir(parents=True)
    shutil.copy(SCRIPT_SRC, repo / "mac" / "pob2" / "refresh_build.sh")
    # Stub python: simulates build export failure without touching any real data.
    venv_py = repo / ".venv" / "bin" / "python"
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("#!/bin/bash\nexit 1\n")
    venv_py.chmod(0o755)
    return repo


def run_script(repo, *args):
    env = dict(os.environ)
    # Point to a nonexistent app so the binary is never launched.
    env["POB2_APP"] = str(tmp_app(repo))
    return subprocess.run(
        ["bash", str(repo / "mac" / "pob2" / "refresh_build.sh"), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )


def tmp_app(repo):
    return repo / "FakePoB2.app"


def test_initial_state_dir_created(tmp_path):
    """Script must mkdir -p state/ before anything else so the lock dir can live there."""
    repo = make_fake_repo(tmp_path)
    assert not (repo / "state").exists()
    run_script(repo)
    assert (repo / "state").is_dir()


def test_occupied_lock_exits_4_and_skips_pob2_dir(tmp_path):
    """An existing lock (even empty, no pid file) must cause exit 4 without creating state/pob2."""
    repo = make_fake_repo(tmp_path)
    lock = repo / "state" / "refresh_build.lock"
    lock.mkdir(parents=True)  # pre-create empty lock — simulates another refresh in progress

    result = run_script(repo)

    assert result.returncode == 4, f"expected exit 4; got {result.returncode}\n{result.stdout}{result.stderr}"
    assert not (repo / "state" / "pob2").exists(), "state/pob2 must not be created when lock is busy"
    assert lock.is_dir(), "pre-existing lock must never be removed by the script"


def test_owned_lock_cleaned_up_on_exit(tmp_path):
    """When the script acquires the lock but fails (fake app binary absent), trap must remove it."""
    repo = make_fake_repo(tmp_path)
    lock = repo / "state" / "refresh_build.lock"

    result = run_script(repo)

    assert not lock.exists(), (
        f"lock should be removed on EXIT trap; still present after exit {result.returncode}\n"
        f"{result.stdout}{result.stderr}"
    )
