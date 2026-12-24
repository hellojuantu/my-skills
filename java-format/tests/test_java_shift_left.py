import os
import shlex
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_java_format_integration import FORMAT_SCRIPT, git, init_repo, run_format, write_and_commit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import layout_findings


class ChangeScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = init_repo(Path(tmp.name))
        write_and_commit(self.repo, "README", "base\n")

    def write(self, name, source):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        return path

    def check(self, expected, *args):
        result = run_format(self.repo, *map(str, args))
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def test_help_explains_scope_and_exit_codes(self):
        output = self.check(0, "--help")
        examples = output.split("Examples\n")[1].split("\n\n")[0].splitlines()
        self.assertEqual(len(examples), 3)
        for example in examples:
            self.assertEqual(shlex.split(example)[:2], ["python3", str(FORMAT_SCRIPT)])
        help_text = " ".join(output.split())
        for term in ("--all --file", "--format-preview --file", "--staged", "--base", "--head",
                     "--exclude", ".java-format-ignore", "--mysql", "--single-table",
                     "--idea-profile", "--idea-report", "--no-idea", "IDEA_INSPECT",
                     "--repo", "CC_ECLIPSE_FORMATTER_JAR", "codeformat.xml", "../.idea/eclipseCodeFormatter.xml",
                     "failed launcher returns 2",
                     "0 passed", "1 failed", "2 incomplete"):
            self.assertIn(term, help_text)

    def test_help_preserves_percent_and_spaces_in_script_path(self):
        folder = self.repo / "100% ready"
        folder.symlink_to(FORMAT_SCRIPT.parent, target_is_directory=True)
        script = folder / FORMAT_SCRIPT.name
        with patch("test_java_format_integration.FORMAT_SCRIPT", script):
            output = self.check(0, "--help")
        example = output.split("Examples\n")[1].splitlines()[0]
        self.assertEqual(shlex.split(example)[:2], ["python3", str(script)])

    def test_preview_rejects_lint_filters_and_inspections(self):
        for options in (["--exclude", "vendor"], ["--mysql"], ["--single-table"],
                        ["--idea-profile", "profile.xml"], ["--idea-report", "report.xml"]):
            with self.subTest(options=options):
                result = run_format(self.repo, "--format-preview", "--file", "Demo.java", *options)
                self.assertEqual(result.returncode, 2)
                self.assertIn("error:", result.stderr)

    def test_default_checks_whole_changed_files_only(self):
        name = "src/main/java/Old.java"
        old = "public class Old {\n    private void run(int unused) {}\n}\n"
        write_and_commit(self.repo, name, old)
        write_and_commit(self.repo, "Other.java", "public class Other {}  \n")
        self.write(name, old.replace("class Old", "class Old extends Object"))
        output = self.check(1)
        self.assertIn("unused parameter 'unused'", output)
        self.assertNotIn("Other.java", output)
        self.assertNotIn("unused parameter", self.check(0, "--diff"))
        self.assertIn("trailing whitespace", self.check(1, "--file", "Other.java"))

    def test_worktree_scope_for_xml_and_sql(self):
        xml = '<mapper namespace="demo"><select id="find">SELECT * FROM demo</select></mapper>\n'
        sql = "SELECT * FROM demo;\n"
        for name, text in [("Demo.xml", xml), ("demo.sql", sql)]:
            write_and_commit(self.repo, name, text)
            self.write(name, text + "\n")
        self.assertEqual(self.check(0, "--mysql").count("[select-star]"), 2)
        self.assertNotIn("[select-star]", self.check(0, "--diff", "--mysql"))
        self.assertEqual(self.check(0, "--mysql", "--file", "demo.sql").count("[select-star]"), 1)

    def test_all_includes_unchanged_sources_and_respects_file_scope(self):
        java = "src/main/java/Old.java"
        write_and_commit(self.repo, java, "public class Old { private void run(int unused) {} }  \n")
        write_and_commit(self.repo, "OrderMapper.xml", '<mapper namespace="orders"><select>SELECT ${field} FROM orders</select></mapper>\n')
        write_and_commit(self.repo, "orders.sql", "SELECT * FROM orders;\n")
        self.assertIn("Changed Java files (0)", self.check(0))
        report = self.write("report.xml", """<problems><problem><file>src/main/java/Old.java</file><line>1</line>
<problem_class severity="ERROR" id="Demo">Existing error</problem_class></problem></problems>""")
        output = self.check(1, "--all", "--mysql", "--idea-report", report)
        for expected in ("All Java files (1)", "trailing whitespace", "unused parameter 'unused'",
                         "[mapper-substitution]", "[select-star]", "[Demo]", "IDEA findings on all lines: 1"):
            self.assertIn(expected, output)
        limited = self.check(1, "--all", "--file", java)
        self.assertIn("unused parameter 'unused'", limited)
        self.assertNotIn("[mapper-substitution]", limited)

    def test_all_reads_current_nonignored_files_without_head(self):
        with TemporaryDirectory() as directory:
            self.repo = init_repo(Path(directory))
            self.write(".gitignore", "Ignored.java\n")
            self.write("Ignored.java", "invalid java")
            self.write("Removed.java", "invalid java")
            staged = self.write("Staged.java", "invalid java")
            git(self.repo, "add", "Staged.java", "Removed.java")
            (self.repo / "Removed.java").unlink()
            staged.write_text("public class Staged {}\n")
            self.write("with space/New.java", "public class New {}\n")
            (self.repo / "Link.java").symlink_to(staged)
            output = self.check(0, "--all")
            self.assertIn("All Java files (2)", output)
            self.assertIn("with space/New.java", output)
            self.assertIn("Staged.java", output)
            linked = self.check(0, "--all", "--file", "Link.java")
            self.assertIn("All Java files (0)", linked)
            for flag in ("--staged", "--format-preview", "--base", "--head"):
                self.check(2, "--all", flag, *(["HEAD"] if flag in ("--base", "--head") else []))

    def test_exclusions_apply_to_all_lint_inputs(self):
        write_and_commit(self.repo, ".java-format-ignore", "# vendored files\npstack/\n")
        self.write("pstack/Old.java", "public class Old { private void run(int unused) {} }\n")
        self.write("pstack/OrderMapper.xml", '<mapper namespace="orders"><select>SELECT ${field} FROM orders</select></mapper>\n')
        self.write("pstack/orders.sql", "SELECT * FROM orders;\n")
        self.write("copy/pstack/Old.java", "public class Old {}\n")
        self.write("other/Bad.java", "invalid java")
        report = self.write("report.xml", """<problems><problem><file>pstack/Old.java</file><line>1</line>
<problem_class severity="ERROR" id="Demo">Excluded</problem_class></problem></problems>""")
        git(self.repo, "add", ".")
        for scope in ([], ["--all"], ["--staged"]):
            idea = [] if "--staged" in scope else ["--idea-report", report]
            output = self.check(0, *scope, "--mysql", "--exclude", "other", *idea)
            self.assertIn("  copy/pstack/Old.java", output)
            for excluded in ("  pstack/Old.java", "[Demo]", "[mapper-substitution]", "[select-star]", "unused parameter"):
                self.assertNotIn(excluded, output)
        self.check(2, "--all", "--exclude", "../outside")

    def test_default_idea_worktree(self):
        name = "src/main/java/Queue.java"
        self.write(name, "public class Queue { public int submit() { return 1; } }\n")
        launcher = self.write("inspect.sh", """#!/bin/sh
set -eu
grep -q 'class="UnusedReturnValue".*level="WARNING"' "$2"
grep -q 'class="DivideByZero".*level="ERROR"' "$2"
grep -q 'class="SlowListContainsAll".*level="WARNING"' "$2"
cat > "$3/UnusedReturnValue.xml" <<'XML'
<problems><problem><file>src/main/java/Queue.java</file><line>1</line>
<problem_class severity="WARNING" id="UnusedReturnValue">Unused result</problem_class>
<description>Return value of the method is never used</description></problem></problems>
XML
if [ -f emit-error ]; then
    cat > "$3/DivideByZero.xml" <<'XML'
<problems><problem><file>src/main/java/Queue.java</file><line>1</line>
<problem_class severity="ERROR" id="DivideByZero">Division by zero</problem_class></problem></problems>
XML
fi
""")
        launcher.chmod(0o755)
        with patch.dict(os.environ, IDEA_INSPECT=str(launcher)):
            self.assertIn("no .idea project", self.check(0))
            (self.repo / ".idea").mkdir()
            self.assertIn("[UnusedReturnValue]", self.check(0, "--file", name))
            self.assertIn("[UnusedReturnValue]", self.check(0))
            self.assertNotIn("[UnusedReturnValue]", self.check(0, "--no-idea"))
            git(self.repo, "add", name)
            self.assertNotIn("[UnusedReturnValue]", self.check(0, "--staged"))
            (self.repo / "emit-error").touch()
            output = self.check(1)
            self.assertIn(f"Error: {name}:1: [DivideByZero] Division by zero", output)
            self.assertIn(f"Warning: {name}:1: [UnusedReturnValue]", output)
            launcher.write_text("#!/bin/sh\nexit 1\n")
            self.check(2)

    def test_ignored_private_return_on_unchanged_signature(self):
        name = "Checkout.java"
        source = """public class Checkout {
    private long checkoutExpiresAt() {
        return 1L;
    }

    public void validate() {
        System.out.println(checkoutExpiresAt());
    }
}
"""
        write_and_commit(self.repo, name, source)
        path = self.write(name, source.replace("System.out.println(checkoutExpiresAt());", "checkoutExpiresAt();"))
        warning = "Checkout.checkoutExpiresAt: return value is never used"
        self.assertIn(warning, self.check(0, "--file", name))
        path.write_text(source.replace("System.out.println", "checkoutExpiresAt(); System.out.println"))
        self.assertNotIn(warning, self.check(0))
        path.write_text(source.replace("System.out.println(checkoutExpiresAt());",
                                       "checkoutExpiresAt(); java.util.function.LongSupplier getter = this::checkoutExpiresAt;"))
        self.assertNotIn(warning, self.check(0))

    def test_only_selected_file_even_when_another_untracked_file_does_not_parse(self):
        self.write("Unfinished.java", "public class Unfinished {")
        name = "module with spaces/src/main/java/Quote.java"
        path = self.write(name, "public class Quote { private void check(int lost) {} }\n")
        self.assertIn("unused parameter 'lost'", self.check(1, "--file", name))
        path.write_text("public class Quote {}\n")
        self.assertNotIn("Unfinished", self.check(0, "--file", path))
        self.check(2, "--file", "missing.java")
        self.check(2, "--file", "../outside.java")
        self.check(2, "--base", "HEAD", "--staged")

    def test_index_isolated_in_both_directions_and_matches_committed_diff(self):
        path = "src/main/java/Quote.java"
        java = self.write(path, "public class Quote { private void run(int unused) {} }\n")
        mapper = self.write("m.xml", '<mapper><select>SELECT * FROM orders WHERE price > 0</select></mapper>\n')
        git(self.repo, "add", ".")
        java.write_text("public class Quote {}\n")
        mapper.write_text("<mapper/>\n")
        self.write("Broken.java", "??")
        output = self.check(1, "--staged")
        self.assertIn("unused parameter 'unused'", output)
        self.assertIn("m.xml:1:", output)
        self.assertNotIn("Broken.java", output)
        git(self.repo, "commit", "-qm", "staged")
        self.assertEqual(output, self.check(1, "--base", "HEAD^"))
        git(self.repo, "add", path, "m.xml")
        java.write_text("bad")
        mapper.write_text("<mapper>id > 0</mapper>\n")
        self.check(0, "--staged")

    def test_staging_the_first_commit_uses_only_the_index(self):
        with TemporaryDirectory() as directory:
            repo = init_repo(Path(directory))
            path = repo / "src/main/java/Order.java"
            path.parent.mkdir(parents=True)
            path.write_text("public class Order { private long count = 2l; }\n")
            git(repo, "add", ".")
            path.write_text("public class Order { private long count = 2L; }\n")
            result = run_format(repo, "--staged")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("uppercase L", result.stdout)

    def test_idea_defaults_to_java_code_for_report_and_launcher(self):
        name = "src/test/java/Example.java"
        self.write(name, "public class Example {}\n")
        self.write("schema.sql", "SELECT 1;\n")
        self.write("Mapper.xml", "<mapper/>\n")
        self.write("build.gradle", "dependencies {}\n")
        report = self.write("report.xml", """<problems>
<problem><file>schema.sql</file><line>1</line><problem_class id="SqlResolveInspection" severity="ERROR"/></problem>
<problem><file>Mapper.xml</file><line>1</line><problem_class id="XmlUnresolvedReference" severity="ERROR"/></problem>
<problem><file>build.gradle</file><line>1</line><problem_class id="VulnerableLibrariesLocal" severity="ERROR"/></problem>
<problem><file>src/test/java/Example.java</file><line>1</line><language>MySQL</language>
<problem_class id="SqlResolveInspection" severity="ERROR"/></problem>
<problem><file>src/test/java/Example.java</file><line>1</line><language>JAVA</language>
<problem_class id="SpellCheckingInspection" severity="WARNING"/></problem>
<problem><file>src/test/java/Example.java</file><line>1</line><language>JAVA</language>
<problem_class id="Annotator" severity="ERROR"/>
<description>&lt;type&gt; expected, got 'VARCHAR_IGNORECASE' #loc</description></problem>
<problem><file>src/test/java/Example.java</file><line>1</line><language>JAVA</language>
<problem_class id="DataFlowIssue" severity="WARNING"/></problem></problems>""")
        launcher = self.write("inspect.sh", '#!/bin/sh\ncp report.xml "$3/issues.xml"\n')
        launcher.chmod(0o755)
        self.write(".idea/misc.xml", "<project/>")
        with patch.dict(os.environ, IDEA_INSPECT=str(launcher)):
            for args in [("--mysql", "--idea-report", report), ()]:
                output = self.check(0, *args)
                self.assertIn("[DataFlowIssue]", output)
                self.assertIn("IDEA findings on all lines: 1", output)
        report.write_text(report.read_text().replace("VARCHAR_IGNORECASE", "MissingJavaType"))
        self.assertIn("[Annotator]", self.check(1, "--idea-report", report))

    def test_idea_java_filter_preserves_xml_source_checks(self):
        self.write("Test.java", "public class Test {}\n")
        self.write("OrderMapper.xml", '<mapper namespace="orders"><select>SELECT id FROM t WHERE id &lt; 2</select></mapper>\n')
        report = self.write("report.xml", """<problems><problem><file>OrderMapper.xml</file><line>1</line>
<problem_class id="XmlUnresolvedReference" severity="ERROR"/></problem></problems>""")
        for args in [(), ("--file", "OrderMapper.xml")]:
            output = self.check(1, "--idea-report", report, *args)
            self.assertIn("CDATA", output)
            self.assertNotIn("[XmlUnresolvedReference]", output)

    def test_idea_preserves_distinct_java_diagnostics_on_one_line(self):
        self.write("Demo.java", "public class Demo {}\n")
        problem = """<problem><file>Demo.java</file><line>1</line>
<problem_class id="DataFlowIssue" severity="ERROR"/>
<highlighted_element>value</highlighted_element>
<offset>%d</offset><length>5</length><description>%s</description></problem>"""
        report = self.write("report.xml", "<problems>" + "".join(
            problem % item for item in [(4, "First"), (4, "Second"), (4, "First"), (12, "First")]
        ) + "</problems>")
        output = self.check(1, "--idea-report", report)
        self.assertEqual(output.count("[DataFlowIssue]"), 3)
        self.assertIn("Second", output)

    def test_mysql_idea_uses_isolated_default_and_respects_project_mappings(self):
        self.write("Demo.java", "public class Demo {}\n")
        self.write(".idea/misc.xml", "<project/>")
        options = self.write("idea.vmoptions", "-Xmx1g\n")
        launcher = self.write("inspect.sh", """#!/bin/sh
set -eu
config=$(sed -n 's/^-Didea.config.path=//p' "$IDEA_VM_OPTIONS")
if [ -f .idea/sqldialects.xml ]; then
    test -z "$config"
else
    grep -q 'DBE.Default.Dialect.*MySQL' "$config/options/other.xml"
    echo "$config" > config-path
fi
echo '<problems><problem><file>Demo.java</file><line>1</line><language>JAVA</language>
<problem_class id="DataFlowIssue" severity="ERROR"/></problem></problems>' > "$3/sql.xml"
""")
        launcher.chmod(0o755)
        args = ("--mysql", "--file", "Demo.java")
        with patch.dict(os.environ, IDEA_INSPECT=str(launcher), IDEA_VM_OPTIONS=str(options)):
            self.check(0, *args, "--no-idea")
            self.assertFalse((self.repo / "config-path").exists())
            self.assertIn("[DataFlowIssue]", self.check(1, *args))
            self.assertFalse(Path((self.repo / "config-path").read_text().strip()).exists())
            self.assertFalse((self.repo / ".idea/sqldialects.xml").exists())
            mapping = '<project><component name="SqlDialectMappings"><file url="PROJECT" dialect="MySQL"/></component></project>'
            dialect = self.write(".idea/sqldialects.xml", mapping)
            self.assertIn("[DataFlowIssue]", self.check(1, *args))
            dialect.write_text(mapping.replace("MySQL", "DB2"))
            self.check(2, *args)
            self.assertEqual(dialect.read_text(), mapping.replace("MySQL", "DB2"))
            self.assertEqual(options.read_text(), "-Xmx1g\n")

    def test_idea_global_and_local_final_inspections_override_the_hint_once(self):
        path = "src/main/java/Quote.java"
        self.write(path, """public class Quote {
    private long subtotalMinor;

    public Quote(long value) { subtotalMinor = value; }
}
""")
        report = self.write("report.xml", """<problems>
<problem><file>file://$PROJECT_DIR$/src/main/java/Quote.java</file><line>2</line>
<entry_point TYPE="field" FQNAME="Quote subtotalMinor"/>
<problem_class id="CanBeFinal" severity="WARNING"/>
<highlighted_element>subtotalMinor</highlighted_element></problem>
<problem><file>file://$PROJECT_DIR$/src/main/java/Quote.java</file><line>2</line>
<problem_class id="FieldMayBeFinal" severity="ERROR"/>
<highlighted_element>subtotalMinor</highlighted_element></problem></problems>""")
        output = self.check(1, "--idea-report", report)
        self.assertEqual(output.count("[FieldMayBeFinal]"), 1)
        self.assertNotIn("[field-final]", output)
        self.check(2, "--staged", "--idea-report", report)

    def test_mapper_policy_is_opt_in_outside_pay(self):
        template = """<mapper namespace="{namespace}.ContractMapper">
  <sql id="links">FROM contracts c LEFT JOIN sales s ON c.id = s.id</sql>
  <select id="load">SELECT * <include refid="links"/>
    <where><if test="ok">AND EXISTS
      (SELECT id FROM orders)</if></where>
    <![CDATA[ AND id IN (SELECT id FROM credit) ]]>
  </select>
</mapper>
"""
        mapper = self.write("m.xml", template.format(namespace="example"))
        self.check(0)
        self.assertIn("m.xml:2:", self.check(1, "--single-table"))
        mapper.write_text(template.format(namespace="com.clougence.pay.mapper"))
        git(self.repo, "add", "m.xml")
        for args in [("--file", "m.xml"), ("--staged",)]:
            output = self.check(1, *args)
            for number in (2, 5, 6):
                self.assertIn(f"m.xml:{number}:", output)
        git(self.repo, "commit", "-qm", "old joins")
        self.assertIn("m.xml:2:", self.check(1, "--base", "HEAD^"))
        mapper.write_text(mapper.read_text().replace("</mapper>", """  <!-- JOIN x -->
  <select id="ok">SELECT 'JOIN (SELECT x)',COUNT(*) FROM t
    <where><if test="a != null">AND a IN
        <foreach collection="ids" item="id" open="(" close=")">#{id}</foreach>
    </if></where>
    /* JOIN ignored */ ORDER BY `join` -- JOIN y
  </select>
</mapper>"""))
        self.assertIn("m.xml:2:", self.check(1))
        self.check(0, "--diff")

    def test_idea_filters_by_changed_file_and_line(self):
        path = "src/main/java/Quote.java"
        write_and_commit(self.repo, path, "public class Quote {\n}\n")
        self.write(path, "public class Quote {\n    private int total;\n}\n")
        report = self.repo / "report"
        report.mkdir()
        problem = """<problem><file>file://$PROJECT_DIR$/%s</file><line>%d</line>
<problem_class id="FieldMayBeFinal" severity="WARNING">Field may be final</problem_class>
<description>%s</description></problem>"""
        result = self.write("report/FieldMayBeFinal.xml", "<problems>" +
                            problem % (path, 2, "New field") + problem % (path, 1, "Old field") +
                            problem % ("Another.java", 2, "Other file") + "</problems>")
        output = self.check(0, "--idea-report", report)
        self.assertIn("Quote.java:2:", output)
        self.assertIn("New field", output)
        self.assertIn("Old field", output)
        self.assertNotIn("Old field", self.check(0, "--diff", "--idea-report", report))
        self.assertNotIn("Other file", output)
        result.write_text("<problems>")
        self.check(2, "--idea-report", result)
        self.check(2, "--idea-report", self.repo / "missing")


