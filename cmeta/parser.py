"""CMeta text <-> Model. The format is described in the README."""

import re
from typing import Dict, List, Optional, Tuple

from .exceptions import CMetaFormatError, CMetaParseError
from .models import Column, Join, Lake, Model, Table

# Only \r\n, \n and \r end a line. str.splitlines() would also split on characters such as
# U+2028 or \x0b, which are perfectly valid inside a description.
_LINE_BREAK = re.compile(r"\r\n|\n|\r")

# Descriptions: [ ... ]. A backslash followed by anything else is kept as a literal backslash.
_DESC_ESCAPE = {"\\": "\\\\", "]": "\\]", "<": "\\<", ">": "\\>", "\n": "\\n", "\r": "\\r"}
_DESC_UNESCAPE = {"\\": "\\", "]": "]", "<": "<", ">": ">", "n": "\n", "r": "\r"}

# Quoted names: " ... "
_QUOTED_ESCAPE = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r"}
_QUOTED_UNESCAPE = {"\\": "\\", '"': '"', "n": "\n", "r": "\r"}

# What ends a bare (unquoted) name in a join endpoint, besides whitespace
_ENDPOINT_STOPS = '.<>[]"\\'
_CARDINALITY = re.compile(r"[^\s<>\[\]]+")


class _Malformed(Exception):
    """A line is broken. The reason ends up in the CMetaParseError."""


# ------------------------------------------------------------------------------- reading


def _read_escaped(
    s: str, i: int, close: str, unescape: Dict[str, str], what: str
) -> Tuple[str, int]:
    """Reads from s[i] up to the first unescaped `close`. Returns the text and the position after it."""
    out: List[str] = []
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            nxt = s[i + 1] if i + 1 < len(s) else ""
            if nxt and nxt in unescape:
                out.append(unescape[nxt])
                i += 2
                continue
            out.append(ch)
            i += 1
            continue
        if ch == close:
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    raise _Malformed(f"Unterminated {what}")


def _read_description(s: str, i: int) -> Tuple[str, int]:
    return _read_escaped(s, i + 1, "]", _DESC_UNESCAPE, "description")


def _read_name(s: str, i: int, stops: str) -> Tuple[str, int]:
    """A quoted name, or a bare one that runs until whitespace or one of `stops`."""
    if i < len(s) and s[i] == '"':
        return _read_escaped(s, i + 1, '"', _QUOTED_UNESCAPE, "quoted name")
    j = i
    while j < len(s) and not s[j].isspace() and s[j] not in stops:
        j += 1
    if j == i:
        raise _Malformed("Expected a name")
    return s[i:j], j


