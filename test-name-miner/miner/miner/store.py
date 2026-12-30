"""Send results to Redis and remember which repositories are finished."""

import json

import redis

STREAM = "repositories"  # the queue between the miner and the visualizer
FINISHED = "finished"  # the ids of all finished repositories


class Store:
    def __init__(self, client: redis.Redis) -> None:
        self._redis = client

    def is_finished(self, repository_id: int) -> bool:
        return bool(self._redis.sismember(FINISHED, repository_id))

    def publish(self, event: dict) -> None:
        """Send one event and mark the repository as finished.

        Redis runs both commands together, or none of them (a transaction).
        So we never lose a repository or count it twice when the miner stops.
        """
        with self._redis.pipeline(transaction=True) as transaction:
            transaction.xadd(STREAM, {"event": json.dumps(event)})
            transaction.sadd(FINISHED, event["id"])
            transaction.execute()
