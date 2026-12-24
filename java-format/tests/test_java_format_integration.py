import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FORMAT_SCRIPT = SCRIPTS / "check_java_format.py"
CALL_WRAP_SCRIPT = SCRIPTS / "check_java_call_wrap.py"


def git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def init_repo(root):
    git(root, "init", "-b", "main")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.com")
    return root


def write_and_commit(repo, rel_path, content, message="commit"):
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    git(repo, "add", rel_path)
    git(repo, "commit", "-m", message)


def run_format(repo, *args):
    return subprocess.run(
        [sys.executable, str(FORMAT_SCRIPT), "--repo", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


class JavaFormatIntegrationTests(unittest.TestCase):
    def test_empty_interface_default_is_an_error_in_worktree_index_and_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            name = "src/main/java/PaymentProvider.java"
            original = """public interface PaymentProvider {
    default void validateCheckout(PayOrderDO order) {
        validate(order);
    }
    void validate(PayOrderDO order);
    default boolean supports(PayOrderDO order) { return false; }
    static void helper() {}
    private void internal() {}
    default void legacy() {}
}
"""
            write_and_commit(repo, name, original)
            path = repo / name
            path.write_text(original.replace("        validate(order);\n", ""))
            git(repo, "add", name)
            for args in (("--diff", "--file", name), ("--staged",), ("--base", "HEAD~1")):
                if "--base" in args:
                    git(repo, "commit", "-m", "Remove validation")
                result = run_format(repo, *args)
                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                self.assertIn("PaymentProvider.java:2: Empty default method 'validateCheckout'", result.stdout)
                self.assertEqual(result.stdout.count("Empty default method"), 1)

            path.write_text(original.replace("validate(order);", "/* no-op */")
                            .replace("default void legacy() {}", "default void skip() { return; }"))
            result = run_format(repo, "--diff")
            self.assertEqual(result.stdout.count("Empty default method"), 2, result.stdout)
            path.write_text(original.replace("default void validateCheckout(PayOrderDO order) {\n"
                                             "        validate(order);\n    }", "void validateCheckout(PayOrderDO order);"))
            result = run_format(repo, "--diff")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_clean_production_class_passes_worktree_and_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/main/java/com/example/CleanDemo.java"
            source = """package com.example;

import static java.util.Collections.emptyList;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.example.other.Helper;

import jakarta.annotation.Resource;
import lombok.Getter;

public class CleanDemo {

    private static final Logger log = LoggerFactory.getLogger(CleanDemo.class);

    private static final int    MAX = 10;

    @Resource
    private Helper              helper;

    @Getter
    private final List<String>  items = new ArrayList<>();

    public record Entry(String key, int value) {

        private static final int ZERO = 0;

        private static final int ONE  = 1;
    }

    public enum Status {
        OK,
        FAILED;

        private int code;

        private String label;
    }

    public List<String> process(String input, boolean enabled) throws IOException {
        if (input == null) {
            throw new IllegalArgumentException("Input must not be null.");
        }

        if (!enabled) {
            return emptyList();
        }

        List<String> out = new ArrayList<>();
        try {
            out.add(helper.format( //
                    input, //
                    String.valueOf(MAX) //
            ));
        } catch (RuntimeException ignore) {
            // ignore it
        }

        for (String item : out) {
            if (item.isEmpty()) {
                continue;
            }

            log.info("Processed item: {}", item);
        }

        if (out.isEmpty()) {
            log.warn("No items produced.");
        }

        return out;
    }

    public static void main(String[] args) {
        System.out.println("CLI ok");
    }
}
"""
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")

            res_wt = run_format(repo)
            self.assertEqual(0, res_wt.returncode, res_wt.stdout + res_wt.stderr)

            git(repo, "add", rel)
            git(repo, "commit", "-m", "add clean demo")
            res_pr = run_format(repo, "--base", "HEAD~1", "--head", "HEAD")
            self.assertEqual(0, res_pr.returncode, res_pr.stdout + res_pr.stderr)

    def test_catches_all_new_lint_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/main/java/com/example/BadDemo.java"
            source = """package com.example;

import com.example.Alpha;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import lombok.SneakyThrows;

public class BadDemo {

    private int a;
    private int b;

    @SneakyThrows
    private void handle(String input, int unusedParam) {
        var list = new ArrayList<String>();
        List<String> explicit = new ArrayList<String>();
        if (input == null)
            throw new IllegalArgumentException("missing input value");
        if (input.isEmpty()) {
            throw new IllegalStateException("empty input value");
        }
        for (String s : explicit)
            System.out.println(s);
        try {
            Alpha.run(input);
        } catch (Exception e) {
        }
        String msg = "failed to finish job";
        throw new IllegalStateException(msg);
    }
}
"""
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")

            res = run_format(repo)
            self.assertEqual(1, res.returncode, res.stdout)
            out = res.stdout
            self.assertIn("Add braces around this if body.", out)
            self.assertIn("Add braces around this for body.", out)
            self.assertIn("Insert a blank line before this field.", out)
            self.assertIn("separate it from the preceding early-exit if block", out)
            self.assertIn("separate it from the preceding try block", out)
            self.assertIn("Replace 'var' with the explicit type for local 'list'.", out)
            self.assertIn("Remove @SneakyThrows.", out)
            self.assertIn("empty catch block", out)
            self.assertIn("diamond operator '<>'", out)
            self.assertIn("Replace 'System.out.println' with the logger", out)
            self.assertIn("Remove unused import 'java.util.Map'.", out)
            self.assertIn("canonical group order", out)
            self.assertIn("Start the exception message with 'Missing'", out)
            self.assertIn("Start the exception message with 'Empty'", out)
            self.assertIn("Start the exception message with 'Failed'", out)
            self.assertIn("remove unused parameter 'unusedParam'", out)

            git(repo, "add", rel)
            git(repo, "commit", "-m", "bad demo")
            res_pr = run_format(repo, "--base", "HEAD~1", "--head", "HEAD")
            self.assertEqual(1, res_pr.returncode, res_pr.stdout)
            self.assertIn("remove unused parameter 'unusedParam'", res_pr.stdout)

    def test_preserves_legacy_tight_fields_and_catches_newly_orphaned_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            rel = "mod/src/main/java/com/example/Legacy.java"
            before = """package com.example;

import java.util.List;
import java.util.Map;

public class Legacy {

    private int a;
    private int b;

    public int count(List<String> xs, Map<String, String> m) {
        return xs.size() + m.size();
    }
}
"""
            write_and_commit(repo, rel, before, "legacy")

            # Re-align legacy fields a/b (still tight, unchanged pair) AND delete Map usage so import Map becomes unused
            after = """package com.example;

import java.util.List;
import java.util.Map;

public class Legacy {

    private int    a;
    private int    b;

    private String c;

    public int count(List<String> xs) {
        return xs.size();
    }
}
"""
            (repo / rel).write_text(after, encoding="utf-8")
            res = run_format(repo, "--diff")
            self.assertEqual(1, res.returncode, res.stdout)
            self.assertIn("Field spacing passed", res.stdout)
            self.assertIn("Remove unused import 'java.util.Map'.", res.stdout)

    def test_var_allowed_in_tests_and_jakarta_allowed_in_javax_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/test/java/com/example/SampleTest.java"
            source = """package com.example;

import java.util.List;

import jakarta.annotation.Resource;

import org.junit.Assert;

import com.example.Foo;

import lombok.extern.slf4j.Slf4j;

@Slf4j
public class SampleTest {

    @Resource
    private Foo foo;
    private int count;

    public void testSomething() {
        var items = List.of("a", "b");
        System.out.println(items);
        Assert.assertEquals(2, items.size());
    }
}
"""
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
            res = run_format(repo)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)

    def test_wrapped_call_chained_and_nested_closings_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/main/java/com/example/WrapDemo.java"
            source = """package com.example;

public class WrapDemo {

    public String build(String a, String b, String c) {
        String outer = join( //
                a, //
                inner( //
                        b, //
                        c //
                ), //
                "end" //
        ); //

        return wrap( //
                outer, //
                a //
        ) //
            .trim();
    }

    private String join(String a, String b, String c) {
        return a + b + c;
    }

    private String inner(String a, String b) {
        return a + b;
    }

    private String wrap(String a, String b) {
        return a + b;
    }
}
"""
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
            res = run_format(repo)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)

    def test_javadoc_referenced_import_is_not_flagged_unused(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/main/java/com/example/DocDemo.java"
            source = """package com.example;

import java.io.IOException;

/**
 * Throws {@link IOException} in subclasses.
 */
public class DocDemo {
}
"""
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
            res = run_format(repo)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)

    def test_resolves_project_local_formatter_profile_first(self):
        sys.path.insert(0, str(SCRIPTS))
        import check_java_qualifier_wrap as cjqw

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            parent_cfg = workspace / "workspace-format.xml"
            parent_cfg.write_text("<profiles/>", encoding="utf-8")
            (workspace / ".idea").mkdir()
            (workspace / ".idea/eclipseCodeFormatter.xml").write_text(
                '<project><component name="EclipseCodeFormatterProjectSettings">'
                '<option name="projectSpecificProfile"><ProjectSpecificProfile>'
                '<option name="pathToConfigFileJava" value="$PROJECT_DIR$/workspace-format.xml" />'
                '<option name="selectedJavaProfile" value="ws-profile" />'
                '</ProjectSpecificProfile></option></component></project>',
                encoding="utf-8",
            )

            repo_a = workspace / "repo-a"
            repo_a.mkdir()
            # Falls back to parent workspace config when repo has none.
            resolved_a = cjqw.resolve_formatter_config(repo_a)
            self.assertEqual((parent_cfg.resolve(), "ws-profile"), resolved_a)

            # Repo-local codeformat.xml overrides parent workspace config.
            local_xml = repo_a / "codeformat.xml"
            local_xml.write_text("<profiles/>", encoding="utf-8")
            resolved_local = cjqw.resolve_formatter_config(repo_a)
            self.assertEqual((local_xml.resolve(), "canal-format"), resolved_local)

            local_xml.write_text('<profiles><profile name="billing-style"/></profiles>', encoding="utf-8")
            self.assertEqual((local_xml.resolve(), "billing-style"), cjqw.resolve_formatter_config(repo_a))

            # Repo-local .idea/eclipseCodeFormatter.xml overrides repo-local codeformat.xml.
            custom_xml = repo_a / "config/custom-format.xml"
            custom_xml.parent.mkdir()
            custom_xml.write_text("<profiles/>", encoding="utf-8")
            (repo_a / ".idea").mkdir()
            (repo_a / ".idea/eclipseCodeFormatter.xml").write_text(
                '<project><component name="EclipseCodeFormatterProjectSettings">'
                '<option name="projectSpecificProfile"><ProjectSpecificProfile>'
                '<option name="pathToConfigFileJava" value="$PROJECT_DIR$/config/custom-format.xml" />'
                '<option name="selectedJavaProfile" value="custom-profile" />'
                '</ProjectSpecificProfile></option></component></project>',
                encoding="utf-8",
            )
            resolved_idea = cjqw.resolve_formatter_config(repo_a)
            self.assertEqual((custom_xml.resolve(), "custom-profile"), resolved_idea)

    def test_format_preview_includes_old_lines_and_clean_files_without_writing(self):
        sys.path.insert(0, str(SCRIPTS))
        from check_java_qualifier_wrap import eclipse_jar

        if not (jar := eclipse_jar()) or not jar.is_file():
            self.skipTest("IntelliJ Eclipse Formatter jar not installed")

        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            (repo / "codeformat.xml").write_text(
                '<profiles><profile name="test"><setting id="org.eclipse.jdt.core.formatter.tabulation.char" '
                'value="space"/></profile></profiles>')
            source = ("public class Demo {\n    public int oldValue() {\n        return  1;\n    }\n\n"
                      "    public int newValue() {\n        return 2;\n    }\n}\n")
            write_and_commit(repo, "Demo.java", source)
            write_and_commit(repo, "Other.java", "public class Other {  }")
            path = repo / "Demo.java"
            path.write_text(source.replace("return 2", "return  3"))
            git(repo, "add", "Demo.java")
            path.write_text(source.replace("return 2", "return  4"))
            before = [f.read_bytes() for f in (path, repo / "Other.java", repo / ".git/index")]
            res = run_format(repo, "--format-preview", "--file", str(path), "--file", "Other.java")
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            for line in ("--- a/Demo.java", "+++ b/Other.java", "-        return  1;", "+        return 1;",
                         "-        return  4;", "+        return 4;", r"\ No newline at end of file"):
                self.assertIn(line, res.stdout.splitlines())
            self.assertEqual(before, [f.read_bytes() for f in (path, repo / "Other.java", repo / ".git/index")])
            subprocess.run(["git", "apply", "--check", "-"], cwd=repo, input=res.stdout, text=True, check=True)

            path.write_bytes(source.replace("\n", "\r\n").encode())
            patch = subprocess.check_output([sys.executable, str(FORMAT_SCRIPT), "--repo", str(repo),
                                             "--format-preview", "--file", "Demo.java"])
            self.assertIn(b"+        return 1;\r\n", patch)
            self.assertNotIn(b"-public class Demo", patch)
            subprocess.run(["git", "apply", "--check", "-"], cwd=repo, input=patch, check=True)

    def test_preview_preserves_gap_and_explicit_argument_lines(self):
        sys.path.insert(0, str(SCRIPTS))
        from check_java_qualifier_wrap import eclipse_jar

        if not (jar := eclipse_jar()) or not jar.is_file():
            self.skipTest("IntelliJ Eclipse Formatter jar not installed")

        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            (repo / "codeformat.xml").write_text(
                '<profiles><profile name="test"><setting id="org.eclipse.jdt.core.formatter.tabulation.char" '
                'value="space"/></profile></profiles>')
            path = repo / "Demo.java"
            path.write_text("""public class Demo {

    public int read(Object response, int status) {
        if (response == null) {
            return status;
        }
        process(
            response,
            status
        );
        return status;
    }
}
""")
            args = ("--format-preview", "--file", "Demo.java")
            preview = run_format(repo, *args)
            self.assertEqual(preview.returncode, 0, preview.stderr)
            subprocess.run(["git", "apply", "-"], cwd=repo, input=preview.stdout, text=True, check=True)
            self.assertIn("}\n\n        process( //\n", path.read_text())
            self.assertIn("        );\n\n        return status;", path.read_text())
            self.assertIn("Unchanged: Demo.java", run_format(repo, *args).stdout)

    def test_format_preview_requires_java_files_and_formatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            (repo / "Demo.java").write_text("public class Demo {}")
            (repo / "Mapper.xml").write_text("<mapper/>")
            for args in ((), ("--file", "Mapper.xml"), ("--file", "Demo.java", "--staged"),
                         ("--file", "Demo.java", "--base", "HEAD"), ("--file", "Demo.java", "--idea-report", "x")):
                res = run_format(repo, "--format-preview", *args)
                self.assertEqual(2, res.returncode)
                self.assertIn("--format-preview", res.stderr)
            res = run_format(repo, "--format-preview", "--file", "Demo.java")
            self.assertEqual(2, res.returncode)
            self.assertIn("preview unavailable", res.stderr)

    def test_project_codeformat_flags_changed_line_format_drift_only(self):
        sys.path.insert(0, str(SCRIPTS))
        import check_java_qualifier_wrap as cjqw

        jar = cjqw.eclipse_jar()
        if jar is None or not jar.is_file():
            self.skipTest("IntelliJ Eclipse Formatter jar not installed")

        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            (repo / "codeformat.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<profiles version="12"><profile kind="CodeFormatterProfile" name="canal-format" version="12">\n'
                '<setting id="org.eclipse.jdt.core.formatter.insert_space_before_opening_paren_in_if" value="insert"/>\n'
                '<setting id="org.eclipse.jdt.core.formatter.insert_space_before_opening_brace_in_block" value="insert"/>\n'
                '<setting id="org.eclipse.jdt.core.formatter.tabulation.char" value="space"/>\n'
                '<setting id="org.eclipse.jdt.core.formatter.tabulation.size" value="4"/>\n'
                '</profile></profiles>\n',
                encoding="utf-8",
            )
            rel = "mod/src/main/java/com/example/DriftDemo.java"
            write_and_commit(
                repo,
                rel,
                "package com.example;\n\npublic class DriftDemo {\n\n    public int run(int x) {\n        return x;\n    }\n}\n",
                "init",
            )
            (repo / rel).write_text(
                "package com.example;\n\npublic class DriftDemo {\n\n    public int run(int x) {\n        if(x > 0){\n            return x;\n        }\n\n        return 0;\n    }\n}\n",
                encoding="utf-8",
            )
            res = run_format(repo, "--diff")
            self.assertEqual(1, res.returncode, res.stdout + res.stderr)
            self.assertIn("canal-format preview (codeformat.xml [canal-format])", res.stdout)
            self.assertIn("Format changed code with project codeformat.xml [canal-format]", res.stdout)

    def test_error_log_unification_and_slf4j_argument_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo(Path(tmp))
            write_and_commit(repo, "README.md", "init\n", "init")
            rel = "mod/src/main/java/com/example/LogDemo.java"
            bad = (
                "package com.example;\n\n"
                "public class LogDemo {\n\n"
                "    public void run(Exception e) {\n"
                '        log.error("De-replay flag clean failed", e);\n'
                '        log.error("De-replay flag clean failed.msg:{}", e, ExceptionUtils.getRootCauseMessage(e));\n'
                "    }\n"
                "}\n"
            )
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(bad, encoding="utf-8")
            res = run_format(repo)
            self.assertEqual(1, res.returncode, res.stdout + res.stderr)
            self.assertIn("Error log format failed", res.stdout)
            self.assertIn('Unify exception error log to log.error("De-replay flag clean failed.msg:{}"', res.stdout)
            self.assertIn("Put ExceptionUtils.getRootCauseMessage(e) before e in log.error", res.stdout)

            good = (
                "package com.example;\n\n"
                "public class LogDemo {\n\n"
                "    public void run(Exception e) {\n"
                '        log.error("De-replay flag clean failed.msg:{}", ExceptionUtils.getRootCauseMessage(e), e);\n'
                "    }\n"
                "}\n"
            )
            (repo / rel).write_text(good, encoding="utf-8")
            res_ok = run_format(repo)
            self.assertIn("Error log format passed", res_ok.stdout)
            self.assertEqual(0, res_ok.returncode, res_ok.stdout + res_ok.stderr)


if __name__ == "__main__":
    unittest.main()
