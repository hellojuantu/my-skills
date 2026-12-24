"""Read IntelliJ IDEA offline inspection reports for the selected Java lines."""

import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote
import xml.etree.ElementTree as ET


def mysql_inspection_options(repo, work):
    mapping = repo / ".idea/sqldialects.xml"
    if mapping.is_file():
        try:
            project = ET.parse(mapping).find("./component[@name='SqlDialectMappings']/file[@url='PROJECT']")
        except ET.ParseError as error:
            raise ValueError(f"Invalid IDEA SQL dialect mapping in {mapping}: {error}") from error
        if project is not None:
            dialect = project.get("dialect")
            if dialect != "MySQL":
                raise ValueError(f"--mysql conflicts with project dialect {dialect!r} in {mapping}. "
                                 "Select MySQL for the project or omit --mysql.")
            return ""

    # Override the inherited dialect only for the headless process.
    config = work / "config"
    (config / "options").mkdir(parents=True)
    (config / "options/other.xml").write_text(
        '<application><component name="PropertyService"><![CDATA['
        '{"keyToString":{"DBE.Default.Dialect":"MySQL"}}'
        ']]></component></application>', encoding="utf-8")
    return f"-Didea.config.path={config}\n-Didea.settings.sync.enabled=false\n"


def inspect_project(repo, profile, additions, *, mysql=False):
    launcher = os.environ.get("IDEA_INSPECT") or shutil.which("inspect.sh") or "/Applications/IntelliJ IDEA.app/Contents/bin/inspect.sh"
    if not profile.is_file():
        raise ValueError(f"Inspection profile not found: {profile}")
    with TemporaryDirectory() as directory:
        work = Path(directory)
        report = work / "report"
        report.mkdir()
        # A reused headless VFS can report line numbers from the previous run.
        env = os.environ.copy()
        options = Path(env.get("IDEA_VM_OPTIONS") or Path(launcher).resolve().with_name("idea.vmoptions"))
        extra = mysql_inspection_options(repo, work) if mysql else ""
        if options.is_file() or extra:
            base = options.read_text(encoding="utf-8") if options.is_file() else ""
            vm = work / "inspect.vmoptions"
            vm.write_text(base + f"\n-Didea.system.path={work / 'system'}\n" + extra, encoding="utf-8")
            env["IDEA_VM_OPTIONS"] = str(vm)
        result = subprocess.run([launcher, str(repo), str(profile.resolve()), str(report), "-v0"],
                                cwd=repo, env=env, capture_output=True, text=True)
        if result.returncode:
            detail = (result.stdout + result.stderr).strip()
            raise RuntimeError(f"IDEA inspection failed (exit {result.returncode}): {detail[:1600]}")
        return inspection_findings(repo, report, additions)


def inspection_findings(repo, report, additions):
    files = sorted(report.glob("*.xml")) if report.is_dir() else [report]
    if not files:
        raise ValueError(f"No inspection XML in {report}")
    findings = {}
    valid = False
    for file in files:
        if file.name == ".descriptions.xml":
            continue
        try:
            root = ET.parse(file).getroot()
        except ET.ParseError as error:
            raise ValueError(f"Invalid IDEA XML in {file}: {error}") from error
        if root.tag != "problems":
            continue
        valid = True
        for problem in root.findall("problem"):
            path = unquote(problem.findtext("file", "")).removeprefix("file://")
            path = path.replace("$PROJECT_DIR$", str(repo))
            target = (repo / path).resolve()
            if target.suffix != ".java" or not target.is_relative_to(repo):
                continue
            relative = target.relative_to(repo).as_posix()
            line = int(problem.findtext("line", "0"))
            if line not in additions.get(relative, ()):
                continue
            category = problem.find("problem_class")
            if category is None:
                raise ValueError(f"Missing problem_class in {file}")
            rule = category.get("id", file.stem)
            location = f"{relative}:{line}:"
            detail = problem.findtext("description") or category.text or rule
            language = problem.findtext("language")
            if language and language.upper() != "JAVA":
                continue
            if rule.startswith(("SpellChecking", "Grazie", "SqlResolve", "SqlWithoutWhere")) or rule == "VulnerableLibrariesLocal":
                continue
            # IDEA reports this injected H2 column type as a Java annotator error.
            if rule == "Annotator" and detail.startswith("<type> expected, got 'VARCHAR_IGNORECASE'") and "/src/test/java/" in "/" + relative:
                continue
            message = " ".join(re.sub(r"</?[a-zA-Z][^>]*>", " ", detail).split())
            # IDEA can emit both the global and local inspection for one field.
            field = problem.findtext("highlighted_element")
            if rule == "CanBeFinal" and problem.find("entry_point[@TYPE='field']") is not None:
                rule = "FieldMayBeFinal"
                message = f"Field '{field}' may be final."
            if rule == "FieldMayBeFinal" and field:
                # Also used to suppress the equivalent source hint in layout_findings.
                identity = field
            else:
                # One highlighted dependency can have several distinct transitive issues.
                fingerprint = problem.find("fingerprint")
                identity = (field, detail, language, problem.findtext("offset"), problem.findtext("length"),
                            tuple(sorted(fingerprint.attrib.items())) if fingerprint is not None else ())
            key = (location, rule, identity)
            if key not in findings or category.get("severity") == "ERROR":
                findings[key] = (category.get("severity") == "ERROR", f"{location} [{rule}] {message}")
    if not valid and not (report / ".descriptions.xml").is_file():
        raise ValueError(f"No IDEA inspection results in {report}")
    return findings


def report_inspections(findings, *, whole=False):
    failed = False
    for error, message in findings.values():
        failed |= error
        print(("Error: " if error else "Warning: ") + message)
    scope = "all lines" if whole else "changed lines"
    print(f"IDEA findings on {scope}: {len(findings)}")
    return failed
