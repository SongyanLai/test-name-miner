"""Tests for the web server and its options."""

import pytest

from tests.helpers import make_event
from visualizer.app import change_messages, create_app
from visualizer.ranking import Ranking


@pytest.fixture
def ranking():
    ranking = Ranking()
    ranking.add(
        make_event(
            1,
            python_tests={"test": 3, "user": 2},
            python_others={"run": 9},
            java_tests={"user": 2, "login": 1},
        )
    )
    return ranking


@pytest.fixture
def client(ranking):
    return create_app(ranking).test_client()


def words(response):
    return [item["word"] for item in response.get_json()["words"]]


def test_the_page_opens(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Most popular words" in response.text


def test_the_word_test_is_hidden_by_default(client):
    assert words(client.get("/api/ranking")) == ["user", "login"]


def test_the_options_of_the_ranking(client):
    assert words(client.get("/api/ranking?top=1")) == ["user"]
    assert words(client.get("/api/ranking?language=java&hide=")) == ["user", "login"]
    assert words(client.get("/api/ranking?hide=Test, USER")) == ["login"]
    assert words(client.get("/api/ranking?functions=all")) == ["run", "user", "login"]


@pytest.mark.parametrize("bad", ["top=abc", "top=-5", "language=cobol", "functions=x"])
def test_wrong_options_do_not_break_the_page(client, bad):
    response = client.get(f"/api/ranking?{bad}")
    assert response.status_code == 200
    assert words(response)[0] == "user"


def test_the_browser_gets_a_message_at_once_and_after_each_change(ranking):
    messages = change_messages(ranking)
    assert next(messages) == "data: 1\n\n"
    ranking.add(make_event(2))
    assert next(messages) == "data: 2\n\n"
