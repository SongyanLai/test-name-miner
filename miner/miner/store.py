"""Send results to Redis and remember which repositories are finished."""

import json

import redis

STREAM = "repositories"  # the queue between the miner and the visualizer
FINISHED = "finished"  # the ids of all finished repositories


class Store:
    """The connection from the miner to Redis."""

    def __init__(self, client: redis.Redis) -> None:
        self._redis = client

    def is_finished(self, repository_id: int) -> bool:
        """Tell if the result of this repository was already sent."""
        return bool(self._redis.sismember(FINISHED, repository_id))

    def publish(self, event: dict) -> None:
        """Send one event and mark the repository as finished.

        This is a transaction: Redis runs both commands or none of them. So no
        repository is lost or counted twice, even if the miner stops right here.
        """
        with self._redis.pipeline(transaction=True) as transaction:
            transaction.xadd(STREAM, {"event": json.dumps(event)})
            transaction.sadd(FINISHED, event["id"])
            transaction.execute()
