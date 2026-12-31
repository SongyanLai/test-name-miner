"""Find all functions in a source file and tell which ones are tests."""

from typing import NamedTuple

import tree_sitter_java
import tree_sitter_python
from tree_sitter import Language, Node, Parser, Query, QueryCursor

# JUnit 4, JUnit 5 and TestNG mark a test method with one of these annotations.
TEST_ANNOTATIONS = {
    "Test",
    "ParameterizedTest",
    "RepeatedTest",
    "TestFactory",
    "TestTemplate",
}


class Function(NamedTuple):
    """The name of a function or method, and whether it is a test."""

    name: str
    is_test: bool


def is_python_test(function: Node) -> bool:
    """Tell if a Python function is a test.

    pytest and unittest both look for names that start with "test".
    """
    return get_name(function).startswith("test")


def is_java_test(method: Node) -> bool:
    """Tell if a Java method is a test.

    A test has a test annotation, or it is written in the old JUnit 3 style.
    """
    # Modifiers are words like "public" and annotations like "@Test".
    modifiers = [
        modifier
        for child in method.children
        if child.type == "modifiers"
        for modifier in child.children
    ]

    for modifier in modifiers:
        if modifier.type in ("marker_annotation", "annotation"):
            # "@org.junit.Test" and "@Test" are the same annotation.
            if get_name(modifier).split(".")[-1] in TEST_ANNOTATIONS:
                return True

    # JUnit 3 has no annotations: "public void testLogin()" without parameters.
    return (
        get_name(method).startswith("test")
        and any(modifier.type == "public" for modifier in modifiers)
        and method.child_by_field_name("type").type == "void_type"
        and method.child_by_field_name("parameters").named_child_count == 0
    )


def get_name(node: Node) -> str:
    """Return the name of a function, a method or an annotation."""
    return node.child_by_field_name("name").text.decode("utf-8", errors="replace")


PYTHON = Language(tree_sitter_python.language())
JAVA = Language(tree_sitter_java.language())

# For each language: a parser, a query that finds functions, and a test check.
TOOLS = {
    "python": (
        Parser(PYTHON),
        Query(PYTHON, "(function_definition) @function"),
        is_python_test,
    ),
    "java": (
        Parser(JAVA),
        Query(JAVA, "(method_declaration) @function"),
        is_java_test,
    ),
}


def find_functions(language: str, source: bytes) -> list[Function]:
    """Return every function and method that the source code declares.

    The parser does not stop at a syntax error. It skips the broken part and
    still finds the functions in the rest of the file.
    """
    parser, query, is_test = TOOLS[language]
    tree = parser.parse(source)
    nodes = QueryCursor(query).captures(tree.root_node).get("function", [])
    return [Function(get_name(node), is_test(node)) for node in nodes]
