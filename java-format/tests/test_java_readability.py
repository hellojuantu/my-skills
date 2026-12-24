import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import SUGGESTIONS, layout_findings
from test_java_format_integration import git, init_repo, run_format, write_and_commit


RULES = {"nested-condition-call", "compound-comparison", "argument-conversion", "mixed-logic", "deep-nesting"}
PATH = "src/main/java/Checkout.java"


def source(body):
    return "public class Checkout {\n    public void run() {\n" + body + "\n    }\n}\n"


def warnings(body, changed=None, path=PATH):
    findings = layout_findings({path: source(body)}, {path: range(1, 100) if changed is None else changed}, {})
    return [rule for rule, _ in findings if rule in RULES | {"complex-condition"}]


class ReadabilityTests(unittest.TestCase):
    def test_business_conditions(self):
        cases = [
            ('!order.getOrderNo().equals(session.getMetadata().get(ORDER_NO)) || '
             '!attempt.getAttemptNo().equals(session.getMetadata().get(ATTEMPT_NO))', ["nested-condition-call"]),
            ('!attempt.getProviderSessionId().equals(session.getId()) || session.getMetadata() == null', []),
            ('!order.getAmountMinor().equals(session.getAmountTotal()) || '
             '!order.getCurrency().equalsIgnoreCase(session.getCurrency())', ["compound-comparison"]),
            ('!Objects.equals(x.id(), y.id()) && !Objects.equals(x.name(), y.name())', ["compound-comparison"]),
            ('!SUPPORTED_CURRENCY.equalsIgnoreCase(order.getCurrency()) || foreignCurrency(response.getTransCurrency())'
             ' || foreignCurrency(response.getSettleCurrency())', []),
            ('paid && isBlank(session.getPaymentIntent())', []),
            ('!orderMatched || !attemptMatched', []),
            ('valid && ready || forced && authorized', ["complex-condition", "mixed-logic"]),
            ('(valid && ready) || (forced && authorized)', ["complex-condition"]),
            ('ready && (saved || forced)', []),
            ('a || b || c', []),
            ('a && (b && c || d)', ["complex-condition", "mixed-logic"]),
        ]
        for condition, expected in cases:
            with self.subTest(condition=condition):
                self.assertCountEqual(warnings("if (" + condition + ") { reject(); }"), expected)

    def test_argument_conversions(self):
        for body in ("client.connect(host, Integer.parseInt(config.getPort()), ZoneId.of(config.getTimeZone()));",
                     "new Client(ObDsUtil.toLogProxyZoneId(config.getSrcTimeZone()));",
                     "send(LocalDate.parse(date));", "save(mapper.convertValue(body, Model.class));"):
            self.assertEqual(warnings(body), ["argument-conversion"])
        for body in ("int port = Integer.parseInt(input);\nconnect(host, port);",
                     "send(user.getName(), user.isReady(), user.toString());",
                     "send(List.of(a, b), String.valueOf(count));", "run(() -> Integer.parseInt(s));"):
            self.assertEqual(warnings(body), [])

    def test_argument_scope_and_standard_helpers(self):
        for body in ("items.collect(Collectors.toMap(Item::id, Item::name));",
                     "send(values.toArray(new String[0]));", "send(Objects.toString(value));"):
            self.assertEqual(warnings(body), [])
        body = "client.connect(\n    Integer.parseInt(text),\n    ZoneId.of(zone)\n);"
        self.assertEqual(warnings(body, {5}), ["argument-conversion"])

    def test_nesting_and_scopes(self):
        self.assertEqual(warnings("if (a) { if (b) { if (c) { if (d) { run(); } } } }"), ["deep-nesting"])
        self.assertEqual(warnings("for (Item x : items) { while (ready) { if (x.ok()) { run(); } } }"), ["deep-nesting"])
        self.assertEqual(warnings("if (a) { if (b) { if (c) {} else if (d) {} } }"), ["deep-nesting"])
        self.assertEqual(warnings("if (a) {} else if (b) {} else if (c) {} else if (d) {}"), [])
        self.assertEqual(warnings("if (a) { if (b) { run(() -> { if (c) { run(); } }); } }"), [])
        self.assertEqual(warnings("if (a) { if (b) { class Local { void test() { if (c) { run(); } } } } }"), [])
        self.assertEqual(warnings("if (a) {\n if (b) {\n  if (c) {\n   run();\n  }\n }\n}", {6}), [])

    def test_try_nesting(self):
        body = """try (Input in = open()) {
    while (ready) {
        if (valid) {
            try (Reader reader = read(in)) {
                if (done) { return; }
            }
        }
    }
}"""
        self.assertEqual(warnings(body), ["deep-nesting"])
        self.assertEqual(warnings(body, {5}), ["deep-nesting"])
        self.assertEqual(warnings(body, {7}), [])
        self.assertEqual(warnings("if (a) { while (b) { try { run(); } finally { close(); } } }"), ["deep-nesting"])
        self.assertEqual(warnings("try { run(); } catch (Exception e) { if (a) { log(e); } } finally { if (b) { close(); } }"), [])
        self.assertEqual(warnings("try (A a = open(); B b = open()) { if (ok) { run(); } }"), [])

    def test_only_production_changes_warn(self):
        self.assertTrue(RULES <= SUGGESTIONS)
        body = "if (a || b && c) { work(); }"
        self.assertEqual(warnings(body, {4}), [])
        self.assertEqual(warnings(body, path="src/test/java/Checkout.java"), [])
        with TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init")
            path = repo / PATH
            path.parent.mkdir(parents=True)
            path.write_text(source(body))
            git(repo, "add", PATH)
            for args in ((), ("--staged",), ("--base", "HEAD~1")):
                if args and args[0] == "--base":
                    git(repo, "commit", "-m", "Mixed logic")
                result = run_format(repo, *args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Warning: " + PATH + ":3:", result.stdout)
                self.assertIn("[mixed-logic]", result.stdout)
