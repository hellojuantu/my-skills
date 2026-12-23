"""Inspect MyBatis SQL separately from dynamic XML tags and mapper metadata."""

import re
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat


XML_MARKUP = re.compile(r"<!\[CDATA\[.*?\]\]>|<!--.*?-->|<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", re.S)
SQL_COMPARISON = re.compile(r"&lt;|&gt;|>")


def mapper_comparison_lines(source):
    """Return lines with SQL comparison operators written outside CDATA in a MyBatis mapper."""
    if "<mapper" not in source:
        return set()
    spans = []
    position = 0
    for markup in XML_MARKUP.finditer(source):
        spans.append((position, markup.start()))
        position = markup.end()
    spans.append((position, len(source)))
    return {source.count("\n", 0, match.start()) + 1 for start, end in spans for match in SQL_COMPARISON.finditer(source, start, end)}


# Leave SQL inside CDATA visible, including comparisons, but skip XML attributes and SQL trivia.
PAY_MAPPER = re.compile(r"""\bnamespace\s*=\s*['"]com\.clougence\.pay\.""")
SQL_TRIVIA = re.compile(
    r"""--[^\n]*|/\*.*?\*/|'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|""" +
    r"`(?:``|[^`])*`|[#$]\{[^}]*}", re.S
)
MULTI_TABLE = re.compile(r"\b(?:straight_)?join\b|\(\s*(?P<query>select|with)\b", re.I)


COLUMN = re.compile(r"`(\w+)`\.`(\w+)`[ \t]+`(\w+)`(,?)")
STAR = re.compile(r"\bselect\s+(?:distinct\s+)?(?:[\w`]+\.)?\*", re.I)


def parse_mapper(source):
    """Record XML element spans so a deleted projection line is visible to diff checks."""
    parser = expat.ParserCreate()
    builder = TreeBuilder()
    spans = {}

    def start(tag, attributes):
        spans[builder.start(tag, attributes)] = parser.CurrentLineNumber

    def end(tag):
        node = builder.end(tag)
        spans[node] = (spans[node], parser.CurrentLineNumber)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    parser.Parse(source, True)
    return builder.close(), spans


def reference_mapper(source):
    """Use the mapper's explicit persistence contract, including inherited fields."""
    if not source:
        return {}, set()
    try:
        root, _ = parse_mapper(source)
    except expat.ExpatError:
        return {}, set()
    fields = {m.get("type"): [(c.get("column"), c.get("property")) for c in m]
              for m in root.findall("resultMap") if m.get("type", "").split(".")[-1] == m.get("id")}
    return fields, {sql.get("id") for sql in root.findall("sql")}


def column_findings(fragment, first, table, columns):
    expected = fragment.get("id")
    rows = [(first + offset, row.strip()) for offset, row in enumerate((fragment.text or "").splitlines()) if row.strip()]
    if len(fragment):
        yield first, f"{expected} must always return the same columns. Remove dynamic branches."
        return
    if not rows or columns is not None and len(rows) != len(columns):
        yield first, f"{expected} must list every resultMap column, one per line."
        return
    for index, (line, row) in enumerate(rows):
        match = COLUMN.fullmatch(row)
        if match is None:
            function = re.match(r"(\w+)\s*\(", row)
            if function:
                yield line, f"Return original values. Remove {function[1]}() from {expected}."
            else:
                yield line, "Use one backtick-quoted table.column and matching alias per line."
            return
        table = table or match[1]
        column = columns[index] if columns is not None else match[2]
        comma = "," if index < len(rows) - 1 else ""
        if match.groups() != (table, column, column, comma):
            yield line, f"Expected {table}.{column} with alias {column} in resultMap order."
            return


