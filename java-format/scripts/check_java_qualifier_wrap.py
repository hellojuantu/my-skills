"""Check Java formatting and qualified-access wraps against the project's Eclipse formatter profile."""

import bisect
import difflib
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from check_java_call_wrap import JAVA_LEXEME


IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*\Z")
LEADING_DOT = re.compile(r"\s*\.[A-Za-z_$]")
DEFAULT_PROFILE_NAME = "canal-format"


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


def default_profile_name(path):
    try:
        profiles = list(ET.parse(path).getroot().iter("profile"))
    except ET.ParseError:
        return DEFAULT_PROFILE_NAME
    if len(profiles) == 1 and profiles[0].get("name"):
        return profiles[0].get("name")
    return DEFAULT_PROFILE_NAME


def parse_idea_formatter_config(project_root):
    config_file = project_root / ".idea/eclipseCodeFormatter.xml"
    if not config_file.is_file():
        return None
    try:
        tree = ET.parse(config_file)
    except ET.ParseError:
        return None

    options = {}
    for option in tree.findall(".//ProjectSpecificProfile/option"):
        name = option.attrib.get("name")
        value = option.attrib.get("value")
        if name and value is not None:
            options[name] = value

    raw_path = options.get("pathToConfigFileJava")
    if not raw_path:
        return None
    resolved = Path(raw_path.replace("$PROJECT_DIR$", str(project_root))).expanduser()
    if not resolved.is_absolute():
        resolved = (project_root / resolved).resolve()
    if not resolved.is_file():
        return None
    profile_name = options.get("selectedJavaProfile") or default_profile_name(resolved)
    return resolved, profile_name


def resolve_formatter_config(repo):
    """Resolve the Eclipse formatter XML and profile name from the target project first."""
    repo = Path(repo).resolve()
    if idea_config := parse_idea_formatter_config(repo):
        return idea_config

    local_profile = repo / "codeformat.xml"
    if local_profile.is_file():
        return local_profile, default_profile_name(local_profile)

    if repo.parent != repo:
        if parent_config := parse_idea_formatter_config(repo.parent):
            return parent_config

    return None


def format_drift_hunks(source, preview, changed_lines):
    """Return 1-based source line numbers where changed lines differ from the project's formatter preview."""
    if source == preview or not changed_lines:
        return []
    src_lines = source.splitlines()
    prev_lines = preview.splitlines()
    matcher = difflib.SequenceMatcher(a=src_lines, b=prev_lines, autojunk=False)
    drifts = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        start_line = i1 + 1
        end_line = max(i2, start_line)
        if any(start_line <= line <= end_line for line in changed_lines):
            sample = src_lines[i1].strip() if i1 < len(src_lines) else ""
            expected = prev_lines[j1].strip() if j1 < len(prev_lines) else ""
            drifts.append((start_line, sample, expected))
    return drifts


def format_profile_label(repo, profile_path, profile_name):
    try:
        display = profile_path.relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        display = str(profile_path)
    return f"{display} [{profile_name}]"


class FormatterUnavailable(RuntimeError):
    pass


def format_snapshots(repo, sources, *, preserve_calls=False):
    resolved = resolve_formatter_config(repo)
    if resolved is None:
        raise FormatterUnavailable("Formatter preview unavailable (no codeformat.xml or .idea/eclipseCodeFormatter.xml found for this project)")

    profile, profile_name = resolved
    label = format_profile_label(repo, profile, profile_name)
    jar = eclipse_jar()
    bundled_java = Path("/Applications/IntelliJ IDEA.app/Contents/jbr/Contents/Home/bin/java")
    java = str(bundled_java) if bundled_java.is_file() else shutil.which("java")
    if jar is None or not jar.is_file() or java is None:
        raise FormatterUnavailable(f"{profile_name} preview ({label}) unavailable (requires Java and IntelliJ Eclipse Formatter; set CC_ECLIPSE_FORMATTER_JAR)")

    runner = Path(__file__).with_name("java") / "formatter" / "JavaFormatPreview.java"
    with TemporaryDirectory() as directory:
        out_dir = Path(directory) / "out"
        out_dir.mkdir()
        input_paths = []
        for index, source in enumerate(sources.values()):
            snapshot = Path(directory) / f"{index}.java"
            snapshot.write_bytes(source.encode("utf-8"))
            input_paths.append(str(snapshot))

        flags = ["--preserve-calls"] if preserve_calls else []
        result = subprocess.run(
            [java, "-cp", str(jar), str(runner), *flags, "--profile", profile_name, str(profile), str(out_dir), *input_paths],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise RuntimeError(f"{profile_name} preview ({label}) failed\n{result.stderr.rstrip()}")
        previews = {path: (out_dir / f"{index}.java").read_bytes().decode("utf-8")
                    for index, path in enumerate(sources)}
        return profile_name, label, previews


def print_format_diff(sources, previews):
    for path, source in sources.items():
        preview = previews[path]
        if source == preview:
            print(f"Unchanged: {path}")
            continue
        for line in difflib.unified_diff(source.splitlines(True), preview.splitlines(True),
                                         fromfile=f"a/{path}", tofile=f"b/{path}"):
            print(line, end="")
            if not line.endswith("\n"):
                print("\n\\ No newline at end of file")


def report_qualifier_wraps(repo, sources, additions, *, whole=False):
    try:
        profile_name, label, previews = format_snapshots(repo, sources)
    except FormatterUnavailable as error:
        print(error)
        return False
    except RuntimeError as error:
        print(error)
        return True

    scope = "all lines" if whole else "changed lines"
    action = "Format code" if whole else "Format changed code"
    wrap_findings = []
    drift_findings = []
    for path, source in sources.items():
        preview = previews[path]
        break_lines = set()
        for source_line, preview_line, access in qualifier_breaks(source, preview):
            if source_line:
                break_lines.add(source_line)
            location = f"{path}:{source_line}" if source_line else f"{path} (preview line {preview_line})"
            wrap_findings.append(f"{location}: Keep the qualifier with its member: {access}")
        if additions and path in additions:
            for line_no, sample, expected in format_drift_hunks(source, preview, additions[path]):
                if line_no in break_lines:
                    continue
                drift_findings.append(
                    f"{path}:{line_no}: {action} with project {label} (got: {sample[:80]!r}, expected: {expected[:80]!r})."
                )

    print(
        f"{profile_name} preview ({label}) covered all {len(sources)} Java files "
        f"({len(wrap_findings)} qualifier breaks, {len(drift_findings)} format diffs on {scope})"
    )
    for finding in wrap_findings:
        print(finding)
    for finding in drift_findings:
        print(finding)
    return bool(wrap_findings or drift_findings)
