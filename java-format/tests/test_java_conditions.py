from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import layout_findings


PATH = "src/main/java/Planner.java"


def check(source, changed):
    return [(rule, int(detail.split(":")[1]))
            for rule, detail in layout_findings({PATH: source}, {PATH: set(changed)}, {})
            if rule in {"complex-ternary", "boolean-flags"}]


class ConditionTests(unittest.TestCase):
    def test_simple_choices_and_comparisons_stay_inline(self):
        source = """public class Planner {
    int size(boolean ready, boolean saved, int count) {
        int limit = count > 0 ? count : 1;
        int step = ready ? saved ? 2 : 3 : 4;
        int max = !(ready && saved) ? 5 : 6;
        int offset = saved
            ? 1
            : 2;
        return ready ? limit : offset;
    }
}
"""
        self.assertEqual(check(source, range(1, 12)), [
            ("complex-ternary", 4), ("complex-ternary", 5), ("complex-ternary", 6),
        ])
        self.assertEqual(check(source, [8, 9]), [("complex-ternary", 6)])

    def test_flags_require_a_matching_local_signature(self):
        source = """public class Planner {
    private void plan(int page, boolean append, boolean overwrite) {}
    private void trace(Object... args) {}
    void run(Driver driver, boolean replace) {
        plan(1, true, false);
        this.plan(2, (false), true);
        plan(1, replace, false);
        driver.plan(1, true, true);
        trace(1, true, false);
    }
}
"""
        self.assertEqual(check(source, range(1, 12)), [("boolean-flags", 5), ("boolean-flags", 6)])
        overload = "    private void plan(long page, boolean append, boolean overwrite) {}\n"
        self.assertEqual(check(source.replace("    void run", overload + "    void run"), range(1, 14)), [])
        varargs = "    private void plan(long page, boolean... options) {}\n"
        self.assertEqual(check(source.replace("    void run", varargs + "    void run"), range(1, 14)), [])

    def test_nested_operators_inside_casts_and_calls(self):
        source = """public class Planner {
    void run(boolean a, boolean b) {
        int x = a ? (int)(b ? 1L : 2L) : 3;
        int y = a ? Math.max(b ? 2 : 3, 5) : 0;
        int z = (a || b) == a ? 1 : 0;
        send(a ? () -> b ? 0 : 1 : null);
    }
}
"""
        self.assertEqual(check(source, range(1, 10)), [
            ("complex-ternary", 3), ("complex-ternary", 4), ("complex-ternary", 5),
        ])
