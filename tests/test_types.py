import pytest

from cmeta import normalize_type

CASES = {
    "utf8": "string", "large_utf8": "string", "string": "string", "VARCHAR": "string",
    "int64": "bigint", "int32": "int", "int8": "int", "uint64": "bigint", "uint16": "int",
    "float64": "double", "float32": "float", "double": "double", "bool": "boolean",
    "boolean": "boolean", "date32[day]": "date", "date64": "date", "time64[us]": "time",
    "timestamp[ns, tz=UTC]": "timestamp", "timestamp[us]": "timestamp", "duration[ms]": "interval",
    "interval": "interval", "decimal128(10, 2)": "decimal(10, 2)", "decimal(18,4)": "decimal(18, 4)",
    "decimal": "decimal", "list<item: string>": "array", "large_list<item: int64>": "array",
    "struct<a: int64, b: string>": "object", "map<string, int64>": "map", "object": "object",
    "json": "json", "binary": "binary", "integer": "int", "bigint": "bigint",
    "weird<type>": "weirdtype", "": "unknown", "   ": "unknown", "<>": "unknown",
}


@pytest.mark.parametrize(("source", "expected"), CASES.items())
def test_normalize_type(source: str, expected: str) -> None:
    assert normalize_type(source) == expected


def test_none_is_unknown() -> None:
    assert normalize_type(None) == "unknown"


def test_prefixes_do_not_swallow_longer_names() -> None:
    assert normalize_type("interval") == "interval"  # not int
    assert normalize_type("timestamp") == "timestamp"  # not time
    assert normalize_type("int64") == "bigint"  # not int


@pytest.mark.parametrize("source", [*CASES, "a<b>c", "x[y]", "p\\q"])
def test_result_can_always_be_written_in_cmeta(source: str) -> None:
    assert not set("<>[]\\") & set(normalize_type(source).replace("(", "").replace(")", ""))