class JavaRuleTests(unittest.TestCase):
    def findings(self, source, path="src/main/java/Test.java", lines=None):
        return [(rule, int(detail.split(":")[1])) for rule, detail in
                layout_findings({path: source}, {path: lines or range(1, 100)}, {})]

    def test_method_visibility(self):
        source = """public class LicenseHistoryQuery {
    @Deprecated
    PayAdminPageVO<PayLicenseRecordDO> current(LicenseSearchFO search) { return null; }
    private void load() {}
    protected void attach() {}
    public void list() {}
    static int count() { return 0; }
    LicenseHistoryQuery() {}
}
interface Mapper { void select(); }
@interface Marker { String value(); }
"""
        self.assertEqual([3, 7], [line for rule, line in self.findings(source) if rule == "method-access"])
        self.assertFalse(self.findings(source, lines={4}))
        self.assertNotIn(("method-access", 7), self.findings(source, "src/test/java/Test.java"))

    def test_unused_private_field_skips_framework_and_generated_accessors(self):
        source = """public class Catalog {
    private LicenseManifest unused;
    private LicenseManifest releases;
    @JsonProperty private String code;
    private static final long serialVersionUID = 1L;
    public Object current() { return this.releases; }
}
@Getter
class Config {
    private LicenseManifest releases;
}
"""
        self.assertEqual([2], [line for rule, line in self.findings(source) if rule == "unused-private-field"])
        self.assertNotIn(("unused-private-field", 2), self.findings(source, lines={3}))

    def test_models_sql_and_fixed_json(self):
        source = '''public interface ContractMapper {
    @Getter @Setter class ContractLimit {
        private Long contractId;
    }
    String SUMMARY = "SELECT s.id, s.order_no " + "FROM pay_sales_order s";
    @Select("SELECT 1") int ping();
    class Helper { void run() {} }
    enum State { DONE }
}
@RestController
class LicenseCommerceController {
    @PostMapping("/submit")
    public ResWebData<ObjectNode> admin(@RequestBody byte[] json) {
        ObjectNode body = body(json);
        if ("ADD_ON".equals(body.path("intent").textValue())) { return null; }
        return submit(body);
    }
    @PostMapping("/fixed")
    public Result save(@RequestBody JsonNode request) { return null; }
    @PostMapping("/webhook")
    public Result receive(@RequestBody byte[] raw) { return verify(raw); }
}'''
        findings = self.findings(source)
        for rule, line in [("nested-model", 2), ("java-sql", 5), ("java-sql", 6),
                           ("json-body", 13), ("json-key", 15), ("json-body", 19)]:
            self.assertIn((rule, line), findings)
        self.assertNotIn(("json-body", 21), findings)
        self.assertNotIn(("nested-model", 7), findings)
        self.assertFalse(self.findings(source, lines={21}))
        self.assertFalse({r for r, _ in self.findings(source, "src/test/java/Test.java")} &
                         {"nested-model", "java-sql", "json-body", "json-key"})

    def test_suggestions_are_not_failures(self):
        source = '''public class Quote {
    private Long subtotalMinor;

    private Long creditMinor;

    public Quote(Order row) {
        subtotalMinor = row.getSubtotalMinor();
        if (row.hasCredit()) { creditMinor = row.getCreditMinor(); }
    }

    public boolean check(String action) {
        boolean covered = contract != null && renewal && credit != null && credit > 0 && credit.equals(total);
        return "submit".equals(action) && covered;
    }
}
class Owner {
    private final Service service;

    public Owner(Service service) { this.service = service; }
}'''
        findings = self.findings(source)
        self.assertIn(("field-final", 2), findings)
        self.assertNotIn(("field-final", 4), findings)
        self.assertIn(("complex-condition", 12), findings)
        self.assertIn(("string-enum", 13), findings)
        self.assertIn(("constructor-lombok", 19), findings)

    def test_binding_rules_follow_pay_conventions(self):
        source = '''package com.clougence.pay.mapper;
public interface PayOrderMapper {
    Order find(@Param("appId") Long appId, Long id);
    Order get(@Param("appId") Long appId, @Param("id") Long id);
    Order one(Long id);
    default Order local(Long appId, Long id) { return null; }
}
class OrderController {
    @Autowired private Service service;
    @Autowired(required = false) private Service optional;
    @PostMapping("/create") public Order save(@RequestBody CreateFO request) { return null; }
    @PostMapping("/edit") public Order edit(@Valid @RequestBody EditFO request) { return null; }
    @PostMapping("/form") public Order form(@RequestBody @Validated EditFO request) { return null; }
    @PostMapping("/callback") public Order notify(@RequestBody byte[] data) { return null; }
}'''
        relevant = {"mapper-param", "validate-fo", "resource-field"}
        self.assertEqual([(r, n) for r, n in self.findings(source) if r in relevant],
                         [("mapper-param", 3), ("resource-field", 9), ("validate-fo", 11)])
        self.assertFalse({r for r, _ in self.findings(source.replace("com.clougence.pay", "example"))} & relevant)

    def test_long_suffix_and_sql_boundary(self):
        source = '''package com.clougence.schema.adapter;
public class DatabaseAdapter {
    private long timeout = 300l;
    private long size = 2L;
    private String logMessage = "15l";
    private String query = "SELECT id FROM t";
}'''
        self.assertEqual([(r, n) for r, n in self.findings(source) if r in {"java-sql", "long-suffix"}],
                         [("long-suffix", 3)])
        pay = source.replace("com.clougence.schema.adapter", "com.clougence.pay.license")
        self.assertIn(("java-sql", 6), self.findings(pay))

    def test_flyway_naming_exceptions_are_local_to_the_migration(self):
        source = """package com.clougence.pay.migration;
import org.flywaydb.core.api.migration.BaseJavaMigration;
class V1__init extends BaseJavaMigration {
    private static final java.util.List<String> sqls = new java.util.ArrayList<>();
    private static final int otherValue = 1;
}
class V2__helper {
    private static final java.util.List<String> sqls = new java.util.ArrayList<>();
}
"""
        rules = {"type-name", "constant-name"}
        for imported in ("BaseJavaMigration", "*"):
            with self.subTest(imported=imported):
                code = source.replace("migration.BaseJavaMigration;", "migration." + imported + ";")
                self.assertEqual([(r, n) for r, n in self.findings(code) if r in rules],
                                 [("constant-name", 5), ("type-name", 7), ("constant-name", 8)])
        wrong_type = source.replace("java.util.List<String> sqls = new java.util.ArrayList<>()", "int sqls = 0")
        self.assertIn(("constant-name", 4), self.findings(wrong_type))

    def test_flyway_owns_schema_ddl_only(self):
        source = """package com.clougence.pay.migration;
import org.flywaydb.core.api.migration.BaseJavaMigration;
class V1__init extends BaseJavaMigration {
    String ddl = "CREATE TABLE pay_test (id BIGINT)";
    String query = "SELECT id FROM pay_test";
}
class Helper {
    String ddl = "CREATE TABLE other (id BIGINT)";
}
"""
        self.assertEqual([line for rule, line in self.findings(source) if rule == "java-sql"], [5, 8])

    def test_logger_suggestion_keeps_named_loggers(self):
        source = '''package com.clougence.pay.service;
public class OrderService {
    private static final Logger log = LoggerFactory.getLogger(OrderService.class);
    private static final Logger audit = LoggerFactory.getLogger("PAY_AUDIT");
}'''
        self.assertEqual([n for r, n in self.findings(source) if r == "logger-lombok"], [3])

    def test_framework_writes_and_legitimate_helpers(self):
        source = '''@Setter
public class Request {
    private Long amount;

    Request(Long n) { amount = n; }
}
public class Counter {
    private int count;

    Counter(int start) { count = start; }
    void increment() { this.count++; }
    void path(Path file) { file.path("status"); }
    String example() { return "Select a file from disk"; }
    Object helper = new Object() { private int n; };
}
public class User {
    private String name;

    User(String name) { this.name = name; }
    void setName(String name) { this.name = name; }
}'''
        self.assertFalse({r for r, _ in self.findings(source)} &
                         {"field-final", "java-sql", "json-body", "json-key", "nested-model"})

    def test_raw_request_body_and_action_dispatch_in_pay(self):
        source = '''package com.clougence.pay.controller;
@RestController
public class LicenseCommerceController {
    @PostMapping("/admin/{action}")
    public ResWebData<?> admin(@PathVariable("action") String path, @RequestBody byte[] json) { return null; }
    @PostMapping("/submit")
    public ResWebData<?> submit(@RequestBody String payload) { return null; }
    @PostMapping("/orders/{id}")
    public ResWebData<?> get(@PathVariable("id") Long id, @Valid @RequestBody QueryFO body) { return null; }
    @PostMapping("/stripe/webhook")
    public ResWebData<?> stripeWebhook(@RequestBody String payload) { return null; }
    @PostMapping("/alipay/notify")
    public ResWebData<?> alipayCallback(@RequestBody byte[] raw) { return null; }
}'''
        findings = self.findings(source)
        self.assertIn(("action-dispatch-endpoint", 4), findings)
        self.assertIn(("raw-request-body", 5), findings)
        self.assertIn(("raw-request-body", 7), findings)
        self.assertNotIn(("action-dispatch-endpoint", 8), findings)
        self.assertNotIn(("raw-request-body", 11), findings)
        self.assertNotIn(("raw-request-body", 13), findings)
        non_pay = source.replace("com.clougence.pay.controller", "example.controller")
        self.assertFalse({r for r, _ in self.findings(non_pay)} & {"raw-request-body", "action-dispatch-endpoint"})

    def test_static_object_mapper_and_json_tree_api(self):
        source = '''package com.clougence.pay.license;
public class LicenseJson {
    static final ObjectMapper JSON = new ObjectMapper();
    private final ObjectNode fields;
    public ObjectNode wrap(JsonNode input) { return fields; }
}
public class LicenseSnapshotVO {
    private ObjectNode values;
}'''
        backend = self.findings(source, "src/main/java/com/clougence/pay/license/LicenseJson.java")
        self.assertIn(("static-object-mapper", 3), backend)
        self.assertIn(("json-tree-api", 4), backend)
        self.assertEqual(backend.count(("json-tree-api", 5)), 1)
        self.assertNotIn(("json-tree-api", 8), backend)
        sdk = self.findings(source, "sdk/java/src/main/java/com/clougence/pay/license/LicenseProtocol.java")
        self.assertNotIn(("static-object-mapper", 3), sdk)

    def test_service_test_hook_rejects_bean_clock_and_suppliers(self):
        source = '''package com.clougence.pay.license;
@Service
public class PayLicenseService {
    private final LongSupplier clock;
    public PayLicenseService(LongSupplier clock, Clock sysClock) { this.clock = clock; }
    private <T> T write(Supplier<T> action) { return action.get(); }
}
public class PlainHelper {
    private final Clock clock;
    public PlainHelper(Clock clock) { this.clock = clock; }
}'''
        findings = self.findings(source)
        self.assertIn(("service-test-hook", 4), findings)
        self.assertIn(("service-test-hook", 5), findings)
        self.assertNotIn(("service-test-hook", 6), findings)
        self.assertNotIn(("service-test-hook", 9), findings)
        self.assertNotIn(("service-test-hook", 10), findings)

    def test_scattered_guards_boolean_flags_and_long_method_in_pay(self):
        padding = "\n".join(f"        int v{i} = {i};" for i in range(125))
        source = f'''package com.clougence.pay.license;
public class LicenseIntake {{
    void upfrontOnly(Long id, String code) {{
        if (id != null) {{
            requireValid(id > 0);
        }}
        if (code != null) {{
            requireValid(!code.isEmpty());
        }}
        Objects.requireNonNull(code);
        doWork(id, code);
    }}

    void interleaved(Long id, String code) {{
        requireValid(id != null);
        doWork(id, code);
        requireState(code != null);
    }}

    void manyRequires(Long a, Long b, Long c, Long d) {{
        requireValid(a != null);
        requireValid(b != null);
        requireValid(c != null);
        requireValid(d != null);
    }}

    void tooManyFlags(boolean x) {{
        boolean a = x;
        boolean b = x;
        boolean c = x;
        boolean d = x;
        boolean e = x;
    }}

    void bloated() {{
{padding}
    }}
}}'''
        findings = self.findings(source, lines=range(1, 200))
        rules_by_line = {}
        for rule, line in findings:
            rules_by_line.setdefault(rule, set()).add(line)
        self.assertNotIn(3, rules_by_line.get("scattered-guards", set()))
        self.assertIn(14, rules_by_line.get("scattered-guards", set()))
        self.assertIn(20, rules_by_line.get("scattered-guards", set()))
        self.assertIn(27, rules_by_line.get("boolean-flag-overload", set()))
        self.assertIn(35, rules_by_line.get("long-method", set()))


