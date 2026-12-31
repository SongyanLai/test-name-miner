"""Split function names into words."""

import re

# A name is cut at each of these places.
WORD_BORDER = re.compile(
    # snake_case: make_response -> make, response
    r"[\W_]+"
    # camelCase: retainAll -> retain, All
    r"|(?<=[a-z])(?=[A-Z])"
    # After capital letters or digits: HTTPResponse -> HTTP, Response
    r"|(?<=[A-Z0-9])(?=[A-Z][a-z])"
)


def split_name(name: str) -> list[str]:
    """Return the words of a function name in lower case.

    Python and Java use the same rules here, because real projects mix the
    styles in both languages, for example "testLogin_wrongPassword" in Java.
    Digits stay in the word ("utf8", "s3"), but a plain number is not a word.
    """
    parts = WORD_BORDER.split(name)
    return [part.lower() for part in parts if part and not part.isdigit()]
