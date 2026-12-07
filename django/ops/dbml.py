############################################################
#  [*] DBML check — database.dbml against the live catalog
#
#  database.dbml (repo root) is the drawn model of the
#  database: written by hand, notes and all, so it reads
#  well in dbdiagram. This keeps it true. It reads the file
#  (the subset of DBML it uses: Project, Table — columns,
#  indexes and checks blocks, notes — Ref and TableGroup)
#  and compares it with the catalog of the database it runs
#  against, the public schema's tables and views:
#
#    columns   — names in physical order, types, NOT NULL,
#                identity (increment), defaults, generated
#                columns, stored or virtual (their note must
#                say generated)
#    keys      — the primary key, every UNIQUE (a column's
#                unique, or a unique index), every index by
#                its name (not the pattern-ops twins Django
#                adds to indexed varchars, the `_like` ones)
#    checks    — every CHECK constraint by name, both ways
#    lines     — every FOREIGN KEY has one; any other line
#                is a logical join, from columns the
#                database has to a key (the primary key or
#                a UNIQUE set) of the other table; and each
#                line's two ends are what its columns allow
#                (line_problems tells the rules)
#
#  Every difference comes back as one readable line; none
#  means the file is the database.
############################################################


import json
import re

TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*)
  | (?P<triple>'''.*?''')
  | (?P<string>'(?:[^'\\]|\\.)*')
  | (?P<expr>`[^`]*`)
  | (?P<quoted>"[^"]*")
  | (?P<number>\d+\.\d+(?![\w#]))
  | (?P<punct>[{}\[\](),:.<>?-])
  | (?P<word>[^\s{}\[\](),:.<>?'"`-]+)
