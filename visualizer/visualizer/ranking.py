"""Keep all word counts in memory and build the ranking."""

import threading
from collections import Counter, deque

LANGUAGES = ("python", "java")


class Ranking:
    """The word counts of all repositories so far.

    One thread adds new data while other threads read it, so every method takes
    the lock first. Only one thread can have the lock at the same time.
    """

    def __init__(self) -> None:
        # A Condition is a lock that can also wake up sleeping threads.
        self._changed = threading.Condition()
        self._version = 0  # grows by one with every new repository
        self._repository_ids = set()
        self._latest = deque(maxlen=10)  # keeps only the last 10 repositories
        # The keys are pairs: ("tests" or "all", language).
        keys = [(kind, name) for kind in ("tests", "all") for name in LANGUAGES]
        self._words = {key: Counter() for key in keys}
        self._functions = dict.fromkeys(keys, 0)

    def add(self, event: dict) -> None:
        """Add the counts of one repository and wake up all sleeping threads."""
        with self._changed:
            # After a network error the miner may send the same event twice.
            if event["id"] in self._repository_ids:
                return
            self._repository_ids.add(event["id"])

            for language in LANGUAGES:
                tests = event["counts"][language]["test"]
                others = event["counts"][language]["other"]
                self._words["tests", language].update(tests["words"])
                self._words["all", language].update(tests["words"])
                self._words["all", language].update(others["words"])
                self._functions["tests", language] += tests["functions"]
                self._functions["all", language] += (
                    tests["functions"] + others["functions"]
                )

            self._latest.appendleft(
                {
                    "name": event["name"],
                    "stars": event["stars"],
                    "python": event["counts"]["python"]["test"]["functions"],
                    "java": event["counts"]["java"]["test"]["functions"],
                }
            )
            self._version += 1
            self._changed.notify_all()

    def wait_for_change(self, known_version: int, timeout: float) -> int:
        """Sleep until there is a newer version, or until the time is over."""
        with self._changed:
            self._changed.wait_for(lambda: self._version != known_version, timeout)
            return self._version

    def snapshot(
        self, top: int, kind: str, languages: tuple[str, ...], hidden: set[str]
    ) -> dict:
        """Return the top words and the totals for the chosen options."""
        with self._changed:
            # A language that the user did not choose counts as empty.
            words = {
                name: self._words[kind, name] if name in languages else Counter()
                for name in LANGUAGES
            }
            totals = words["python"] + words["java"]
            for word in hidden:
                del totals[word]
            # Highest count first. Words with the same count: from A to Z.
            best = sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:top]

            return {
                "words": [
                    {
                        "word": word,
                        "total": total,
                        "python": words["python"][word],
                        "java": words["java"][word],
                    }
                    for word, total in best
                ],
                "repositories": len(self._repository_ids),
                "tests": sum(self._functions["tests", name] for name in languages),
                "functions": sum(self._functions["all", name] for name in languages),
                "latest": list(self._latest),
            }
