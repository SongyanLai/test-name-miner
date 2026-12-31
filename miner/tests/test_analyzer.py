"""Tests for the word counts of one repository."""

import json

from miner.analyzer import count_words


def test_count_words_per_language_and_kind():
    files = [
        ("python", b"def test_add(): pass\ndef test_add_user(): pass\ndef add(): pass"),
        ("java", b"class A { @Test void shouldAdd() {} }"),
    ]
    counts = count_words(files)

    assert counts["python"]["test"] == {
        "functions": 2,
        "words": {"test": 2, "add": 2, "user": 1},
    }
    assert counts["python"]["other"] == {"functions": 1, "words": {"add": 1}}
    assert counts["java"]["test"] == {"functions": 1, "words": {"should": 1, "add": 1}}
    assert counts["java"]["other"] == {"functions": 0, "words": {}}


def test_the_result_can_be_sent_as_json():
    counts = count_words([("python", b"def test_add(): pass")])
    assert json.loads(json.dumps(counts)) == counts
