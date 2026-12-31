"""Help for the tests: build events like the ones that the miner sends."""


def make_event(number, python_tests=None, python_others=None, java_tests=None):
    def group(words):
        words = words or {}
        return {"functions": max(words.values(), default=0), "words": words}

    return {
        "id": number,
        "name": f"owner/repository-{number}",
        "stars": 1000 - number,
        "counts": {
            "python": {"test": group(python_tests), "other": group(python_others)},
            "java": {"test": group(java_tests), "other": group(None)},
        },
    }
