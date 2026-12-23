import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import layout_findings, TEAM_RULES
from test_java_format_integration import git, init_repo, run_format, write_and_commit


MAIN = "src/main/java/Orders.java"
TEST = "src/test/java/OrdersTest.java"
RULES = {"interface-public", "constructor-access", "test-helper-access", "mapper-method-body"}


def findings(source, path=MAIN, changed=range(1, 100)):
    return [key for key, _ in layout_findings({path: source}, {path: changed}, {})
            if key in RULES | {"interface-modifier", "empty-interface-default"}]


class AccessTests(unittest.TestCase):
    def test_interface_access(self):
        source = """public interface Orders {
    public int count();
    public default int size() { return count(); }
    public static int limit() { return 1; }
    private int internal() { return 1; }
    abstract void submit();
}
@interface Label { String value(); }
"""
        self.assertEqual(findings(source), ["interface-public"] * 3 + ["interface-modifier"])
        self.assertEqual(findings(source, changed={5}), [])
        self.assertEqual(findings(source, TEST, {2}), ["interface-public"])

    def test_constructor_access(self):
        source = """public class Orders {
    @Deprecated
    Orders() {}
    private Orders(int i) {}
    public Orders(long i) {}
    protected Orders(double d) {}
    @SuppressWarnings("constructor-access") Orders(String name) {}
    static class Nested { Nested() {} }
}
enum State { A; State() {} }
enum Result { OK; private Result() {} }
record Entry(int value) { Entry {} }
class Empty {}
"""
        self.assertEqual(findings(source), ["constructor-access"] * 4)
        self.assertEqual(findings(source, TEST, {3}), ["constructor-access"])
        self.assertFalse(findings(source, changed={2, 4, 5, 6, 7, 11, 13}))

    def test_junit_entry_points(self):
        source = """public class OrdersTest {
    @BeforeAll static void setup() {}
    @BeforeEach void init() {}
    @AfterEach void clear() {}
    @AfterAll static void shutdown() {}
    @org.junit.jupiter.api.Test void submit() {}
    @ParameterizedTest void check(int id) {}
    @RepeatedTest(2) void repeat() {}
    @TestFactory Object cases() { return null; }
    @TestTemplate void template() {}
    private void verify() {}
    static <T> T helper(T value) { return value; }
}"""
        self.assertEqual(findings(source, TEST), ["test-helper-access"])
        self.assertEqual(findings(source, MAIN), [])

    def test_mapper_scope(self):
        body = """{
    void select();
    default int size() { return 1; }
    static int limit() { return 3; }
    private void internal() {}
    default void noop() {}
}"""
        for header in ("package com.clougence.pay.mapper; interface PayOrderMapper ",
                       "import org.apache.ibatis.annotations.Mapper; @Mapper interface Queries ",
                       "import com.baomidou.mybatisplus.core.mapper.BaseMapper; interface Orders extends BaseMapper<Order> ",
                       "interface Orders extends com.baomidou.mybatisplus.core.mapper.BaseMapper<Order> "):
            self.assertEqual(findings(header + body), ["mapper-method-body"] * 4)
            self.assertFalse(findings(header + body, changed={2}))
        for header in ("interface PaymentProvider ", "interface ObjectMapper ", "interface OrderView extends BaseMapper<Order> ",
                       "package demo.mapper; @org.mapstruct.Mapper interface OrderMapper ",
                       "import org.mapstruct.Mapper; @Mapper interface OrderMapper "):
            self.assertEqual(findings(header + body), ["empty-interface-default"])

    def test_git_modes(self):
        self.assertTrue(RULES <= TEAM_RULES)
        with TemporaryDirectory() as folder:
            repo = init_repo(Path(folder))
            write_and_commit(repo, "README.md", "base")
            for path, code in [(MAIN, "public class Orders { Orders() {} }"),
                               (TEST, "public class OrdersTest { @Test void run() {} void helper() {} }"),
                               ("src/main/java/OrderMapper.java", "package demo.mapper; public interface OrderMapper { public default int count() { return 1; } }")]:
                file = repo / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(code + "\n")
            for args in ([], ["--staged"], ["--base", "HEAD~1"]):
                if "--staged" in args:
                    git(repo, "add", ".")
                    (repo / TEST).write_text("public class OrdersTest {}\n")
                if "--base" in args:
                    git(repo, "commit", "-m", "cases")
                result = run_format(repo, *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                for label in ("interface method 'count'", "constructor 'Orders'", "method 'helper'", "mapper method 'count'"):
                    self.assertIn(label, result.stdout)
