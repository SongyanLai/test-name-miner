"""Walk through all public GitHub repositories, from most to fewest stars."""

import itertools
import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import requests

log = logging.getLogger(__name__)

PAGE_SIZE = 100  # GitHub gives at most 100 results per page ...
MAX_RESULTS = 1000  # ... and at most 1000 results per query.
MOST_STARS = 10_000_000  # far more stars than any repository has
GITHUB_START = datetime(2007, 10, 1, tzinfo=UTC)  # no repository is older


class Repository(NamedTuple):
    id: int  # stays the same, even if the repository gets a new name
    name: str  # for example "pallets/flask"
    stars: int
    clone_url: str  # for example "https://github.com/pallets/flask.git"


class GitHub:
    def __init__(
        self, token: str = "", api_url: str = "https://api.github.com"
    ) -> None:
        self._search_url = f"{api_url}/search/repositories"
        self._session = requests.Session()
        self._session.headers["Accept"] = "application/vnd.github+json"
        self._session.headers["X-GitHub-Api-Version"] = "2022-11-28"
        if token:  # 30 searches per minute with a token, 10 without
            self._session.headers["Authorization"] = f"Bearer {token}"

    def repositories(self) -> Iterator[Repository]:
        """Yield every public repository, from most to fewest stars.

        We cannot ask for all repositories at once. GitHub shows at most 1000
        results per query. And if a query matches many million repositories,
        GitHub stops early and misses most of them. So we ask for one range of
        stars after the other: first 100000 and more, then 49999 to 99999,
        then 24999 to 49998, and so on.

        A repository can come more than once, for example if it loses stars
        while we read the list. The caller must skip finished repositories.
        """
        low, high = 100_000, MOST_STARS
        while high >= 0:
            yield from self._in_range(low, high, GITHUB_START, datetime.now(UTC))
            high = low - 1
            low = high // 2

    def _in_range(
        self, low: int, high: int, start: datetime, end: datetime
    ) -> Iterator[Repository]:
        """Yield all repositories with low to high stars, from most to fewest.

        start and end are the first and the last creation date. If the range is
        too big for one query, cut it into two halves and search in each half.
        """
        first = start.isoformat(timespec="seconds")  # 2007-10-01T00:00:00+00:00
        last = end.isoformat(timespec="seconds")
        query = f"stars:{low}..{high} created:{first}..{last}"
        repositories = self._search(query)

        if repositories is not None:
            yield from repositories
        elif low < high:
            middle = (low + high) // 2
            yield from self._in_range(middle + 1, high, start, end)
            yield from self._in_range(low, middle, start, end)
        elif end - start > timedelta(seconds=1):
            # They all have the same star count, so we can only cut the time.
            middle = start + (end - start) / 2
            yield from self._in_range(low, high, start, middle)
            yield from self._in_range(low, high, middle, end)
        else:
            log.warning("GitHub gives no complete answer: %s", query)

    def _search(self, query: str) -> list[Repository] | None:
        """Return all results of a query, or None if the query is too big."""
        repositories = []
        for page in itertools.count(1):
            answer = self._get(
                {
                    "q": query,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": PAGE_SIZE,
                    "page": page,
                }
            )
            total = answer["total_count"]
            if total > MAX_RESULTS or answer["incomplete_results"]:
                return None

            for item in answer["items"]:
                repositories.append(
                    Repository(
                        item["id"],
                        item["full_name"],
                        item["stargazers_count"],
                        item["clone_url"],
                    )
                )
            if page * PAGE_SIZE >= total:
                return repositories

    def _get(self, params: dict) -> dict:
        """Call the search API. After an error, wait and try again."""
        for attempt in itertools.count():
            try:
                response = self._session.get(
                    self._search_url, params=params, timeout=30
                )
                response.raise_for_status()
                return response.json()
            except requests.RequestException as error:
                status = getattr(error.response, "status_code", None)
                if status in (401, 422):
                    raise  # wrong token or wrong query: a new try cannot help
                wait = seconds_to_wait(error.response, attempt)
                log.warning("Search failed (%s). Next try in %d seconds.", error, wait)
                time.sleep(wait)


def seconds_to_wait(response: requests.Response | None, attempt: int) -> int:
    """Decide how long to wait after a failed search. Wait longer every time."""
    factor = 2 ** min(attempt, 4)  # 1, 2, 4, 8, 16, 16, 16, ...
    if response is not None and response.status_code in (403, 429):
        # Too many requests. GitHub may tell us how long to wait. If not, its
        # rule is: wait at least one minute, and longer after every failed try.
        return int(response.headers.get("retry-after", 60 * factor))
    return 5 * factor  # no internet, or GitHub has a problem
