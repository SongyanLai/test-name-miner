"""Tests for the walk through all repositories. A fake GitHub answers."""

import itertools
import re
from datetime import datetime, timedelta

import pytest
import requests

from miner import github
from miner.github import GITHUB_START, GitHub, seconds_to_wait


class FakeGitHub(GitHub):
    """Answers searches from a list, with the same limits as the real GitHub."""

    def __init__(self, repositories):
        super().__init__()
        self._all = repositories
        self.requests = 0

    def _get(self, params):
        self.requests += 1
        assert params["page"] * params["per_page"] <= 1000, "GitHub refuses this page"
        assert params["sort"] == "stars"
        matches = [item for item in self._all if self._matches(item, params["q"])]

        # If a query matches too many repositories, the real GitHub stops early.
        # It then gives only some of them, and not the ones with the most stars.
        stops_early = len(matches) > 2000
        if stops_early:
            matches = matches[:500]

        matches.sort(
            key=lambda item: item["stargazers_count"], reverse=params["order"] == "desc"
        )
        start = (params["page"] - 1) * params["per_page"]
        return {
            "total_count": len(matches),
            "incomplete_results": stops_early,
            "items": matches[start : start + params["per_page"]],
        }

    @staticmethod
    def _matches(item, query):
        pattern = r"stars:(\d+)\.\.(\d+) created:(\S+)\.\.(\S+)"
        low, high, start, end = re.fullmatch(pattern, query).groups()
        start, end = datetime.fromisoformat(start), datetime.fromisoformat(end)
        return (
            int(low) <= item["stargazers_count"] <= int(high)
            and start <= item["created_at"] <= end
        )


def make_repository(number, stars):
    return {
        "id": number,
        "full_name": f"owner/repository-{number}",
        "stargazers_count": stars,
        "clone_url": f"https://github.com/owner/repository-{number}.git",
        "created_at": GITHUB_START + timedelta(hours=number),
    }


def test_repositories_come_in_order_and_none_is_missing():
    # Some repositories at the borders of the star ranges, and many below.
    stars = [570_000, 100_000, 99_999, 49_999, 49_998, 24_999, 24_998]
    stars += [number // 3 for number in range(5000)]
    everything = [make_repository(number, count) for number, count in enumerate(stars)]
    found = [r.stars for r in FakeGitHub(everything).repositories()]

    assert found == sorted(stars, reverse=True)


def test_incomplete_answers_are_not_used():
    # 2500 repositories have more than 100000 stars. This is too much for one
    # query, so GitHub stops early. The search must ask for smaller ranges.
    stars = range(100_000, 102_500)
    everything = [make_repository(number, count) for number, count in enumerate(stars)]
    found = [r.stars for r in FakeGitHub(everything).repositories()]

    assert found == sorted(stars, reverse=True)


def test_more_than_1000_repositories_with_the_same_stars():
    # 3000 repositories have exactly 7 stars. The search must cut them into
    # smaller groups by creation date.
    everything = [make_repository(0, stars=9)]
    everything += [make_repository(number, stars=7) for number in range(1, 3001)]
    everything += [make_repository(3001, stars=5)]
    found = list(FakeGitHub(everything).repositories())

    assert {repository.id for repository in found} == set(range(3002))
    assert found[0].stars == 9
    assert found[-1].stars == 5


def test_reading_the_list_needs_few_requests():
    # One request for 100000 and more stars, then ten pages with 100 each.
    everything = [make_repository(number, 50_000 + number) for number in range(1000)]
    fake = FakeGitHub(everything)
    assert len(list(itertools.islice(fake.repositories(), 1000))) == 1000
    assert fake.requests == 11


def test_no_endless_search_if_github_never_gives_a_complete_answer(caplog):
    class BrokenGitHub(FakeGitHub):
        def _get(self, params):
            return super()._get(params) | {"incomplete_results": True}

    broken = BrokenGitHub([])
    second = timedelta(seconds=1)
    assert list(broken._in_range(7, 7, GITHUB_START, GITHUB_START + second)) == []
    assert "no complete answer" in caplog.text


def make_response(status, headers=None):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    return response


def test_seconds_to_wait():
    # GitHub tells us how long to wait.
    assert seconds_to_wait(make_response(429, {"retry-after": "17"}), attempt=3) == 17
    # GitHub tells us nothing: at least one minute, and longer each time.
    assert seconds_to_wait(make_response(403), attempt=0) == 60
    assert seconds_to_wait(make_response(403), attempt=1) == 120
    # No answer at all, for example because there is no internet.
    assert seconds_to_wait(None, attempt=0) == 5
    assert seconds_to_wait(None, attempt=100) == 80


def test_the_search_tries_again_after_an_error(monkeypatch):
    good = make_response(200)
    good._content = b'{"total_count": 0, "incomplete_results": false, "items": []}'
    answers = [requests.ConnectionError("no internet"), make_response(502), good]

    def fake_get(*args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    waits = []
    monkeypatch.setattr(github.time, "sleep", waits.append)
    client = GitHub()
    monkeypatch.setattr(client._session, "get", fake_get)

    assert client._search("stars:1..2") == []
    assert waits == [5, 10]


def test_a_wrong_token_stops_the_search(monkeypatch):
    client = GitHub(token="wrong")
    monkeypatch.setattr(client._session, "get", lambda *a, **k: make_response(401))
    with pytest.raises(requests.HTTPError):
        next(client.repositories())
