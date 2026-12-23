import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from textwrap import indent

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import BLOCK_GAP_MESSAGES, layout_findings, space_statements
from check_java_call_wrap import code_tokens, violations_in_sources
from check_java_qualifier_wrap import eclipse_jar, format_snapshots, qualifier_breaks
from test_java_format_integration import init_repo, run_format


ROW_ARGUMENTS = (
    "new RowBatchContext(rowChangeEventType, changedRowDataList, sourceDatabaseName, sourceSchemaName,\n"
    "    sourceTableName, sourceColumnDefinitions, targetColumnDefinitions, primaryKeyColumns), targetMappingProvider"
)
EXTRACTOR = (
    "new RdbCheckExtractor(sourceConfig, positionManager, sourceTableDefinitionProvider, eventConsumer,\n"
    "    scanParallelism, taskStarter, targetMappingProvider, mappingProviderV2, sourceSchemaDialect, taskBaseInfo)"
)

BLOCKS = {
    "Guard": "if (response == null) {\n    return status;\n}",
    "If": "if (ready) {\n    run();\n}",
    "Else": "if (ready) {\n    run();\n} else {\n    stop();\n}",
    "For": "for (int i = 0; i < n; i++) {\n    run();\n}",
    "Each": "for (Item item : items) {\n    use(item);\n}",
    "While": "while (ready) {\n    run();\n}",
    "Do": "do {\n    run();\n} while (ready);",
    "Try": "try {\n    run();\n} catch (Exception e) {\n    log(e);\n} finally {\n    close();\n}",
    "Switch": "switch (status) {\n    default:\n        break;\n}",
    "Sync": "synchronized (lock) {\n    run();\n}",
    "Call": f"prepareBatch({ROW_ARGUMENTS});",
    "New": f"{EXTRACTOR};",
    "Declaration": f"RdbCheckExtractor extractor = {EXTRACTOR};",
    "Assignment": f"context = prepareBatch({ROW_ARGUMENTS});",
    "Compound": f"affectedRows += applyBatch({ROW_ARGUMENTS});",
}
TAILS = {"Next": "update();", "Return": "return status;", "Branch": BLOCKS["If"], "Loop": BLOCKS["While"]}


def example(name, body):
    return f"public class {name} {{\n\n    public int read(Object response, int status) {{\n{indent(body, '        ')}\n    }}\n}}\n"


def gaps(sources):
    changed = {p: range(1, len(s.splitlines()) + 1) for p, s in sources.items()}
    return [msg.split(":")[0] for rule, msg in layout_findings(sources, changed, {}) if rule in BLOCK_GAP_MESSAGES]


