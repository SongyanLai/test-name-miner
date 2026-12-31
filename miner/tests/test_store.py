"""Tests for the events in Redis. fakeredis works like Redis, but in memory."""

import json

import fakeredis
import pytest
import redis

from miner.store import FINISHED, STREAM, Store


def test_publish_sends_the_event_and_remembers_the_repository():
    client = fakeredis.FakeRedis(decode_responses=True)
    store = Store(client)
    assert not store.is_finished(42)

    store.publish({"id": 42, "name": "owner/name"})

    assert store.is_finished(42)
    [(_, fields)] = client.xrange(STREAM)
    assert json.loads(fields["event"]) == {"id": 42, "name": "owner/name"}


def test_nothing_is_saved_when_redis_stops_before_the_end(monkeypatch):
    client = fakeredis.FakeRedis()

    def broken_execute(*args, **kwargs):
        raise redis.ConnectionError("Redis stopped")

    monkeypatch.setattr(redis.client.Pipeline, "execute", broken_execute)
    with pytest.raises(redis.ConnectionError):
        Store(client).publish({"id": 42})

    assert client.xlen(STREAM) == 0
    assert client.scard(FINISHED) == 0
