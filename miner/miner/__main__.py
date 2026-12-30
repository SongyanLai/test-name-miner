"""The miner. It reads repositories from GitHub and sends their words to Redis.

Start it with: python -m miner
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

# How we try to download a repository: (use the token?, seconds to wait if it
# fails). An organization can refuse our token, even if its repository is
# public. So the second try works without the token.
TRIES = ((True, 5), (False, 30), (True, 0))


def main() -> None:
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

    try:
        while True:
            mine_all(github, downloader, store)
            log.info("End of the list. Starting again to find new repositories.")
            time.sleep(60)
    except requests.HTTPError as error:
        sys.exit(f"GitHub refused the search: {error}. Please check GITHUB_TOKEN.")
    except redis.RedisError as error:
        sys.exit(f"Redis does not answer: {error}")  # Docker starts the miner again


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
        log.error("%s: skipped. A restart will try it again.", repository.name)
        return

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
        except Exception as error:  # one bad repository must not stop the miner
            log.warning("%s: %s", repository.name, error)
            time.sleep(wait)
    return None


if __name__ == "__main__":
    main()
