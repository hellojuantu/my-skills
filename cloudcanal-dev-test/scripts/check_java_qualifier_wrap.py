"""Find qualified accesses separated by the canal-format preview."""

import bisect
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from check_java_call_wrap import JAVA_LEXEME


IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*\Z")
LEADING_DOT = re.compile(r"\s*\.[A-Za-z_$]")


def code_lexemes(text):
    return [token for token in JAVA_LEXEME.finditer(text) if not token[0].startswith(("//", "/*"))]


def token_values(tokens):
    return ["(" if token.lastgroup == "opening" else token[0] for token in tokens]


def qualifier_breaks(source, preview):
    original = code_lexemes(source)
    tokens = code_lexemes(preview)
    same_tokens = token_values(original) == token_values(tokens)
    lines = preview.splitlines()
    line_ends = [match.start() for match in re.finditer("\n", preview)]
    for i in range(1, len(tokens) - 1):
        before, dot, after = tokens[i - 1:i + 2]
        if dot[0] != "." or not IDENTIFIER.fullmatch(after[0]):
            continue
        if before[0] not in {")", "]"} and not IDENTIFIER.fullmatch(before[0]):
            continue
        if "\n" not in preview[before.end():after.start()]:
            continue
        line = bisect.bisect_left(line_ends, dot.start())
        if before[0] == ")" and LEADING_DOT.match(lines[line]) and (
            (line and LEADING_DOT.match(lines[line - 1]))
            or (line + 1 < len(lines) and LEADING_DOT.match(lines[line + 1]))
        ):
            continue
        reference_line = source.count("\n", 0, original[i].start()) + 1 if same_tokens else None
        yield reference_line, line + 1, before[0] + " ↵ ." + after[0]


def eclipse_jar():
    if jar := os.environ.get("CC_ECLIPSE_FORMATTER_JAR"):
        return Path(jar).expanduser()
    plugins = Path.home() / "Library/Application Support/JetBrains"
    jars = sorted(plugins.glob("IntelliJIdea*/plugins/EclipseFormatter/lib/eclipse.jar"), reverse=True)
    return next(iter(jars), None)


def report_qualifier_wraps(repo, files):
    profile = repo / "codeformat.xml"
    if not profile.is_file():
        print("canal-format preview unavailable (no codeformat.xml in this repository)")
        return False

    jar = eclipse_jar()
    bundled_java = Path("/Applications/IntelliJ IDEA.app/Contents/jbr/Contents/Home/bin/java")
    java = str(bundled_java) if bundled_java.is_file() else shutil.which("java")
    if jar is None or not jar.is_file() or java is None:
        print("canal-format preview unavailable (requires Java and IntelliJ Eclipse Formatter; set CC_ECLIPSE_FORMATTER_JAR)")
        return True

    runner = Path(__file__).with_name("JavaFormatPreview.java")
    with TemporaryDirectory() as directory:
        result = subprocess.run(
            [java, "-cp", str(jar), str(runner), str(profile), directory, *files], cwd=repo,
            capture_output=True, text=True,
        )
        if result.returncode:
            print("canal-format preview failed")
            print(result.stderr.rstrip())
            return True

        findings = []
        for index, path in enumerate(files):
            source = (repo / path).read_text(encoding="utf-8")
            preview = (Path(directory) / f"{index}.java").read_text(encoding="utf-8")
            for source_line, preview_line, access in qualifier_breaks(source, preview):
                location = f"{path}:{source_line}" if source_line else f"{path} (preview line {preview_line})"
                findings.append(f"{location}: Keep the qualifier with its member: {access}")
        print(f"canal-format preview covered all {len(files)} Java files ({len(findings)} qualifier breaks)")
        for finding in findings:
            print(finding)
        return bool(findings)
