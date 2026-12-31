"""Tests for reading the events. A fake Redis gives the answers."""

import json

import pytest
import redis

from visualizer import consumer


class EndOfTest(Exception):
    """The consumer never stops by itself, so the test must stop it."""


class FakeRedis:
    """Gives one prepared answer for each call."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked_ids = []

    def xread(self, streams, count, block):
        self.asked_ids.append(streams[consumer.STREAM])
        if not self.answers:
            raise EndOfTest
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeRanking:
    """Remembers the events in a list."""

    def __init__(self):
        self.events = []

    def add(self, event):
        self.events.append(event)


def message(message_id, number):
    return (message_id, {"event": json.dumps({"id": number})})


def test_all_events_arrive_also_after_a_network_error(monkeypatch):
    monkeypatch.setattr(consumer.time, "sleep", lambda seconds: None)
    client = FakeRedis(
        [[consumer.STREAM, [message("1-0", 1), message("2-0", 2)]]],
        redis.ConnectionError("Redis is down"),
        [],  # two seconds without news
        [[consumer.STREAM, [message("3-0", 3)]]],
    )
    ranking = FakeRanking()
    with pytest.raises(EndOfTest):
        consumer.consume(client, ranking)

    assert ranking.events == [{"id": 1}, {"id": 2}, {"id": 3}]
    # It starts at the oldest event and then always asks for newer ones.
    assert client.asked_ids == ["0", "2-0", "2-0", "2-0", "3-0"]
