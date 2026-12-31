"""Tests for the download. They use a small local repository, no network."""

import subprocess

import pytest

from miner import source
from miner.source import Downloader, DownloadError, run_git


@pytest.fixture
def repository(tmp_path):
    """A small git repository on the local disk."""
    files = {
        "app.py": "def run(): pass",
        "tests/test_app.py": "def test_run(): pass",
        "src/Main.java": "class Main {}",
        "README.md": "# Hello",
        "big.py": "#" * 200,
    }
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(content)
    (tmp_path / "link.py").symlink_to("app.py")

    def git(*arguments):
        subprocess.run(["git", "-C", tmp_path, *arguments], check=True)

    git("init", "--quiet")
    git("config", "uploadpack.allowFilter", "true")  # GitHub allows this too
    git("add", ".")
    git(
        *("-c", "user.name=Test", "-c", "user.email=test@example.com"),
        *("-c", "commit.gpgsign=false", "commit", "--quiet", "--message=First"),
    )
    return tmp_path.as_uri()  # file:///...


def test_only_python_and_java_files(repository, monkeypatch):
    monkeypatch.setattr(source, "MAX_FILE_SIZE", 100)
    assert sorted(Downloader().files(repository)) == [
        ("java", b"class Main {}"),
        ("python", b"def run(): pass"),
        ("python", b"def test_run(): pass"),
    ]


def test_missing_repository(tmp_path):
    missing = (tmp_path / "missing").as_uri()
    with pytest.raises(DownloadError):
        list(Downloader().files(missing))


def test_without_internet_it_waits_and_tries_again(monkeypatch):
    errors = iter(
        [
            "fatal: unable to access '...': Could not resolve host: github.com",
            "fatal: unable to access '...': Failed to connect to github.com port 443",
            "",  # no error: the internet is back
        ]
    )

    def fake_run(command, **options):
        error = next(errors)
        return subprocess.CompletedProcess(command, len(error), stderr=error)

    waits = []
    monkeypatch.setattr(source.subprocess, "run", fake_run)
    monkeypatch.setattr(source.time, "sleep", waits.append)

    run_git({}, "checkout")  # no DownloadError
    assert waits == [10, 10]


def test_the_token_is_only_in_the_environment(monkeypatch):
    calls = []

    def fake_run(command, env, **options):
        calls.append((" ".join(command), env))
        return subprocess.CompletedProcess(command, returncode=0)

    monkeypatch.setattr(source.subprocess, "run", fake_run)
    downloader = Downloader(token="my-secret")
    list(downloader.files("https://github.com/a/b.git", use_token=True))
    list(downloader.files("https://github.com/a/b.git", use_token=False))

    assert len(calls) == 6  # two times three git commands
    assert not any("my-secret" in command for command, _ in calls)
    # Only the first three commands send the token, and only to github.com.
    keys = [environment.get("GIT_CONFIG_KEY_0") for _, environment in calls]
    assert keys[:3] == ["http.https://github.com/.extraHeader"] * 3
    assert "http.https://github.com/.extraHeader" not in keys[3:]
