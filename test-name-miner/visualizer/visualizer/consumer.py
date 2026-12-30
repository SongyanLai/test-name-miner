"""Read the events of the miner from Redis."""

import json
import logging
import time

import redis

from visualizer.ranking import Ranking

log = logging.getLogger(__name__)

STREAM = "repositories"  # the miner writes to the same stream


def consume(client: redis.Redis, ranking: Ranking) -> None:
    """Add every event to the ranking. This function never ends.

    We start with the oldest event. So after a restart we read everything
    again and get the same ranking. We do not need to save the ranking.
    """
    last_id = "0"
    while True:
        try:
            # Wait up to 2 seconds for new events. If one arrives, Redis answers
            # at once. (The time must be shorter than the 5 second network
            # timeout of the Redis client.)
            answer = client.xread({STREAM: last_id}, count=100, block=2000)
        except redis.RedisError as error:
            log.warning("Redis does not answer (%s). Next try in 2 seconds.", error)
            time.sleep(2)
            continue

        for _stream, events in answer:
            for event_id, fields in events:
                ranking.add(json.loads(fields["event"]))
                last_id = event_id  # next time, ask only for newer events
