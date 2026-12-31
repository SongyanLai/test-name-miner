"""Tests for splitting names into words."""

import pytest

from miner.words import split_name


@pytest.mark.parametrize(
    "name, words",
    [
        # The two examples from the task.
        ("make_response", ["make", "response"]),
        ("retainAll", ["retain", "all"]),
        # Other naming styles.
        ("__init__", ["init"]),
        ("TEST_ALL", ["test", "all"]),
        ("testLogin_wrongPassword", ["test", "login", "wrong", "password"]),
        ("$destroy", ["destroy"]),
        # Acronyms.
        ("parseHTTPResponse", ["parse", "http", "response"]),
        ("getUserID", ["get", "user", "id"]),
        # Digits stay in the word, but a plain number is not a word.
        ("testBase64Encoding", ["test", "base64", "encoding"]),
        ("conv2D", ["conv2d"]),
        ("test_issue_1234", ["test", "issue"]),
        # There is no word in this name.
        ("_", []),
    ],
)
def test_split_name(name, words):
    assert split_name(name) == words