class StatementSpacingTest(unittest.TestCase):
    def test_all_boundaries(self):
        for separator in ("\n", "\n\n"):
            sources = {f"{a}{b}.java": example(a+b, left+separator+right)
                       for a, left in BLOCKS.items() for b, right in TAILS.items()}
            self.assertCountEqual(gaps(sources), list(sources) if separator == "\n" else [])

    def test_no_gap_inside_compound_statements_or_at_end(self):
        sources = {f"{a}.java": example(a, "int n = 0;\nrun();\n" + left) for a, left in BLOCKS.items()}
        self.assertEqual(gaps(sources), [])

    def test_preview_and_lint_agree(self):
        for separator in ("\n", "\n\n", "\n\n\n"):
            sources = {f"{a}.java": example(a, left + separator + "update();") for a, left in BLOCKS.items()}
            expected = {f"{a}.java": example(a, left + "\n\nupdate();") for a, left in BLOCKS.items()}
            self.assertEqual(space_statements(sources), expected)
            self.assertCountEqual(gaps(sources), [] if separator == "\n\n" else list(sources))

    def formatter_repo(self):
        if not (jar := eclipse_jar()) or not jar.is_file():
            self.skipTest("IntelliJ Eclipse Formatter jar not installed")

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = init_repo(Path(tmp.name))
        (repo / "codeformat.xml").write_text(
            '<profiles><profile name="test"><setting id="org.eclipse.jdt.core.formatter.lineSplit" '
            'value="180"/><setting id="org.eclipse.jdt.core.formatter.alignment_for_arguments_in_method_invocation" '
            'value="0"/><setting id="org.eclipse.jdt.core.formatter.alignment_for_arguments_in_allocation_expression" '
            'value="84"/></profile></profiles>')
        return repo

    def test_nested_argument_layout_survives_reformat_with_markers(self):
        repo = self.formatter_repo()
        call = """affectedRows += applyBatch( //
    new RowBatchContext( //
        rowChangeEventType, //
        changedRowDataList, //
        sourceDatabaseName, //
        sourceSchemaName, //
        sourceTableName, //
        sourceColumnDefinitions, //
        targetColumnDefinitions, //
        primaryKeyColumns //
    ), //
    targetMappingProvider //
);"""
        wrapped = example("Demo", call + "\n\nupdate();")
        plain = wrapped.replace(" //", "")
        _, _, first = format_snapshots(repo, {"Plain.java": plain, "Demo.java": wrapped})
        self.assertIn("primaryKeyColumns), targetMappingProvider);", first["Plain.java"])
        actual = first["Demo.java"]
        self.assertEqual([line.strip() for line in wrapped.splitlines()], [line.strip() for line in actual.splitlines()])
        touched = {"Demo.java": range(1, len(actual.splitlines()) + 1)}
        self.assertEqual(violations_in_sources({"Demo.java": actual}, "", touched), [])
        self.assertEqual(format_snapshots(repo, first)[2], first)

        path = repo / "Demo.java"
        path.write_text(plain)
        args = ("--format-preview", "--file", path.name)
        result = run_format(repo, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_text(), plain)
        subprocess.run(["git", "apply", "--whitespace=error", "-"], cwd=repo, input=result.stdout, text=True, check=True)
        self.assertEqual(path.read_text(), actual)
        self.assertIn("Unchanged: Demo.java", run_format(repo, *args).stdout)

    def test_auto_wrapped_parent_preserves_naturally_split_constructor(self):
        repo = self.formatter_repo()
        call = "process(\n    " + EXTRACTOR + ",\n    status\n);"
        source = example("Demo", call)
        result = format_snapshots(repo, {"Demo.java": source}, preserve_calls=True)[2]
        actual = result["Demo.java"]
        self.assertIn("process( //", actual)
        self.assertIn("new RdbCheckExtractor( //", actual)
        self.assertEqual(code_tokens(source), code_tokens(actual))
        touched = {"Demo.java": range(1, len(actual.splitlines()) + 1)}
        self.assertEqual(violations_in_sources(result, "", touched), [])
        self.assertEqual(format_snapshots(repo, result, preserve_calls=True)[2], result)

    def test_preview_marks_only_calls_that_lose_argument_breaks(self):
        repo = self.formatter_repo()
        bodies = {
            "Unicode": 'send(\n    "状态🙂,()",\n    lookup(key, fallback)\n);',
            "Inline": "send(response, status);",
            "Comment": "send(\n    response, // keep this note\n    status\n);",
            "Callback": "send(\n    x -> {\n        update();\n    },\n    status\n);",
            "BooleanFlag": "send(\n    Boolean.TRUE.equals(enabled),\n    status\n);",
            "Single": "send(\n    response\n);",
            "Control": "if (ready) {\n    update();\n}",
        }
        sources = {name: example(name, body).replace("\n", "\r\n") for name, body in bodies.items()}
        formatted = format_snapshots(repo, sources, preserve_calls=True)[2]
        for name, actual in formatted.items():
            with self.subTest(name=name):
                self.assertEqual(code_tokens(sources[name]), code_tokens(actual))
                self.assertNotIn("\n", actual.replace("\r\n", ""))
                self.assertEqual("( //" in actual, name == "Unicode")
        self.assertIn("// keep this note", formatted["Comment"])
        self.assertEqual(format_snapshots(repo, formatted, preserve_calls=True)[2], formatted)

    def test_long_arguments_wrap_without_comments_and_leave_one_blank_line(self):
        repo = self.formatter_repo()
        args = ["--format-preview"]
        files = []
        for name in ("Call", "New", "Declaration", "Assignment", "Compound"):
            statement = " ".join(BLOCKS[name].split())
            path = repo / f"{name}.java"
            path.write_text(example(name, statement + "\nupdate();"))
            args.extend(["--file", path.name])
            files.append(path)

        result = run_format(repo, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        subprocess.run(["git", "apply", "-"], cwd=repo, input=result.stdout, text=True, check=True)
        for path in files:
            with self.subTest(path=path.name):
                body = path.read_text().split("status) {\n", 1)[1]
                self.assertNotIn("//", body)
                self.assertFalse(list(qualifier_breaks(body, body)))
                self.assertIn("\n", body.split(";", 1)[0])
                self.assertRegex(body, r";\n\n[ \t]+update\(\);")

    def test_comments_nested_blocks_and_crlf(self):
        body = "if (ready) {\n    while (ready) {\n        run();\n    }\n    // Next step\n    next();\n} /* end\n   of branch */\nupdate();"
        expected = body.replace("    // Next", "\n    // Next").replace("update();", "\nupdate();")
        def source(text):
            return {"Demo.java": example("Demo", text).replace("\n", "\r\n")}

        self.assertEqual(space_statements(source(body)), source(expected))
        self.assertEqual(gaps(source(expected)), [])

    def test_comment_spanning_both_statements_stays_intact(self):
        body = BLOCKS["Guard"] + " /* fallback\n   path */ return status + 1;"
        source = {"Demo.java": example("Demo", body)}
        expected = {"Demo.java": example("Demo", body.replace("} /*", "}\n\n/*"))}
        self.assertEqual(space_statements(source), expected)
        self.assertEqual(space_statements(expected), expected)
        self.assertEqual(gaps(expected), [])
