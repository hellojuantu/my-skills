import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import MAIN_RULES, SUGGESTIONS, layout_findings
from test_java_format_integration import git, init_repo, run_format, write_and_commit


PATH = "src/main/java/Orders.java"
ERRORS = {"array-declaration", "floating-suffix", "finally-return", "fixed-list-mutation"}
WARNINGS = {
    "equals-hash-code", "split-index", "enum-field", "direct-thread", "log-concatenation",
    "boxed-equality", "floating-equality", "decimal-equality", "decimal-constructor", "week-year",
    "collection-size", "map-merge", "foreach-mutation", "executor-factory", "shared-date-format",
    "condition-assignment", "repeated-pattern", "switch-fallthrough",
}


def rules(body, path=PATH, changed=range(1, 100)):
    source = "import java.util.*;\nimport java.math.BigDecimal;\npublic class Orders {\n" + body + "\n}\n"
    return [rule for rule, _ in layout_findings({path: source}, {path: changed}, {}) if rule in ERRORS | WARNINGS]


class StandardTests(unittest.TestCase):
    def test_examples(self):
        self.assertTrue(ERRORS <= MAIN_RULES)
        self.assertTrue(WARNINGS <= SUGGESTIONS)
        found = rules("""
            enum State { NEW, PAID; public int code; }
            public boolean equals(Object other) { return this == other; }
            private static final java.text.SimpleDateFormat FORMAT = new java.text.SimpleDateFormat("YYYY-MM-dd");
            public int check(int ids[], Long a, Long b, double x, double y, List<String> items, boolean ready) {
                new Thread(() -> {}).start();
                String value = items.get(0).split(",")[1];
                log.info("Value " + value);
                float ratio = 0.5f;
                boolean same = a == b;
                boolean exact = x != y;
                BigDecimal amount = new BigDecimal(0.1);
                boolean paid = amount.equals(BigDecimal.ZERO);
                boolean empty = items.size() == 0;
                items.stream().collect(java.util.stream.Collectors.toMap(s -> s, s -> s));
                Arrays.asList("x").add("y");
                for (String item : items) { items.remove(item); }
                java.util.concurrent.Executors.newFixedThreadPool(2);
                if (ready = true) { java.util.regex.Pattern.compile("a+"); }
                switch (ids.length) { case 0: ready = false; default: break; }
                try { throw new IllegalStateException(); } finally { if (ready) { return 1; } }
            }
        """)
        self.assertCountEqual(found, ERRORS | WARNINGS)

    def test_safe_variants(self):
        self.assertEqual(rules("""
            enum State { NEW, PAID; private final int code = 1; }
            public boolean equals(Object other) { return this == other; }
            public int hashCode() { return 42; }
            public String split(String text) {
                String[] parts = text.split(",");
                log.info("Text {}", text);
                return parts.length > 1 ? parts[1] : "";
            }
            private static final java.util.regex.Pattern DIGITS = java.util.regex.Pattern.compile("[0-9]");
            public void check(int[] ids, Long a, long b, List<String> items, boolean ready) {
                float ratio = 0.5F;
                boolean same = a == b;
                boolean missing = a == null;
                BigDecimal amount = new BigDecimal("0.1");
                boolean paid = amount.compareTo(new BigDecimal(0)) == 0;
                java.time.format.DateTimeFormatter.ofPattern("YYYY-'W'ww");
                java.time.format.DateTimeFormatter.ofPattern("'YYYY' yyyy-MM-dd");
                items.stream().collect(java.util.stream.Collectors.toMap(s -> s, s -> s, (x,y) -> x));
                Arrays.asList("x").set(0, "y");
                List<String> copy = new ArrayList<>();
                for (String item : items) { copy.add(item); }
                while (ready = items.isEmpty()) { break; }
                if (ready == true) { ready = false; }
                switch (ids.length) { case 0: case 1: ready = false; /* fall through */ default: break; }
                switch (ids.length) { case 0 -> ready = false; default -> ready = true; }
                try { return; } finally {
                    Runnable task = () -> { return; };
                    class Local { void finish() { return; } }
                }
            }
        """), [])

    def test_unresolved_dependencies_and_same_names(self):
        self.assertEqual(rules("""
            static class BigDecimal { BigDecimal(double d) {} }
            static class Arrays { static List<String> asList() { return new ArrayList<>(); } }
            public void test(Missing client) {
                new BigDecimal(0.1);
                Arrays.asList().add("x");
                client.size();
                java.time.format.DateTimeFormatter.ofPattern("YYYYMMdd");
            }
        """), ["week-year"])

    def test_scope_and_modes(self):
        body = "public boolean same(Long a, Long b) { return a == b; }"
        self.assertEqual(rules(body, changed={3}), [])
        self.assertEqual(rules(body, path="src/test/java/Orders.java"), [])
        with TemporaryDirectory() as folder:
            repo = init_repo(Path(folder))
            write_and_commit(repo, "README.md", "base")
            path = repo / PATH
            path.parent.mkdir(parents=True)
            path.write_text("public class Orders {\n    " + body + "\n}\n")
            git(repo, "add", PATH)
            for args in ([], ["--staged"], ["--base", "HEAD~1", "--head", "HEAD"]):
                if "--base" in args:
                    git(repo, "commit", "-m", "change")
                result = run_format(repo, *args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.count("[boxed-equality]"), 1, result.stdout)
            path.write_text("public class Orders { public float rate() { return 1.0f; } }\n")
            result = run_format(repo)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("uppercase F", result.stdout)