def _read_type(s: str, i: int) -> Tuple[str, int]:
    """A type in <...>, which may itself contain balanced <...> (list<item: string>)."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "<":
            depth += 1
        elif s[j] == ">":
            depth -= 1
            if depth == 0:
                text = s[i + 1 : j].strip()
                if not text:
                    raise _Malformed("Empty type")
                return text, j + 1
    raise _Malformed("Unterminated type")


def _expect_end(s: str, i: int) -> None:
    if s[i:].strip():
        raise _Malformed(f"Unexpected text {s[i:].strip()!r}")


def _parse_container(content: str) -> Tuple[str, Optional[str]]:
    if content.startswith('"'):
        name, i = _read_escaped(content, 1, '"', _QUOTED_UNESCAPE, "quoted name")
    else:
        bracket = content.find("[")
        stop = bracket if bracket != -1 else content.rfind(":")
        if stop == -1:
            raise _Malformed("Expected ':' at the end of the line")
        name, i = content[:stop].strip(), stop
        if not name or any(ch in name for ch in ":]"):
            raise _Malformed("Invalid name (quote names that contain ':' or ']')")
    description: Optional[str] = None
    if i < len(content) and content[i] == "[":
        description, i = _read_description(content, i)
    if content[i:].strip() != ":":
        raise _Malformed("Expected ':' after the name and description")
    return name, description


def _parse_column(content: str) -> Column:
    name, i = _read_name(content, 2, "<[")
    data_type: Optional[str] = None
    if i < len(content) and content[i] == "<":
        data_type, i = _read_type(content, i)
    description: Optional[str] = None
    if i < len(content) and content[i] == "[":
        description, i = _read_description(content, i)
    _expect_end(content, i)
    return Column(name=name, data_type=data_type or "string", description=description)


def _read_endpoint(s: str, i: int) -> Tuple[str, str, int]:
    table, i = _read_name(s, i, _ENDPOINT_STOPS)
    if i >= len(s) or s[i] != ".":
        raise _Malformed("Expected 'table.column' (quote names that contain '.')")
    column, i = _read_name(s, i + 1, _ENDPOINT_STOPS)
    return table, column, i


def _skip_spaces(s: str, i: int) -> int:
    while i < len(s) and s[i].isspace():
        i += 1
    return i


def _parse_join(content: str) -> Join:
    from_table, from_column, i = _read_endpoint(content, 2)
    if i < len(content) and content[i] == ".":
        raise _Malformed("Unexpected '.' in a join (quote names that contain '.')")
    j = _skip_spaces(content, i)
    if j == i or not content.startswith("->", j):
        raise _Malformed("Expected ' -> ' between the two sides of a join")
    k = _skip_spaces(content, j + 2)
    if k == j + 2:
        raise _Malformed("Expected ' -> ' between the two sides of a join")
    to_table, to_column, i = _read_endpoint(content, k)

    cardinality: Optional[str] = None
    if i < len(content) and content[i] == "<":
        end = content.find(">", i)
        if end == -1 or not _CARDINALITY.fullmatch(content[i + 1 : end]):
            raise _Malformed("Invalid join cardinality")
        cardinality, i = content[i + 1 : end], end + 1
    description: Optional[str] = None
    if i < len(content) and content[i] == "[":
        description, i = _read_description(content, i)
    _expect_end(content, i)
    return Join(from_table, from_column, to_table, to_column, cardinality, description)


def parse_cmeta(text: str) -> Model:
    """
    Parse CMeta text into a Model.
    - Lakes: indent level 0, container line ends with ':'
    - Tables: indent level 1 (2 spaces), container line ends with ':'
    - Columns: indent level 2 (4 spaces), lines start with '* '
    - Joins: indent level 1 (2 spaces), lines start with '~ ', belong to the lake above them
    """
    lakes: List[Lake] = []
    current_lake: Optional[Lake] = None
    current_table: Optional[Table] = None

    for number, raw in enumerate(_LINE_BREAK.split(text), start=1):
        line = raw.rstrip()
        if not line.strip():
            continue
        content = line.lstrip()
        level = (len(line) - len(content)) // 2  # 2 spaces per level

        try:
            if content.startswith("* "):
                if current_table is None:
                    raise CMetaParseError(f"Column without table at line {number}: {line}")
                if level != 2:
                    raise CMetaParseError(
                        f"Columns must be indented at level 2 (4 spaces) at line {number}: {line}"
                    )
                current_table.columns.append(_parse_column(content))

            elif content.startswith("~ "):
                if current_lake is None or level != 1:
                    raise CMetaParseError(
                        f"Joins must be indented at level 1 (2 spaces), inside a lake, "
                        f"at line {number}: {line}"
                    )
                current_lake.joins.append(_parse_join(content))
                current_table = None

            else:
                name, description = _parse_container(content)
                if level == 0:
                    current_lake = Lake(name=name, description=description)
                    lakes.append(current_lake)
                    current_table = None
                elif level == 1:
                    if current_lake is None:
                        raise CMetaParseError(f"Table without lake at line {number}: {line}")
                    current_table = Table(name=name, description=description)
                    current_lake.tables.append(current_table)
                else:
                    raise CMetaParseError(f"Unexpected container indent at line {number}: {line}")
        except _Malformed as e:
            raise CMetaParseError(f"{e} at line {number}: {line}") from None

    return Model(lakes=lakes)


# ------------------------------------------------------------------------------- writing


def _escape(text: str, table: Dict[str, str]) -> str:
    return "".join(table.get(ch, ch) for ch in text)


def _quote(name: str) -> str:
    return '"' + _escape(name, _QUOTED_ESCAPE) + '"'


def _description(text: Optional[str]) -> str:
    return f"[{_escape(text, _DESC_ESCAPE)}]" if text else ""


def _container_name(name: str) -> str:
    """Lake and table names are bare, spaces included, unless that would read back differently."""
    plain = (
        name != ""
        and name == name.strip()
        and not name.startswith(("*", "~"))
        and not any(ch in '[]:"\\' or (ch.isspace() and ch != " ") for ch in name)
    )
    return name if plain else _quote(name)


def _column_name(name: str) -> str:
    plain = name != "" and not any(ch.isspace() or ch in '<>[]"\\' for ch in name)
    return name if plain else _quote(name)


def _endpoint_name(name: str) -> str:
    """A table or column inside a join. Unlike in a column line, a '.' ends a bare name here."""
    plain = name != "" and not any(ch.isspace() or ch in _ENDPOINT_STOPS for ch in name)
    return name if plain else _quote(name)


def _type(data_type: str) -> str:
    """Types are written on one line with single spaces. No type is written as `unknown`, since
    leaving it out would read back as CMeta's default, `string`."""
    text = " ".join(data_type.split())
    if not text:
        return "unknown"
    depth = 0
    for ch in text:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
            if depth < 0:
                break
    if depth != 0:
        raise CMetaFormatError(f"Type {data_type!r} has unbalanced angle brackets")
    return text


def _format_join(join: Join) -> str:
    left = f"{_endpoint_name(join.from_table)}.{_endpoint_name(join.from_column)}"
    right = f"{_endpoint_name(join.to_table)}.{_endpoint_name(join.to_column)}"
    cardinality = ""
    if join.cardinality:
        if not _CARDINALITY.fullmatch(join.cardinality):
            raise CMetaFormatError(
                f"Join cardinality {join.cardinality!r} must be one token without whitespace, "
                "'<', '>', '[' or ']'"
            )
        cardinality = f"<{join.cardinality}>"
    return f"  ~ {left} -> {right}{cardinality}{_description(join.description)}"


def to_cmeta(model: Model) -> str:
    """
    Serialize Model -> CMeta text. Raises CMetaFormatError for what it cannot express
    (a type with unbalanced angle brackets, a join cardinality that isn't a single token).
    """
    out: List[str] = []
    for lake in model.lakes:
        out.append(f"{_container_name(lake.name)}{_description(lake.description)}:")
        for table in lake.tables:
            out.append(f"  {_container_name(table.name)}{_description(table.description)}:")
            for col in table.columns:
                out.append(
                    f"    * {_column_name(col.name)}<{_type(col.data_type)}>"
                    f"{_description(col.description)}"
                )
        for join in lake.joins:
            out.append(_format_join(join))
    return "\n".join(out) + "\n"
