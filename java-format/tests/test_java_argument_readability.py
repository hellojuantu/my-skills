from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import java_layout, layout_findings


RULES = {"mixed-arguments", "complex-argument"}


def example(body):
    return "public class Example {\n    void run() {\n" + body + "\n    }\n}\n"


class JavaArgumentReadabilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources = {
            "Amount.java": example("        pay((price * quantity - discount) * (100 + tax) / 100);"),
            "Range.java": example("""        new Range(start + step * lower(index), end - step * upper(index),
                  unit);"""),
            "Page.java": example("""        query(account, page,
              size, order);"""),
            "Nested.java": example("""        submit(query(page, size,
                     order), timeout);"""),
            "Callback.java": example("""        run(value -> {
                return value;
            }, account, page,
               size);"""),
            "Wrapped.java": example("""        query( //
            account, page, //
            size //
        );"""),
            "Message.java": "public class Message { void show(String prefix) { display(prefix + p * q + s * t); } }",
            "Allowed.java": example("""        query((page - 1) * size, size + 1, order);
        pay(amount, currency, scale);
        new Range(
            start,
            end,
            unit);
        String prefix = "Result";
        save(prefix + owner + type + key + suffix);
        save(prefix + quantity * cost + tax * rate);
        save("Total: " + price * quantity + tax * rate + fee);
        save(price * quantity + tax * rate + " USD");
        log("a,b,c", nested(a, b, c), Map.<String, Integer>of());
        run(account, page,
            value -> {
                return value * multiplier + offset * scale + delta;
            });
        run(account, page,
            new Runnable() {
                public void run() {}
            });
        run(account, value -> value * multiplier + offset * scale + delta);
        run(account, value -> {
            return value + 1;
        },
            timeout);
        query( //
            account, //
            page, //
            size //
        );"""),
        }
        cls.findings = {path: [] for path in sources}
        for path, rule, bounds, _ in java_layout(sources):
            if rule in RULES:
                cls.findings[path].append((rule, bounds))

    def test_amount_and_range_calculations(self):
        self.assertEqual(self.findings["Amount.java"], [("complex-argument", (3, 3))])
        self.assertCountEqual(self.findings["Range.java"], [
            ("complex-argument", (3, 3)),
            ("mixed-arguments", (3, 4)),
        ])

    def test_only_top_level_argument_breaks_count(self):
        for name in ["Page.java", "Nested.java"]:
            with self.subTest(name=name):
                self.assertEqual(self.findings[name], [("mixed-arguments", (3, 4))])

    def test_simple_offsets_text_and_callback_bodies_are_ignored(self):
        self.assertEqual(self.findings["Allowed.java"], [])
        self.assertEqual(self.findings["Message.java"], [])

    def test_check_resumes_after_multiline_callback(self):
        self.assertEqual(self.findings["Callback.java"], [("mixed-arguments", (5, 6))])

    def test_explicit_wraps_stay_with_the_existing_checker(self):
        self.assertEqual(self.findings["Wrapped.java"], [])

    def test_changes_outside_arguments_do_not_activate_historical_findings(self):
        source = example("""        query(account, page,
              size, value -> {
                  return value;
              });
        pay(
            (price * quantity - discount) * (100 + tax) / 100,
            currency);""")
        sources = {"Touched.java": source, "Other.java": source}
        additions = {"Touched.java": {4, 8}, "Other.java": {5, 9}}
        findings = [(rule, line.split(":")[:2]) for rule, line in layout_findings(sources, additions, {}) if rule in RULES]
        self.assertCountEqual(findings, [
            ("mixed-arguments", ["Touched.java", "3"]),
            ("complex-argument", ["Touched.java", "8"]),
        ])


if __name__ == "__main__":
    unittest.main()