""", re.S | re.X)

# PostgreSQL's format_type names → the DBML spelling
TYPES = {"timestamp with time zone": "timestamptz", "character varying": "varchar"}

# The relations a Ref may draw — many-to-one, one-to-many,
# one-to-one, many-to-many — either end marked ? where it
# may be zero
RELATIONS = {start + core + end for core in (">", "<", "-", "<>") for start in ("", "?") for end in ("", "?")}








############################################################
# tokens
############################################################
#
# The file → its tokens as (kind, text): strings and
# expressions unquoted (a string's \' unescaped), comments
# and whitespace dropped. Anything else is an error naming
# the line, not a silently skipped character.
#
# Used by:
#   - read (below)
############################################################

def tokens(text):
    out, at = [], 0
    while at < len(text):
        match = TOKEN.match(text, at)
        if not match:
            raise ValueError(f"database.dbml line {text.count(chr(10), 0, at) + 1}: unexpected {text[at:at + 20]!r}")
        kind, value = match.lastgroup, match.group()
        at = match.end()
        if kind in ("ws", "comment"):
            continue
        if kind == "triple":
            value = value[3:-3]
        elif kind == "string":
            value = re.sub(r"\\(.)", r"\1", value[1:-1])
        elif kind in ("expr", "quoted"):
            value = value[1:-1]
        out.append((kind, value))
    return out








############################################################
# Reader
############################################################
#
# Recursive descent over the tokens, one method per DBML
# construct. read() keeps what the check compares: per
# table its columns (name, type, settings), indexes,
# checks and note, and every Ref with its two ends and
# relation; the Project block and the TableGroups are
# skipped, and so are the settings of a table or a line.
############################################################

class Reader:

    def __init__(self, text):
        self.tokens = tokens(text)
        self.at = 0






    ############################################################
    # Reader.peek / take / expect / balanced
    ############################################################
    #
    # The token primitives: look at the next token's text,
    # consume it, consume it only if it is `text` (else fail
    # with what was found), skip a balanced { … } block.
    ############################################################

    def peek(self, offset=0):
        at = self.at + offset
        return self.tokens[at][1] if at < len(self.tokens) else None


    def take(self):
        token = self.tokens[self.at]
        self.at += 1
        return token[1]


    def expect(self, text):
        found = self.take()
        if found != text:
            raise ValueError(f"database.dbml: expected {text!r}, found {found!r}")


    def balanced(self):
        self.expect("{")
        depth = 1
        while depth:
            token = self.take()
            depth += {"{": 1, "}": -1}.get(token, 0)






    ############################################################
    # Reader.settings
    ############################################################
    #
    # A [ … ] list → {key: value}: keys of several words
    # (not null) joined by a space, a key without a value
    # mapped to True. No list, no settings.
    ############################################################

    def settings(self):
        found = {}
        if self.peek() != "[":
            return found
        self.take()
        while self.peek() != "]":
            key = []
            while self.peek() not in (":", ",", "]"):
                key.append(self.take())
            value = True
            if self.peek() == ":":
                self.take()
                value = self.take()
            found[" ".join(key)] = value
            if self.peek() == ",":
                self.take()
        self.take()
        return found






    ############################################################
    # Reader.names
    ############################################################
    #
    # One column name or a ( … ) list of them → a list.
    ############################################################

    def names(self):
        if self.peek() != "(":
            return [self.take()]
        self.take()
        found = []
        while self.peek() != ")":
            found.append(self.take())
            if self.peek() == ",":
                self.take()
        self.take()
        return found






    ############################################################
    # Reader.read
    ############################################################
    #
    # The whole file → {"tables": {name: table}, "refs": […]}.
    ############################################################

    def read(self):
        tables, refs = {}, []
        while self.at < len(self.tokens):
            keyword = self.take()
            if keyword == "Table":
                name = self.take()
                tables[name] = self.table()
            elif keyword == "Ref":
                refs.append(self.ref())
            elif keyword in ("Project", "TableGroup"):
                self.take()
                self.settings()
                self.balanced()
            else:
                raise ValueError(f"database.dbml: unexpected {keyword!r} at the top level")
        return {"tables": tables, "refs": refs}






    ############################################################
    # Reader.table
    ############################################################
    #
    # A Table block's body: its columns in order (a type is a
    # word with an optional ( … ) or a quoted name), then the
    # indexes, checks and Note in any order.
    ############################################################

    def table(self):
        self.settings()
        self.expect("{")
        table = {"columns": [], "indexes": [], "checks": [], "note": None}
        while self.peek() != "}":
            word = self.take()
            if word == "indexes" and self.peek() == "{":
                self.take()
                while self.peek() != "}":
                    columns = self.names()
                    table["indexes"].append({"columns": columns, **self.settings()})
                self.take()
            elif word == "checks" and self.peek() == "{":
                self.take()
                while self.peek() != "}":
                    expression = self.take()
                    table["checks"].append({"expression": expression, **self.settings()})
                self.take()
            elif word == "Note" and self.peek() == ":":
                self.take()
                table["note"] = self.take()
            else:
                kind = self.take()
                if self.peek() == "(":
                    while not kind.endswith(")"):
                        kind += self.take()
                table["columns"].append({"name": word, "type": kind, **self.settings()})
        self.take()
        return table






    ############################################################
    # Reader.ref
    ############################################################
    #
    # One Ref line → its ends (table, columns) and the
    # relation, one of RELATIONS (anything else fails); its
    # settings are read past.
    ############################################################

    def ref(self):
        if self.peek() != ":":
            self.take()
        self.expect(":")
        ends = []
        relation = ""
        for side in range(2):
            table = self.take()
            self.expect(".")
            ends.append((table, tuple(self.names())))
            if side == 0:
                while self.peek() in ("?", "<", ">", "-"):
                    relation += self.take()
                if relation not in RELATIONS:
                    raise ValueError(f"database.dbml: unknown relation {relation!r}")
        self.settings()
        return {"from": ends[0], "to": ends[1], "relation": relation}








############################################################
# CATALOG_SQL / catalog
############################################################
#
# The public schema's tables and views, each with its
# columns in physical order (format_type spelling, NOT NULL,
# default or generation expression, identity, generated),
# indexes (name, definition, unique, primary) and
# constraints (name, type, definition) — one JSON document.
#
# Used by:
#   - check (below)
############################################################

CATALOG_SQL = """
    SELECT coalesce(json_object_agg(c.relname, json_build_object(
        'columns', (SELECT coalesce(json_agg(json_build_object(
                        'name', a.attname, 'type', format_type(a.atttypid, a.atttypmod), 'not_null', a.attnotnull,
                        'default', pg_get_expr(d.adbin, d.adrelid), 'identity', a.attidentity,
                        'generated', a.attgenerated) ORDER BY a.attnum), '[]')
                    FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
                    WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped),
        'indexes', (SELECT coalesce(json_agg(json_build_object(
                        'name', i.relname, 'def', pg_get_indexdef(x.indexrelid), 'unique', x.indisunique,
                        'primary', x.indisprimary)), '[]')
                    FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid WHERE x.indrelid = c.oid),
        'constraints', (SELECT coalesce(json_agg(json_build_object(
                        'name', k.conname, 'type', k.contype, 'def', pg_get_constraintdef(k.oid))), '[]')
                    FROM pg_constraint k WHERE k.conrelid = c.oid AND k.contype IN ('p', 'u', 'f', 'c'))
    )), '{}')
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v')
"""


def catalog(cursor):
    cursor.execute(CATALOG_SQL)
    found = cursor.fetchone()[0]
    return found if isinstance(found, dict) else json.loads(found)








############################################################
# check
############################################################
#
# The differences between `text` (the DBML) and the database
# `cursor` reads, one sentence each — none when the file is
# the database. The rules are the file header's. `tables`
# narrows it to those tables and the lines between them (a
# test draws a few, not the whole database).
#
# Used by:
#   - the dbml_check command
#   - ops/tests/test_dbml.py
############################################################

def check(text, cursor, tables=None):
    drawn = Reader(text).read()
    live = catalog(cursor)
    if tables is not None:
        live = {name: info for name, info in live.items() if name in tables}
    problems = []


    # STEP 1: tables, both ways, and each one's columns, keys,
    # indexes and checks
    # =======================================================
    for name in sorted(set(drawn["tables"]) | set(live)):
        if name not in drawn["tables"]:
            problems.append(f"{name}: in the database, not drawn")
        elif name not in live:
            problems.append(f"{name}: drawn, not in the database")
        else:
            problems += table_problems(name, drawn["tables"][name], live[name])


    # STEP 2: the lines — every foreign key has one; any
    # other is a logical join, from columns the database
    # has to a key of the other table; each line's ends as
    # its columns allow
    # ====================================================
    keys = {}
    for table, info in live.items():
        for constraint in info["constraints"]:
            if constraint["type"] == "f":
                match = re.match(r"FOREIGN KEY \((.+?)\) REFERENCES (\w+)\((.+?)\)", constraint["def"])
                key = ((table, _columns(match.group(1))), (match.group(2), _columns(match.group(3))))
                if tables is None or key[1][0] in tables:
                    keys[key] = constraint["name"]
    # Each line is keyed (referencing end, referenced end):
    # the < and - lines, written referenced end first, turn
    # round (a - line's foreign key is its right-hand end)
    lines = {}
    for ref in drawn["refs"]:
        child_left = ref["relation"].strip("?") in (">", "<>")
        lines[(ref["from"], ref["to"]) if child_left else (ref["to"], ref["from"])] = ref["relation"]
    for ends, name in sorted(keys.items()):
        if ends[::-1] in lines and ends not in lines:
            problems.append(f"foreign key {name} ({_end(ends[0])} → {_end(ends[1])}) is drawn the wrong way round")
            del lines[ends[::-1]]
        elif ends not in lines:
            problems.append(f"foreign key {name} ({_end(ends[0])} → {_end(ends[1])}) has no line")
    for ends, relation in sorted(lines.items()):
        line = f"line {_end(ends[0])} → {_end(ends[1])}"
        missing = [f"{table}.{column}" for table, columns in ends for column in columns
                   if not any(c["name"] == column for c in live.get(table, {}).get("columns", []))]
        if missing:
            problems.append(f"{line}: the database has no {', '.join(missing)}")
        elif ends not in keys and not _is_key(live[ends[1][0]], ends[1][1]):
            problems.append(f"{line} is no foreign key, and {_end(ends[1])} is no key of {ends[1][0]}")
        else:
            problems += line_problems(line, relation, ends, live)
    return problems








############################################################
# table_problems
############################################################
#
# One table's differences: its columns in order and each
# column's type / NOT NULL / identity / default (a generated
# column: its note says generated), the primary key, the
# UNIQUE sets, the plain indexes by name (no _like twins)
# and the CHECKs by name.
#
# Used by:
#   - check (above)
############################################################

def table_problems(name, drawn, live):
    problems = []
    columns = {column["name"]: column for column in drawn["columns"]}
    live_names = [column["name"] for column in live["columns"]]
    if live_names != [column["name"] for column in drawn["columns"]]:
        problems.append(f"{name}: columns differ — the database has {live_names}")

    drawn_pk = {column["name"] for column in drawn["columns"] if column.get("pk")}
    for index in drawn["indexes"]:
        if index.get("pk"):
            drawn_pk |= set(index["columns"])
    live_pk = set()
    for constraint in live["constraints"]:
        if constraint["type"] == "p":
            live_pk = set(_columns(re.search(r"\((.*)\)", constraint["def"]).group(1)))
    if drawn_pk != live_pk:
        problems.append(f"{name}: primary key drawn {sorted(drawn_pk)}, in the database {sorted(live_pk)}")

    for column in live["columns"]:
        mine = columns.get(column["name"])
        if mine is None:
            continue
        where = f"{name}.{column['name']}"
        kind = re.sub(r"^character varying\((\d+)\)$", r"varchar(\1)", column["type"])
        if TYPES.get(kind, kind) != mine["type"]:
            problems.append(f"{where}: type drawn {mine['type']!r}, in the database {TYPES.get(kind, kind)!r}")
        not_null = bool(mine.get("not null") or mine.get("pk") or column["name"] in drawn_pk)
        if column["not_null"] != not_null:
            problems.append(f"{where}: NOT NULL drawn {not_null}, in the database {column['not_null']}")
        if (column["identity"] in ("a", "d")) != bool(mine.get("increment")):
            problems.append(f"{where}: identity (increment) differs")
        if column["generated"] in ("s", "v"):
            if "generated" not in str(mine.get("note", "")):
                problems.append(f"{where}: generated ({column['default']}) — its note does not say so")
        elif (column["default"] is None) != ("default" not in mine) or (
                column["default"] and str(mine.get("default")).lower() not in column["default"].lower()):
            problems.append(f"{where}: default drawn {mine.get('default')!r}, in the database {column['default']!r}")

    live_unique = sorted(_index_columns(index["def"]) for index in live["indexes"]
                         if index["unique"] and not index["primary"])
    drawn_unique = sorted([[column["name"]] for column in drawn["columns"] if column.get("unique")]
                          + [list(index["columns"]) for index in drawn["indexes"] if index.get("unique")])
    if live_unique != drawn_unique:
        problems.append(f"{name}: unique sets drawn {drawn_unique}, in the database {live_unique}")

    live_plain = {index["name"] for index in live["indexes"]
                  if not index["unique"] and not index["name"].endswith("_like")}
    drawn_plain = {index.get("name") for index in drawn["indexes"] if not index.get("pk") and not index.get("unique")}
    for missing in sorted(live_plain - drawn_plain):
        problems.append(f"{name}: index {missing} not drawn")
    for extra in sorted(drawn_plain - live_plain, key=str):
        problems.append(f"{name}: drawn index {extra} not in the database")

    live_checks = {constraint["name"] for constraint in live["constraints"] if constraint["type"] == "c"}
    drawn_checks = {check.get("name") for check in drawn["checks"]}
    for missing in sorted(live_checks - drawn_checks):
        problems.append(f"{name}: CHECK {missing} not drawn")
    for extra in sorted(drawn_checks - live_checks, key=str):
        problems.append(f"{name}: drawn check {extra} not in the database")
    return problems








############################################################
# line_problems
############################################################
#
# One line's ends against its columns. Two rules are the
# ones dbdiagram checks as it draws (a file this passes
# shows no warning there): the referenced end is optional
# (?) exactly when the referencing column is nullable, and
# the line is one-to-one (-) exactly when the referencing
# column is unique. The third is how dbdiagram's SQL import
# writes every foreign key: the referencing end optional,
# since no constraint gives a row its children. A
# many-to-many line says nothing to check.
#
# Used by:
#   - check (above)
############################################################

def line_problems(line, relation, ends, live):
    (child, columns), (parent, _) = ends
    core = relation.strip("?")
    if core == "<>":
        return []
    # The ? marks as written are left, right; only a > line
    # has its referencing end on the left
    child_mark, parent_mark = relation.startswith("?"), relation.endswith("?")
    if core != ">":
        child_mark, parent_mark = parent_mark, child_mark
    info = live[child]
    nullable = any(not column["not_null"] for column in info["columns"] if column["name"] in columns)
    where = _end(ends[0])
    problems = []
    if _is_key(info, columns) != (core == "-"):
        problems.append(f"{line}: drawn one-to-one, but {where} is not unique" if core == "-"
                        else f"{line}: {where} is unique — draw it one-to-one (-)")
    if nullable and not parent_mark:
        problems.append(f"{line}: {where} is nullable — mark the {parent} end optional (?)")
    elif parent_mark and not nullable:
        problems.append(f"{line}: {where} is NOT NULL — the {parent} end is not optional (no ?)")
    if not child_mark:
        problems.append(f"{line}: mark the {child} end optional (?) — no constraint gives every {parent} row one")
    return problems








############################################################
# _columns / _index_columns / _is_key / _end
############################################################
#
# A constraint's "a, b" column list → a tuple of bare names;
# an index definition → its key columns (no DESC, opclass or
# INCLUDE / WHERE tail); whether columns are a key of a
# table (a unique index has exactly them — the primary
# key's is one too); one end of a line, readable.
############################################################

def _columns(text):
    return tuple(part.strip().strip('"') for part in text.split(","))


def _index_columns(definition):
    keys = definition.split(" USING ", 1)[1].split(" INCLUDE ")[0].split(" WHERE ")[0]
    keys = re.search(r"\((.*)\)", keys).group(1)
    return [re.sub(r"\s+(DESC|ASC|\w+_ops)$", "", part.strip()).strip('"') for part in keys.split(",")]


def _is_key(info, columns):
    return any(index["unique"] and sorted(_index_columns(index["def"])) == sorted(columns) for index in info["indexes"])


def _end(end):
    table, columns = end
    return f"{table}.{columns[0]}" if len(columns) == 1 else f"{table}.({', '.join(columns)})"
