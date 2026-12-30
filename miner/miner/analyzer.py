"""Count the words in all function names of one repository."""

from collections import Counter
from collections.abc import Iterable

from miner.parser import find_functions
from miner.words import split_name


def count_words(files: Iterable[tuple[str, bytes]]) -> dict:
    """Read (language, source code) pairs and return the counts per language.

    Test functions and other functions are counted separately, so that the
    visualizer can show only the tests or all functions. Example:

        {"python": {"test": {"functions": 1, "words": {"test": 1, "login": 1}},
                    "other": {"functions": 0, "words": {}}},
         "java": {...}}
    """
    counts = {
        language: {
            kind: {"functions": 0, "words": Counter()} for kind in ("test", "other")
        }
        for language in ("python", "java")
    }
    for language, source in files:
        for function in find_functions(language, source):
            group = counts[language]["test" if function.is_test else "other"]
            group["functions"] += 1
            group["words"].update(split_name(function.name))
    return counts
