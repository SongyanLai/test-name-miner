"""The main program of the miner.

It reads repositories from GitHub, counts the words in the names of their
functions, and sends the counts to Redis. Start it with: python -m miner
"""

import logging
import os
import signal
import sys
import time

import redis
import requests

from miner.analyzer import count_words
from miner.github import GitHub, Repository
from miner.source import Downloader
from miner.store import Store

log = logging.getLogger("miner")

# We try to download a repository three times. Each pair means: (use the token?,
# seconds to wait after a failure). Some organizations refuse personal tokens,
# even for public repositories. So the second try works without the token.
TRIES = ((True, 5), (False, 30), (True, 0))


def main() -> None:
    """Read the settings, create the objects and work until someone stops us."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    # "docker compose stop" sends the signal SIGTERM. We can stop at any time,
    # because the result of an unfinished repository was not sent yet.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        log.warning("No GITHUB_TOKEN: GitHub allows fewer requests without it.")
    github = GitHub(token, os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    downloader = Downloader(token)
    store = Store(redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379")))

    # These two errors end the program, and then Docker starts it again.
    try:
        while True:
            mine_all(github, downloader, store)
            log.info("End of the list. Starting again to find new repositories.")
            time.sleep(60)
    except requests.HTTPError as error:
        sys.exit(f"GitHub refused the search: {error}. Please check GITHUB_TOKEN.")
    except redis.RedisError as error:
        sys.exit(f"Redis does not answer: {error}")


def mine_all(github: GitHub, downloader: Downloader, store: Store) -> None:
    """Go through the list of repositories once. Skip the finished ones."""
    for repository in github.repositories():
        if not store.is_finished(repository.id):
            mine(repository, downloader, store)


def mine(repository: Repository, downloader: Downloader, store: Store) -> None:
    """Download one repository, count its words and send the result."""
    log.info("%s (%d stars): reading", repository.name, repository.stars)
    counts = download_and_count(repository, downloader)
    if counts is None:
        # It is not marked as finished, so the miner tries it again after a restart.
        log.error("%s: skipped. A restart will try it again.", repository.name)
        return

    # This event is the only thing that the visualizer gets from the miner.
    store.publish(
        {
            "id": repository.id,
            "name": repository.name,
            "stars": repository.stars,
            "counts": counts,
        }
    )
    log.info(
        "%s: sent, %d Python tests and %d Java tests",
        repository.name,
        counts["python"]["test"]["functions"],
        counts["java"]["test"]["functions"],
    )


def download_and_count(repository: Repository, downloader: Downloader) -> dict | None:
    """Return the word counts, or None if every try fails."""
    for use_token, wait in TRIES:
        try:
            return count_words(downloader.files(repository.clone_url, use_token))
        except Exception as error:
            # One bad repository must not stop the miner, so we catch every error.
            log.warning("%s: %s", repository.name, error)
            time.sleep(wait)
    return None


if __name__ == "__main__":
    main()
