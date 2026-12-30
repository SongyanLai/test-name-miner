"""Split function names into words."""

import re

# A name is cut at each of these places.
WORD_BORDER = re.compile(
    r"[\W_]+"
    r"|(?<=[a-z])(?=[A-Z])"
    r"|(?<=[A-Z0-9])(?=[A-Z][a-z])"
)


def split_name(name: str) -> list[str]:
    """Return the words of a function name in lower case.
    """
    parts = WORD_BORDER.split(name)
    return [part.lower() for part in parts if part and not part.isdigit()]
