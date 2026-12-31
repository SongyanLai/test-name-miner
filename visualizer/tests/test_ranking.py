"""Tests for the word counts, the options and the sleeping threads."""

import threading
import time

from tests.helpers import make_event
from visualizer.ranking import LANGUAGES, Ranking


def top_words(ranking, top=10, kind="tests", languages=LANGUAGES, hidden=()):
    result = ranking.snapshot(top, kind, languages, set(hidden))
    return [(item["word"], item["total"]) for item in result["words"]]


def test_words_of_all_repositories_are_added_up():
    ranking = Ranking()
    ranking.add(make_event(1, python_tests={"user": 2, "login": 1}))
    ranking.add(make_event(2, java_tests={"user": 3}))

    assert top_words(ranking) == [("user", 5), ("login", 1)]
    [user, _] = ranking.snapshot(10, "tests", LANGUAGES, set())["words"]
    assert (user["python"], user["java"]) == (2, 3)


def test_top_limits_the_list_and_equal_counts_are_sorted_by_name():
    ranking = Ranking()
    ranking.add(make_event(1, python_tests={"b": 1, "c": 5, "a": 1}))
    assert top_words(ranking, top=2) == [("c", 5), ("a", 1)]


def test_options():
    ranking = Ranking()
    event = make_event(
        1,
        python_tests={"test": 4, "user": 2},
        python_others={"user": 7, "run": 1},
        java_tests={"user": 1},
    )
    ranking.add(event)

    assert top_words(ranking, hidden=["test"]) == [("user", 3)]
    assert top_words(ranking, languages=("java",)) == [("user", 1)]
    # "all" means tests and other functions together.
    assert top_words(ranking, kind="all") == [("user", 10), ("test", 4), ("run", 1)]


def test_the_two_language_counts_always_give_the_total():
    ranking = Ranking()
    ranking.add(make_event(1, python_tests={"user": 2}, java_tests={"user": 3}))

    for languages, expected in [
        (("python", "java"), (2, 3, 5)),
        (("python",), (2, 0, 2)),
        (("java",), (0, 3, 3)),
    ]:
        [user] = ranking.snapshot(10, "tests", languages, set())["words"]
        assert (user["python"], user["java"], user["total"]) == expected


def test_the_same_event_is_counted_only_once():
    ranking = Ranking()
    event = make_event(1, python_tests={"user": 2})
    ranking.add(event)
    ranking.add(event)
    assert top_words(ranking) == [("user", 2)]
    assert ranking.snapshot(10, "tests", LANGUAGES, set())["repositories"] == 1


def test_only_the_latest_ten_repositories_are_listed():
    ranking = Ranking()
    for number in range(12):
        ranking.add(make_event(number))
    latest = ranking.snapshot(10, "tests", LANGUAGES, set())["latest"]
    assert len(latest) == 10
    assert latest[0]["name"] == "owner/repository-11"


def test_a_waiting_thread_wakes_up_when_data_arrives():
    ranking = Ranking()
    threading.Timer(0.1, ranking.add, args=[make_event(1)]).start()

    started = time.monotonic()
    assert ranking.wait_for_change(known_version=0, timeout=10) == 1
    assert time.monotonic() - started < 5  # it did not wait for the timeout


def test_waiting_ends_after_the_timeout():
    assert Ranking().wait_for_change(known_version=0, timeout=0.01) == 0