class ColumnConventionTests(unittest.TestCase):
    MAPPER = """<mapper namespace="com.clougence.pay.mapper.PayPlanMapper">
    <resultMap id="PayPlanDO" type="com.clougence.pay.model.entity.PayPlanDO">
        <id column="id" property="id"/>
        <result column="app_id" property="appId"/>
        <result column="plan_no" property="planNo"/>
    </resultMap>
    <sql id="payPlanDOColumns">
        `pay_plan`.`id` `id`,
        `pay_plan`.`app_id` `app_id`,
        `pay_plan`.`plan_no` `plan_no`
    </sql>
    <select id="get" resultMap="PayPlanDO">
        SELECT
        <include refid="payPlanDOColumns"/>
        FROM pay_plan
    </select>
    <select id="listIds" resultType="long">SELECT id FROM pay_plan</select>
    <select id="count" resultType="long">SELECT COUNT(*) FROM pay_plan</select>
</mapper>
"""

    def test_columns_match_result_map_and_full_select(self):
        with TemporaryDirectory() as directory:
            repo = init_repo(Path(directory))
            write_and_commit(repo, "Plan.xml", self.MAPPER)
            for before, after in [
                ('`app_id` `app_id`', '`app_id` `id`'),
                ('`pay_plan`.`app_id` `app_id`', 'app_id'),
                ('`pay_plan`.`id`', '`other`.`id`'),
                ('column="plan_no"', 'column="app_code"'),
                ('<id column=', '<result column='),
                ('id="payPlanDOColumns"', 'id="baseColumns"'),
                ('<include refid="payPlanDOColumns"/>', '*'),
                ('<include refid="payPlanDOColumns"/>', 'id, app_id'),
                ('<include refid="payPlanDOColumns"/>', 'id, app_id, plan_no'),
                ('<include refid="payPlanDOColumns"/>', '<include refid="wrongDOColumns"/>'),
                ('id="get" resultMap=', 'id="get" resultType='),
                ('        `pay_plan`.`app_id` `app_id`,\n', ''),
            ]:
                with self.subTest(after=after):
                    (repo / "Plan.xml").write_text(self.MAPPER.replace(before, after))
                    result = run_format(repo)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("Plan.xml:", result.stdout)
            (repo / "Plan.xml").write_text(self.MAPPER.replace('id="listIds"', 'id="listSubset"'))
            self.assertEqual(run_format(repo).returncode, 0)

    def test_reduced_result_map_cannot_hide_missing_columns(self):
        reduced = self.MAPPER.replace('        <result column="app_id" property="appId"/>\n', '').replace(
            '        `pay_plan`.`app_id` `app_id`,\n', '')
        with TemporaryDirectory() as directory:
            repo = init_repo(Path(directory))
            write_and_commit(repo, "PayPlanMapper.xml", self.MAPPER)
            alias = repo / "PayOrderMapper.xml"
            alias.write_text(reduced.replace("mapper.PayPlanMapper", "mapper.PayOrderMapper"))
            git(repo, "add", alias.name)
            (repo / "PayPlanMapper.xml").write_text(reduced)
            output = run_format(repo, "--staged", "--file", alias.name)
            self.assertEqual(output.returncode, 1, output.stdout)
            self.assertIn("app_id", output.stdout)
            output = run_format(repo, "--file", "PayPlanMapper.xml")
            self.assertEqual(output.returncode, 1, output.stdout)
            self.assertIn("app_id", output.stdout)
            git(repo, "commit", "-qm", "subset")
            self.assertIn("app_id", run_format(repo, "--base", "HEAD^").stdout)

    def test_filters_can_transform_values_but_full_dos_keep_original_data(self):
        with TemporaryDirectory() as directory:
            repo = init_repo(Path(directory))
            write_and_commit(repo, "PayPlanMapper.xml", self.MAPPER)
            path = repo / "PayPlanMapper.xml"
            path.write_text(self.MAPPER.replace("FROM pay_plan", "FROM pay_plan WHERE LOWER(plan_no) = LOWER(#{term})"))
            self.assertEqual(run_format(repo).returncode, 0)
            column = "`pay_plan`.`plan_no`"
            path.write_text(self.MAPPER.replace(column, f"LOWER({column})"))
            self.assertIn("LOWER", run_format(repo).stdout)
            path.write_text(self.MAPPER.replace("`pay_plan`.", "`other`."))
            self.assertEqual(run_format(repo).returncode, 1)
            path.write_text(self.MAPPER[:self.MAPPER.index("    <sql")] + self.MAPPER[self.MAPPER.index('    <select id="get"'):])
            self.assertEqual(run_format(repo).returncode, 1)

    def test_standalone_column_fragment_never_transforms_or_branches(self):
        with TemporaryDirectory() as directory:
            repo = init_repo(Path(directory))
            standalone = self.MAPPER.split("    <resultMap")[0] + self.MAPPER[self.MAPPER.index("    <sql"):self.MAPPER.index("    <select")] + "</mapper>"
            write_and_commit(repo, "PayPlanMapper.xml", standalone)
            path = repo / "PayPlanMapper.xml"
            field = "`pay_plan`.`plan_no`"
            for replacement in ["LOWER(" + field + ")", '<if test="search">' + field + "</if>"]:
                path.write_text(standalone.replace(field, replacement))
                self.assertEqual(run_format(repo).returncode, 1)
