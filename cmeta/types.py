"""Type names: from the ones data sources report to the SQL ones CMeta documents."""

import re
from typing import Optional

# Arrow-style names (what query engines report) -> SQL names. Prefix matched, so
# `timestamp[ns, tz=UTC]` and `date32[day]` are covered. Order matters: longer, more specific
# names come before the shorter ones they start with (int64 before int, timestamp before time).
_TYPE_PREFIXES = (
    ("timestamp", "timestamp"),
    ("datetime", "timestamp"),
    ("date", "date"),
    ("time", "time"),
    ("duration", "interval"),
    ("interval", "interval"),
    ("bool", "boolean"),
    ("halffloat", "float"),
    ("float16", "float"),
    ("float32", "float"),
    ("float64", "double"),
    ("double", "double"),
    ("float", "float"),
    ("real", "float"),
    ("decimal", "decimal"),
    ("numeric", "decimal"),
    ("int64", "bigint"),
    ("uint32", "bigint"),
    ("uint64", "bigint"),
    ("bigint", "bigint"),
    ("long", "bigint"),
    ("int8", "int"),
    ("int16", "int"),
    ("int32", "int"),
    ("uint8", "int"),
    ("uint16", "int"),
    ("smallint", "int"),
    ("tinyint", "int"),
    ("integer", "int"),
    ("int", "int"),
    ("large_utf8", "string"),
    ("utf8", "string"),
    ("large_string", "string"),
    ("string", "string"),
    ("varchar", "string"),
    ("char", "string"),
    ("text", "string"),
    ("uuid", "string"),
    ("large_binary", "binary"),
    ("fixed_size_binary", "binary"),
    ("binary", "binary"),
    ("large_list", "array"),
    ("fixed_size_list", "array"),
    ("list", "array"),
    ("array", "array"),
    ("map", "map"),
    ("struct", "object"),
    ("object", "object"),
    ("json", "json"),
)

# Keeps a decimal's precision (`decimal128(10, 2)` -> `decimal(10, 2)`)
_DECIMAL_PARAMS = re.compile(
    r"^(?:decimal|numeric)(?:128|256)?\s*(\(\s*\d+\s*(?:,\s*\d+\s*)?\))", re.IGNORECASE
)


def normalize_type(data_type: Optional[str]) -> str:
    """
    A SQL type name for a type as a data source reports it: `utf8` -> `string`, `int64` ->
    `bigint`, `timestamp[ns]` -> `timestamp`, `list<item: string>` -> `array`, a struct -> `object`.
    Anything not recognised keeps its name (lowercased, without brackets and backslashes). No type
    at all is `unknown`.
    """
    text = " ".join(str(data_type or "").split())
    if not text:
        return "unknown"

    params = _DECIMAL_PARAMS.match(text)
    if params:
        return "decimal" + re.sub(r"\s+", "", params.group(1)).replace(",", ", ")

    lowered = text.lower()
    for prefix, sql_type in _TYPE_PREFIXES:
        if lowered.startswith(prefix):
            return sql_type

    cleaned = re.sub(r"[<>\[\]\\]", "", lowered).strip()
    return cleaned or "unknown"
