import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_java_call_wrap import call_violation, violations_in_sources
from check_java_format import java_layout


class JavaPredicateChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = """public class Probe {
    interface Logger { void error(String format, Object... details); }
    interface Event { String getMessage(); }
    private boolean ready(String text) { return true; }
    public boolean ready(int count) { return true; }
    private boolean valid() { return true; }
    private boolean active() { return true; }
    boolean stop() { return !active(); }
    class Child { boolean enabled() { return Probe.this.active(); } }
    class Other { public boolean complete() { return false; } }
    private boolean complete() { return true; }
    boolean run() { return !ready(1) && !(!valid()) && !complete(); }

    void test(Logger log, Event event, Throwable problem) {
        log.error("Event {}", event.getMessage());
        log.error("Problem {}", problem.getMessage());
        log.error("Problem {} at {}", problem.getMessage(), "op");
        log.error("Problem " + problem);
        log.error("Problem {} at {}", problem.getMessage(), "op", problem);
        try { run(); } catch (Exception ignored) { ; }
        try { run(); } catch (Exception ignored) { /**/ }
        try { run(); } catch (Exception ignored) { /* Directory already removed */ }
        try { run(); } catch (Exception e) {
            log.error("Failure {} at {}", e, "open");
            log.error("Failure: " + e);
            log.error("Failure: {}", e.getMessage());
            log.error("Cause: {}", e.getCause().getMessage());
            log.error("Failure at {}", "open", (e));
            log.error("Failure", new RuntimeException(e.getMessage(), e));
            log.error("Problem {}", new RuntimeException(e.getMessage(), (Throwable) e));
            log.error("Failure", new RuntimeException(e.getMessage()));
        }
    }
}
"""
        cls.findings = {}
        lines = source.splitlines()
        for _, rule, bounds, _ in java_layout({"Probe.java": source}):
            cls.findings.setdefault(rule, []).append(lines[bounds[0] - 1].strip())

    def test_only_unambiguous_negated_predicates_are_reported(self):
        self.assertCountEqual(self.findings["inverted-boolean"], [
            "private boolean complete() { return true; }",
            "boolean run() { return !ready(1) && !(!valid()) && !complete(); }",
        ])

    def test_stack_trace_is_not_preserved_by_formatting_the_exception(self):
        self.assertEqual(self.findings["log-error-throwable"], [
            'log.error("Problem {}", problem.getMessage());',
            'log.error("Problem {} at {}", problem.getMessage(), "op");',
            'log.error("Problem " + problem);',
            'log.error("Failure {} at {}", e, "open");',
            'log.error("Failure: " + e);',
            'log.error("Failure: {}", e.getMessage());',
            'log.error("Cause: {}", e.getCause().getMessage());',
            'log.error("Failure", new RuntimeException(e.getMessage()));',
        ])

    def test_empty_statements_and_empty_comments_are_not_handlers(self):
        self.assertEqual(self.findings.get("empty-catch"), [
            "try { run(); } catch (Exception ignored) { ; }",
            "try { run(); } catch (Exception ignored) { /**/ }",
        ])


class WrappedBooleanChecks(unittest.TestCase):
    def test_comparison_does_not_hide_a_second_argument(self):
        lines = ["send( //", "count < limit, enabled, //", "value //", ");"]
        self.assertIn("one argument per line", call_violation(lines, 0)[1])
        lines[1] = "Map.<String, Integer>of(), //"
        self.assertIsNone(call_violation(lines, 0))

    def test_only_complete_boolean_equals_arguments_need_a_name(self):
        for argument in ("Boolean.TRUE.equals(x)", "(Boolean.FALSE.equals(x))", "Boolean.TRUE.equals(read(x))"):
            with self.subTest(argument=argument):
                violation = call_violation(["send( //", argument + ", //", "name //", ");"], 0)
                self.assertIsNotNone(violation)
                self.assertIn("Name the boolean", violation[1])

        for argument in ("Boolean.TRUE.equals(x) ? 2 : 1", "Boolean.FALSE.equals(x) ? read(f) : read(t)", "enabled"):
            with self.subTest(argument=argument):
                self.assertIsNone(call_violation(["send( //", argument + " //", ");"], 0))

    def test_wrapped_equality_can_contain_a_nested_call(self):
        lines = ["send( //", "Boolean.TRUE.equals( //", "    read(x) //", ") //", ");"]
        self.assertIn("Name the boolean", call_violation(lines, 0)[1])
        lines[3] = ") ? first() : second() //"
        self.assertIsNone(call_violation(lines, 0))

    def test_unchanged_argument_does_not_hide_a_later_edited_equality(self):
        source = """send( //
    Boolean.TRUE.equals(previous), //
    name, //
    Boolean.FALSE.equals( //
        changed //
    ) //
);
"""
        for edited in (4, 5, 6):
            with self.subTest(edited=edited):
                findings = violations_in_sources({"Probe.java": source}, "", {"Probe.java": {edited}})
                self.assertEqual(len(findings), 1)
                self.assertIn("Probe.java:4: Name the boolean", findings[0])
        self.assertEqual(violations_in_sources({"Probe.java": source}, "", {"Probe.java": {3}}), [])

    def test_second_boolean_changed_on_its_own(self):
        source = "send( //\n    Boolean.TRUE.equals(previous), //\n    Boolean.FALSE.equals(changed) //\n);"
        findings = violations_in_sources({"Probe.java": source}, "", {"Probe.java": {3}})
        self.assertEqual(len(findings), 1)
        self.assertIn("Probe.java:3: Name the boolean", findings[0])