def projection_findings(root, spans, changed, previous, read_owner):
    fragments = {sql.get("id"): sql for sql in root.findall("sql")}
    mappings = {m.get("id"): m for m in root.findall("resultMap")}
    previous_maps, previous_fragments = reference_mapper(previous)
    tables = {}
    mapped_columns = {}
    used = set()
    for query in root.findall("select"):
        line = spans[query][0]
        current = changed(query)
        if current and query.get("resultType", "").endswith("DO"):
            yield line, "Map entity queries with an explicit resultMap."
        prefix = query.text or ""
        if current and STAR.search(prefix):
            yield line, "Use a shared column list instead of SELECT *."
            continue
        result = query.get("resultMap", "")
        mapping = mappings.get(result)
        name = (mapping.get("type", "") if mapping is not None else result).split(".")[-1]
        if not name.endswith("DO"):
            continue
        if mapping is not None and result != name:
            if current and not changed(mapping):
                yield line, f"Use the full resultMap for the queried table instead of '{result}'."
            continue
        expected = name[:1].lower() + name[1:] + "Columns"
        ref = query[0].get("refid", "") if len(query) and query[0].tag == "include" else ""
        table = re.match(r"\s*FROM\s+`?(\w+)", query[0].tail or "", re.I) if ref else None
        if not (re.fullmatch(r"\s*SELECT\b\s*(?:DISTINCT\b\s*)?", prefix, re.I) and table and ref.split(".")[-1] == expected):
            if current:
                yield line, f'Load the complete {name} with <include refid="{expected}"/>.'
            continue
        if ref == expected:
            tables.setdefault(ref, table[1])
            if current:
                used.add(expected)
            if ref not in fragments and (current or ref in previous_fragments):
                yield line, f'Missing <sql id="{expected}"> for {name}.'
            elif tables[ref] != table[1] and current:
                yield line, f"Use {expected} only with {tables[ref]}."

    for mapping_id, mapping in mappings.items():
        entity = mapping.get("type", "")
        name = entity.split(".")[-1]
        if not name.endswith("DO") or mapping.get("extends") or any(c.tag not in {"id", "result"} for c in mapping):
            continue
        expected = name[:1].lower() + name[1:] + "Columns"
        fragment = fragments.get(expected)
        if not (changed(mapping) or expected in used or fragment is not None and changed(fragment)):
            continue
        line = spans[mapping][0]
        if mapping_id != name:
            yield line, f"Use one full resultMap named '{name}'. A partial '{mapping_id}' can leave properties unset."
            continue
        for child in mapping:
            if not child.get("column") or not child.get("property"):
                yield spans[child][0], "Declare both column and property."
            elif child.get("column") == "id" and child.tag != "id":
                yield spans[child][0], "Map the primary key with <id>."
        fields = [(c.get("column"), c.get("property")) for c in mapping]
        owner = name[:-2] + "Mapper"
        if root.get("namespace", "").split(".")[-1] != owner:
            owner_maps, _ = reference_mapper(read_owner(owner))
            reference = owner_maps.get(entity)
            if reference and reference != fields:
                missing = [str(c) for c, p in reference if (c, p) not in fields]
                detail = " Missing " + ", ".join(missing) + "." if missing else ""
                yield line, f"Match the full {name} column and property list in {owner}.{detail}"
        prior = previous_maps.get(entity, [])
        if set(fields) < set(prior):
            missing = ", ".join(str(c) for c, p in prior if (c, p) not in fields)
            yield line, f"Check removed {name} mappings for {missing}. Partial reads can leave properties unset."
        if fragment is None:
            continue
        columns = [c for c, _ in fields]
        if len(set(columns)) != len(columns):
            yield line, f"Map each {name} column once."
        mapped_columns[expected] = columns

    for key, fragment in fragments.items():
        if key and key.endswith("DOColumns") and (changed(fragment) or key in mapped_columns):
            yield from column_findings(fragment, spans[fragment][0], tables.get(key), mapped_columns.get(key))


def blank(match):
    return " " + "\n" * match[0].count("\n")


def markup(match):
    return match[0][9:-3] if match[0].startswith("<![CDATA[") else blank(match)


def mapper_findings(source, additions, gaps, single_table=False, *, previous="", read_owner=lambda name: ""):
    if "<mapper" not in source:
        return
    tag = next((m[0] for m in XML_MARKUP.finditer(source) if m[0].startswith("<mapper")), None)
    pay = tag is not None and PAY_MAPPER.search(tag)
    if tag is None or not (single_table or pay):
        return
    sql = SQL_TRIVIA.sub(blank, XML_MARKUP.sub(markup, source))
    for token in MULTI_TABLE.finditer(sql):
        line = sql.count("\n", 0, token.end()) + 1
        if line in additions:
            kind = "subquery" if token["query"] else "JOIN"
            yield line, f"Use a single table here. Move the {kind} to a separate mapper query."
    if pay:
        try:
            root, spans = parse_mapper(source)
        except expat.ExpatError as error:
            yield error.lineno, f"Invalid mapper XML: {error}"
            return

        def changed(node):
            first, last = spans[node]
            return any(first <= n <= last for n in additions) or any(first <= gap < last for gap in gaps)

        yield from projection_findings(root, spans, changed, previous, read_owner)
