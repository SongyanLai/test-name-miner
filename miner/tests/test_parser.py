"""Tests for finding functions and for telling which ones are tests."""

import ast
import sysconfig
import warnings
from collections import Counter
from pathlib import Path

from miner.parser import find_functions


def test_python_functions():
    source = b"""
def make_response(*args: t.Any) -> "Response":
    def inner(): pass

class TestLogin(TestCase):
    def setUp(self): pass
    def test_wrong_password(self): pass
    async def testTimeout(self): pass

# def test_in_a_comment(): pass
TEXT = "def test_in_a_string(): pass"
"""
    assert find_functions("python", source) == [
        ("make_response", False),
        ("inner", False),
        ("setUp", False),
        ("test_wrong_password", True),
        ("testTimeout", True),
    ]


def test_java_functions():
    source = b"""
class LoginTest extends TestCase {
    LoginTest() {}  // a constructor is not a method
    public boolean retainAll(Collection<?> c) { return true; }
    @Before public void prepare() {}
    @Test void wrongPassword() {}
    @Test(timeout = 5) public void slowLogin() {}
    @org.junit.Test public void fullName() {}
    @ParameterizedTest @ValueSource(ints = {1, 2}) void manyUsers(int number) {}
    @RepeatedTest(3) void threeTimes() {}
    @TestFactory Stream<DynamicTest> dynamic() { return null; }
    @TestTemplate void template() {}
    // JUnit 3 style: no annotation.
    public void testLogout() {}
    // Helper methods, not tests.
    public void testWithParameter(int number) {}
    private void testPrivate() {}
    public int testWithResult() { return 1; }
}
"""
    tests = [name for name, is_test in find_functions("java", source) if is_test]
    others = [name for name, is_test in find_functions("java", source) if not is_test]
    assert tests == [
        "wrongPassword",
        "slowLogin",
        "fullName",
        "manyUsers",
        "threeTimes",
        "dynamic",
        "template",
        "testLogout",
    ]
    assert others == [
        "retainAll",
        "prepare",
        "testWithParameter",
        "testPrivate",
        "testWithResult",
    ]


def test_a_syntax_error_does_not_hide_the_other_functions():
    source = b"def test_first(): pass\n\nx = = 1\n\ndef test_second(): pass\n"
    names = [function.name for function in find_functions("python", source)]
    assert names == ["test_first", "test_second"]


def test_same_result_as_the_official_python_parser():
    """Python can read its own code, so its parser tells us the right answer."""
    files = list(Path(sysconfig.get_path("stdlib")).glob("*.py"))
    assert len(files) > 100

    for path in files:
        source = path.read_bytes()
        with warnings.catch_warnings(action="ignore"):
            tree = ast.parse(source)
        expected = Counter(
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        )
        found = Counter(function.name for function in find_functions("python", source))
        assert found == expected, path
