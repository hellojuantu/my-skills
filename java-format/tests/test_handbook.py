import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_handbook import mysql_findings, xml_findings
from check_java_format import SUGGESTIONS, layout_findings
from test_java_standards import ERRORS, WARNINGS
from test_java_format_integration import git, init_repo, run_format, write_and_commit


DECLARATIONS = {
    "package-name", "identifier-name", "type-name", "member-name", "constant-name", "abstract-name",
    "exception-name", "test-location", "interface-modifier", "method-length", "model-boolean-name",
    "model-primitive", "model-default",
}
API = {
    "missing-override", "thread-local-field", "jdbc-time-field", "timer-thread", "deprecated-call", "static-via-instance",
    "current-millis", "thread-local-cleanup", "lock-cleanup", "to-array-cast", "fixed-list-change", "immutable-mutation",
}
MAIN = "src/main/java/Orders.java"
TEST = "src/test/java/OrdersTest.java"


def scan(source, path=MAIN, changed=None):
    lines = range(1, source.count("\n") + 2) if changed is None else changed
    return [rule for rule, _ in layout_findings({path: source}, {path: lines}, {})]


def codes(findings):
    return {rule for line, rule, message in findings}


class HandbookTests(unittest.TestCase):
    def test_checker_sources_in_place(self):
        root = Path(__file__).resolve().parents[1] / "scripts"
        sources = {p.relative_to(root.parent).as_posix(): p.read_text() for p in root.rglob("*.java")}
        self.assertTrue(sources)
        changed = {path: range(1, text.count("\n") + 2) for path, text in sources.items()}
        self.assertEqual(list(layout_findings(sources, changed, {})), [])

    def test_checker_sources_as_production(self):
        root = Path(__file__).resolve().parents[1] / "scripts"
        sources = {"src/main/java/" + p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*.java")}
        self.assertTrue(sources)
        changed = {path: range(1, text.count("\n") + 2) for path, text in sources.items()}
        rules = DECLARATIONS | API | ERRORS | WARNINGS | {"abstract-contract", "log-json"}
        new_checkers = ("ApiUsageRules.java:", "DeclarationRules.java:", "JavaStandardRules.java:", "ControlFlowReadability.java:")
        findings = [(key, message) for key, message in layout_findings(sources, changed, {})
                    if key in rules or any(name in message for name in new_checkers)]
        self.assertEqual(findings, [])

    def test_declarations(self):
        source = """
package Bad;
abstract class order_service {
    static final int maxSize = 3;
    @Test public void Check(int _id) {}
    public void Process() {}
}
class Failure extends RuntimeException {}
interface Orders { abstract int count(); }
class OrderDTO { boolean isPaid = false; }
class Handler { public void handle() {
""" + "    run();\n" * 80 + "} }"
        self.assertTrue(DECLARATIONS <= SUGGESTIONS)
        self.assertCountEqual([r for r in scan(source) if r in DECLARATIONS], DECLARATIONS)
        safe = """
package orders;
abstract class BaseOrderService {
    static final int MAX_SIZE = 3;
    public void process(int id) {}
}
class OrderException extends RuntimeException {
    private static final long serialVersionUID = 1L;
}
interface Orders { int count(); default int total() { return count(); } }
class OrderDTO { Boolean paid; }
"""
        self.assertFalse(DECLARATIONS.intersection(scan(safe)))
        self.assertFalse(DECLARATIONS.intersection(scan(source, TEST)))
        self.assertFalse(DECLARATIONS.intersection(scan(source, changed={1})))

    def test_jdk_types(self):
        source = """
import java.util.*;
import java.util.concurrent.locks.Lock;
class Orders implements Runnable {
    private ThreadLocal<String> context = new ThreadLocal<>();
    private java.sql.Timestamp created;
    public void run() {}
    public void check(Lock lock, List<String> items, Integer number) {
        context.set("x");
        new Date().getYear();
        new Date().getTime();
        new Timer();
        number.parseInt("2");
        List.of("x").add("y");
        Arrays.asList("x").clear();
        String[] array = (String[]) items.toArray();
        lock.lock();
    }
}
"""
        self.assertTrue(API <= SUGGESTIONS)
        self.assertCountEqual([r for r in scan(source) if r in API], API)
        safe = """
import java.util.*;
import java.util.concurrent.locks.Lock;
class Orders implements Runnable {
    private static final ThreadLocal<String> CONTEXT = new ThreadLocal<>();
    private java.time.Instant created;
    @Override public void run() {}
    public void check(Lock lock, List<String> items) {
        lock.lock();
        try {
            CONTEXT.set("x");
            System.currentTimeMillis();
            Integer.parseInt("2");
            new ArrayList<>(List.of("x")).add("y");
            Arrays.asList("x").set(0, "y");
            String[] array = items.toArray(new String[0]);
        } finally {
            CONTEXT.remove();
            lock.unlock();
        }
    }
}
"""
        self.assertFalse(API.intersection(scan(safe)))
        before = safe.replace('CONTEXT.set("x");', "").replace("lock.lock();", 'CONTEXT.set("x");')
        self.assertFalse(API.intersection(scan(before)))
        wrong = safe.replace("lock.unlock()", "other.unlock()").replace("CONTEXT.remove()", "another.remove()")
        self.assertEqual(API.intersection(scan(wrong)), {"lock-cleanup", "thread-local-cleanup"})
        callback = safe.replace('CONTEXT.set("x");', 'Runnable task = () -> CONTEXT.set("x");')
        self.assertEqual(API.intersection(scan(callback)), {"thread-local-cleanup"})

    def test_token_boundaries_and_overloads(self):
        source = """import org.apache.commons.beanutils.BeanUtils;
import ch.qos.logback.classic.Logger;
class Orders {
    void save() {}
    void check() {
\tif(true) { save(1,2); } //why
    }
    void save(int a, int b) {}
}"""
        safe = r'''import org.slf4j.Logger;
class Orders {
    void save() {}
    void save(int a, int b) {}
    void check() {
        if (true) { save( //
            1, //
            2); } // explanation
        String sample = "if(true) //why a,b";
        String block = """
            if(true) //why a,b
            """;
    }
}'''
        rules = {"overload-order", "logging-facade", "bean-copy", "tab-indent", "keyword-space", "comma-space", "comment-space"}
        self.assertEqual(rules.intersection(scan(source)), rules)
        self.assertFalse(rules.intersection(scan(safe)))
        self.assertFalse(rules.intersection(scan(source, changed={3})))

    def test_mapper_contract_scope(self):
        source = """package com.clougence.pay.mapper;
interface PayOrderMapper {
    int update(long id, String state);
    default void reset() {}
}
@Mapper interface Orders { int count(); }
interface PaymentProvider { int query(); }
abstract class BaseMapper { abstract int size(); }
"""
        rules = scan(source)
        self.assertEqual(rules.count("abstract-contract"), 2)
        self.assertEqual(rules.count("mapper-param"), 2)
        self.assertIn("mapper-method-body", rules)
        self.assertNotIn("empty-interface-default", rules)
        self.assertNotIn("abstract-contract", scan(source, changed={3, 6}))
        self.assertEqual(scan(source, changed={7, 8}).count("abstract-contract"), 2)

    def test_contract_and_logs(self):
        source = """interface Orders {
            int count();
            default void report(Object value) { log.info("Value {}", JSON.toJSONString(value)); }
        }"""
        safe = source.replace("int count()", "/** Number of active orders. */ int count()").replace("JSON.toJSONString(value)", "value")
        rules = {"abstract-contract", "log-json"}
        self.assertEqual(rules.intersection(scan(source)), rules)
        self.assertFalse(rules.intersection(scan(safe)))

    def test_test_calls_and_loop_body(self):
        source = "class OrdersTest { @Test void first() { second(); } @Test void second() {} }"
        self.assertIn("test-order", scan("@TestMethodOrder(Order.class) " + source, TEST))
        self.assertNotIn("test-order", scan(source, TEST))
        self.assertIn("test-calls-test", scan(source, TEST))
        self.assertNotIn("test-calls-test", scan(source.replace("@Test void second", "void second"), TEST))
        self.assertNotIn("test-calls-test", scan(source))
        self.assertIn("brace", scan("class Orders { void poll() { while (ready); } }"))
        self.assertNotIn("brace", scan("class Orders { void poll() { while (ready) {} } }"))

    def test_mappings(self):
        xml = """<mapper namespace="orders">
<select resultType="java.util.HashMap">SELECT o.* FROM orders o ORDER BY ${column}</select>
<select resultClass="Order">SELECT id FROM orders</select>
</mapper>"""
        self.assertEqual(codes(xml_findings("Orders.xml", xml)), {"map-result", "mapper-substitution", "select-star", "result-class"})
        safe = """<mapper namespace="orders"><!-- ${ignore} -->
<select resultMap="Order"><![CDATA[SELECT count(*) FROM orders WHERE id = #{id}]]></select>
<select resultType="string">SELECT 'select *' /* ${ignore} */ FROM orders</select></mapper>"""
        self.assertEqual(list(xml_findings("Orders.xml", safe)), [])
        self.assertEqual(codes(xml_findings("Orders.xml", "<mapper>")), {"xml-parse"})
        self.assertEqual(list(xml_findings("Orders.xml", "<mapper/>")), [])

    def test_maven(self):
        dep = "<dependency><groupId>org</groupId><artifactId>a</artifactId><version>{}</version></dependency>"
        pom = '<project xmlns="http://maven.apache.org/POM/4.0.0"><dependencies>{}</dependencies></project>'
        source = pom.format(dep.format("1") + dep.format("2-SNAPSHOT"))
        self.assertEqual(codes(xml_findings("pom.xml", source)), {"snapshot-dependency", "dependency-version"})
        self.assertFalse(list(xml_findings("pom.xml", pom.format(dep.format("1")))))
        self.assertFalse(list(xml_findings("other.xml", source)))

    def test_mysql(self):
        source = """CREATE TABLE BadName (id bigint, Amount DOUBLE, memo varchar(5001), KEY bad (id), FOREIGN KEY(id) REFERENCES other(id));
CREATE PROCEDURE run() SELECT * FROM orders;
SELECT count(1) FROM orders;
DELETE FROM orders;"""
        self.assertEqual(codes(mysql_findings(source)), {"table-name", "column-name", "table-fields", "index-name", "approximate-column", "wide-varchar", "foreign-key",
                                                       "stored-procedure", "select-star", "count-rows", "physical-delete"})
        safe = """CREATE TABLE order_item (id bigint, create_time datetime, update_time datetime, amount decimal(12,2), memo varchar(5000), KEY idx_id (id));
SELECT COUNT(*) FROM orders; -- delete from orders
SELECT 'SELECT *', 'COUNT(1)' FROM orders; /* CREATE PROCEDURE run */"""
        self.assertEqual(list(mysql_findings(safe)), [])

    def test_pay_schema_contract(self):
        source = """CREATE TABLE pay_contract_file (
            contract_id bigint, sort_order int, gmt_create datetime, gmt_modified datetime,
            PRIMARY KEY (contract_id, sort_order));"""
        self.assertEqual(list(mysql_findings(source, pay=True)), [])
        self.assertEqual(codes(mysql_findings(source)), {"table-fields"})
        for missing in ("gmt_create", "gmt_modified", "PRIMARY KEY"):
            self.assertEqual(codes(mysql_findings(source.replace(missing, "other"), pay=True)), {"table-fields"})

    def test_git_scopes(self):
        with TemporaryDirectory() as folder:
            repo = init_repo(Path(folder))
            write_and_commit(repo, "README.md", "base")
            for name, text in [(MAIN, "public class Orders { public void Check() {} }"),
                               ("orders.sql", "SELECT * FROM orders;"),
                               ("Orders.xml", '<mapper namespace="orders"><select>SELECT ${field} FROM orders</select></mapper>')]:
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text + "\n")
            self.assertNotIn("[select-star]", run_format(repo).stdout)
            git(repo, "add", ".")
            (repo / "orders.sql").write_text("SELECT id FROM orders;\n")
            self.assertNotIn("[select-star]", run_format(repo, "--mysql", "--file", "orders.sql").stdout)
            for options in (["--staged"], ["--base", "HEAD~1"]):
                if "--base" in options:
                    git(repo, "commit", "-m", "add cases")
                result = run_format(repo, "--mysql", *options)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                for rule in ("member-name", "mapper-substitution", "select-star"):
                    self.assertIn(f"[{rule}]", result.stdout)
