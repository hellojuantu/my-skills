"""Changed-line checks for Maven dependencies, MyBatis mappings and explicit MySQL inputs."""

from pathlib import Path
import re
from xml.parsers import expat

from check_mybatis import XML_MARKUP, PAY_MAPPER, STAR, SQL_TRIVIA, blank, markup, parse_mapper


def pom_findings(root, spans):
    for group in root.iter("dependencies"):
        versions = {}
        for dependency in group.findall("dependency"):
            key = tuple(dependency.findtext(tag, "").strip() for tag in ("groupId", "artifactId", "type", "classifier"))
            if not key[0] or not key[1]:
                continue
            key = key[:2] + (key[2] or "jar", key[3])
            version = dependency.findtext("version", "").strip()
            if version.endswith("-SNAPSHOT") and dependency.findtext("scope", "").strip() != "test":
                yield spans[dependency.find("version")][0], "snapshot-dependency", "Verify that the release build pins a published version."
            if key in versions and versions[key][0] != version:
                yield spans[dependency][0], "dependency-version", "Resolve conflicting versions of this Maven dependency."
                yield versions[key][1], "dependency-version", "Resolve conflicting versions of this Maven dependency."
            versions[key] = version, spans[dependency][0]


def matches(source, pattern, rule, message):
    for match in re.finditer(pattern, source, re.I):
        yield source.count("\n", 0, match.start()) + 1, rule, message


def xml_findings(path, source):
    pom = Path(path).name == "pom.xml"
    if not pom and "<mapper" not in source:
        return
    try:
        root, spans = parse_mapper(source)
    except expat.ExpatError as error:
        yield error.lineno, "xml-parse", "Cannot check malformed XML."
        return
    if pom and root.tag == "project":
        yield from pom_findings(root, spans)
        return
    if root.tag != "mapper":
        return
    for node in root.findall("select"):
        line = spans[node][0]
        if "resultClass" in node.attrib:
            yield line, "result-class", "Define a result map for object mapping."
        if node.get("resultType", "").lower() in {"hashmap", "hashtable", "java.util.hashmap", "java.util.hashtable"}:
            yield line, "map-result", "Check the result contract. Prefer a typed projection for fixed columns."
    text = XML_MARKUP.sub(markup, source)
    text = re.sub(r"--[^\n]*|/\*.*?\*/", blank, text, flags=re.S)
    yield from matches(text, r"\$\{[^}]+}", "mapper-substitution", "Prefer bound values. Verify any required identifier against the allowed names.")
    if not PAY_MAPPER.search(source):
        yield from matches(SQL_TRIVIA.sub(blank, text), STAR.pattern, "select-star", "List the required columns explicitly.")


MYSQL_RULES = (
    (STAR.pattern, "select-star", "List the required columns explicitly."),
    (r"\bcount\s*\(\s*1\s*\)", "count-rows", "Use COUNT(*) to express a row count."),
    (r"\bdelete\s+from\b", "physical-delete", "Confirm the retention policy before removing rows."),
    (r"\bcreate\s+procedure\b", "stored-procedure", "Check whether this procedure belongs in application code."),
    (r"\bforeign\s+key\s*\(", "foreign-key", "Check ownership of referential integrity and cascade behavior."),
)
SQL_TOKENS = re.compile(r"""--(?=\s)[^\n]*|\#[^\n]*|/\*.*?\*/|'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|\x60(?:\x60\x60|[^\x60])*\x60""", re.S)


TABLE = re.compile(r"\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?(?:\w+\.)?(\w+)\s*\(([^;]*)\)", re.I)
SQL_NAME = re.compile("[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
INDEX = re.compile(r"(unique\s+)?(?:index|key)\s+(\w+)\s*\(", re.I)


def definitions(body):
    depth = 0
    start = 0
    for token in re.finditer(r"[(),]", body):
        if token[0] == "(":
            depth += 1
        elif token[0] == ")":
            depth -= 1
        elif depth == 0:
            yield start, body[start:token.start()]
            start = token.end()
    yield start, body[start:]


def table_findings(text, statement, pay):
    table_line = text.count("\n", 0, statement.start(1)) + 1
    if not SQL_NAME.fullmatch(statement[1]):
        yield table_line, "table-name", "Use lowercase table names without repeated underscores."
    columns = set()
    composite_key = False
    for offset, item in definitions(statement[2]):
        line = text.count("\n", 0, statement.start(2) + offset + len(item) - len(item.lstrip())) + 1
        item = item.strip()
        if re.match(r"primary\s+key\s*\(\s*\w+\s*,", item, re.I):
            composite_key = True
            continue
        index = INDEX.match(item)
        if index:
            prefix = "uk_" if index[1] else "idx_"
            if not index[2].startswith(prefix):
                yield line, "index-name", f"Use the {prefix} prefix for this index."
            continue
        column = re.match(r"(\w+)\s+(\w+)", item)
        if not column or column[1].lower() in {"primary", "foreign", "unique", "constraint", "check", "fulltext", "spatial"}:
            continue
        columns.add(column[1].lower())
        if not SQL_NAME.fullmatch(column[1]):
            yield line, "column-name", "Use lowercase column names without repeated underscores."
        if column[2].lower() in {"float", "double"}:
            yield line, "approximate-column", "Use DECIMAL when the stored value must be exact."
        size = re.match(r"\w+\s+varchar\s*\(\s*(\d{1,10})\s*\)", item, re.I)
        if size and int(size[1]) > 5000:
            yield line, "wide-varchar", "Review storage for VARCHAR lengths above 5000."
    required = {"gmt_create", "gmt_modified"} if pay else {"create_time", "update_time"}
    if not (pay and composite_key):
        required.add("id")
    missing = required - columns
    if missing:
        yield table_line, "table-fields", "Check the table contract for " + ", ".join(sorted(missing)) + "."


def mysql_findings(source, *, pay=False):
    text = SQL_TOKENS.sub(lambda m: m[0][1:-1] if m[0].startswith(chr(96)) else blank(m), source)
    for pattern, rule, message in MYSQL_RULES:
        yield from matches(text, pattern, rule, message)
    for statement in TABLE.finditer(text):
        yield from table_findings(text, statement, pay)
