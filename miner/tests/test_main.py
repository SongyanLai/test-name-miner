"""Tests for the main loop. Three small classes replace GitHub, git and Redis."""

import pytest

from miner import __main__ as program
from miner.github import Repository
from miner.source import DownloadError


class FakeGitHub:
    """Has only the repositories that the test needs."""

    def __init__(self, *names):
        self._names = names

    def repositories(self):
        for number, name in enumerate(self._names):
            yield Repository(number, name, 100 - number, clone_url=name)


class FakeDownloader:
    """Gives the same small file for every repository, or an error."""

    def __init__(self, broken=()):
        self.broken = broken
        self.calls = []

    def files(self, clone_url, use_token):
        self.calls.append((clone_url, use_token))
        if clone_url in self.broken:
            raise DownloadError("repository not found")
        yield "python", b"def test_login(): pass"


class FakeStore:
    """Remembers the events in a list."""

    def __init__(self, finished=()):
        self.finished = set(finished)
        self.events = []

    def is_finished(self, repository_id):
        return repository_id in self.finished

    def publish(self, event):
        self.finished.add(event["id"])
        self.events.append(event)


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """Do not really wait in the tests. Only remember the waiting times."""
    times = []
    monkeypatch.setattr(program.time, "sleep", times.append)
    return times


def test_every_repository_is_published_in_order():
    store = FakeStore()
    program.mine_all(FakeGitHub("a/a", "b/b"), FakeDownloader(), store)

    assert [event["name"] for event in store.events] == ["a/a", "b/b"]
    assert [event["stars"] for event in store.events] == [100, 99]
    python_tests = store.events[0]["counts"]["python"]["test"]
    assert python_tests == {"functions": 1, "words": {"test": 1, "login": 1}}


def test_finished_repositories_are_not_downloaded_again():
    downloader = FakeDownloader()
    program.mine_all(FakeGitHub("a/a", "b/b"), downloader, FakeStore(finished=[0]))
    assert downloader.calls == [("b/b", True)]


def test_a_broken_repository_does_not_stop_the_miner(waits):
    store = FakeStore()
    downloader = FakeDownloader(broken=["a/a"])
    program.mine_all(FakeGitHub("a/a", "b/b"), downloader, store)

    # Three tries, the second one without the token.
    assert downloader.calls[:3] == [("a/a", True), ("a/a", False), ("a/a", True)]
    assert waits == [5, 30, 0]
    assert [event["name"] for event in store.events] == ["b/b"]
    assert not store.is_finished(0)  # so a restart tries it again
