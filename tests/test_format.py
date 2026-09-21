import pytest

from cmeta import Column, Lake, Model, Table, parse_cmeta, to_cmeta
from cmeta.exceptions import CMetaFormatError, CMetaParseError

# Valid CMeta v1 (as written by cmeta 0.1.0)
V1_TEXT = """Webshop[Contains all webshop data]:
  users[Contains all registered users]:
    * user_id<int>[Unique ID of the user]
    * name<string>[Full name of the user]
    * car.engine.hp<int>[Nested property]
  orders[Customer orders with \\] and \\< and \\> in them]:
    * id<int>[Order id]
    * total<double>
"""


def one(
    name: str = "c",
    dtype: str = "string",
    description: str | None = None,
    table: str = "T",
    lake: str = "L",
    table_description: str | None = None,
    lake_description: str | None = None,
) -> Model:
    column = Column(name, dtype, description)
    return Model([Lake(lake, lake_description, [Table(table, table_description, [column])])])


def roundtrip(model: Model) -> Model:
    return parse_cmeta(to_cmeta(model))


# ------------------------------------------------------------------ compatibility with v1


def test_v1_text_is_written_back_unchanged() -> None:
    assert to_cmeta(parse_cmeta(V1_TEXT)) == V1_TEXT


def test_v1_text_reads_the_same() -> None:
    model = parse_cmeta(V1_TEXT)
    lake = model.lakes[0]
    assert (lake.name, lake.description) == ("Webshop", "Contains all webshop data")
    assert [t.name for t in lake.tables] == ["users", "orders"]
    assert lake.tables[1].description == "Customer orders with ] and < and > in them"
    assert [c.name for c in lake.tables[0].columns] == ["user_id", "name", "car.engine.hp"]
    assert lake.tables[1].columns[1].description is None
    assert lake.joins == []


def test_names_with_spaces_stay_unquoted_for_lakes_and_tables() -> None:
    text = to_cmeta(one(lake="Demo Shop", table="Order Details"))
    assert text.startswith("Demo Shop:\n  Order Details:\n")


def test_omitted_type_still_reads_as_string() -> None:
    assert parse_cmeta("L:\n  T:\n    * c\n").lakes[0].tables[0].columns[0].data_type == "string"


# ------------------------------------------------------------------ descriptions

DESCRIPTIONS = [
    "line one\nline two",
    "windows\r\nline breaks",
    "old mac\rbreak",
    "path C:\\temp\\file",
    "ends with a backslash\\",
    "regex [a-z\\]+ and literal backslash-n: \\n",
    "\\\\ two backslashes \\] escaped-looking bracket",
    "a ] b < c > d [ e",
    "unicode line separators: \u2028 \u2029 \x0b \x0c \x1c \x85",
    "tab\tinside",
    "  padded  ",
    "ratio: 3:1 (approx) — €",
    "x" * 5000,
]


@pytest.mark.parametrize("description", DESCRIPTIONS)
def test_descriptions_round_trip(description: str) -> None:
    model = one(description=description, table_description=description, lake_description=description)
    assert roundtrip(model) == model


def test_backslashes_and_newlines_are_escaped_in_the_text() -> None:
    text = to_cmeta(one(description="C:\\temp\nnext"))
    assert "[C:\\\\temp\\nnext]" in text
    assert len(text.splitlines()) == 3  # lake, table, column: no line was split


def test_unknown_escape_is_kept_as_written() -> None:
    column = parse_cmeta("L:\n  T:\n    * c<string>[\\d+ and \\q]\n").lakes[0].tables[0].columns[0]
    assert column.description == "\\d+ and \\q"


def test_empty_brackets_read_as_empty_description() -> None:
    assert parse_cmeta("L:\n  T:\n    * c<string>[]\n").lakes[0].tables[0].columns[0].description == ""


def test_empty_description_is_left_out_and_reads_back_as_none() -> None:
    model = one(description="")
    assert "[" not in to_cmeta(model)
    assert roundtrip(model).lakes[0].tables[0].columns[0].description is None


# ------------------------------------------------------------------ names

COLUMN_NAMES = [
    "Order Date",
    "price[eur]",
    "a<b",
    "a>b",
    'say "hi"',
    "back\\slash",
    "tab\there",
    " padded ",
    "",
    "*",
    "~",
    "line\nbreak",
    "\u00a0",
    "car.engine.hp",
    "user_id",
    "prijs_€",
]

CONTAINER_NAMES = [
    "Demo Shop",
    "sales:2024",
    "sales[2024]",
    "]x",
    'q"uote',
    "",
    "* star",
    "~ tilde",
    " padded",
    "a\nb",
    "tab\tname",
    "back\\slash",
    "Bestellingen — 2024",
]


@pytest.mark.parametrize("name", COLUMN_NAMES)
def test_column_names_round_trip(name: str) -> None:
    assert roundtrip(one(name=name)) == one(name=name)


@pytest.mark.parametrize("name", CONTAINER_NAMES)
def test_lake_and_table_names_round_trip(name: str) -> None:
    model = one(lake=name, table=name, lake_description="d", table_description="d")
    assert roundtrip(model) == model


def test_names_are_quoted_only_when_needed() -> None:
    text = to_cmeta(Model([Lake("Demo Shop", None, [Table("Order Details", None, [
        Column("Order Date", "timestamp"),
        Column("order_id", "string"),
        Column("car.engine.hp", "int"),
        Column("weird[1]", "string"),
    ])])]))
    assert '    * "Order Date"<timestamp>\n' in text
    assert "    * order_id<string>\n" in text
    assert "    * car.engine.hp<int>\n" in text
    assert '    * "weird[1]"<string>\n' in text
    assert text.startswith("Demo Shop:\n  Order Details:\n")


def test_quoted_names_use_sql_style_double_quotes() -> None:
    assert '  "sales[2024]":\n' in to_cmeta(one(table="sales[2024]"))
    assert '  "say ""hi"":' not in to_cmeta(one(table='say "hi"'))
    assert '  "say \\"hi\\"":\n' in to_cmeta(one(table='say "hi"'))


# ------------------------------------------------------------------ types

NESTED_TYPES = ["list<item: string>", "map<string, list<int>>", "struct<a: int, b: struct<c: string>>",
                "decimal(10, 2)", "timestamp[ns, tz=UTC]", "array<int>"]


@pytest.mark.parametrize("data_type", NESTED_TYPES)
def test_nested_types_round_trip(data_type: str) -> None:
    assert roundtrip(one(dtype=data_type)) == one(dtype=data_type)


def test_no_type_is_written_as_unknown_not_silently_string() -> None:
    assert "    * c<unknown>\n" in to_cmeta(one(dtype=""))
    assert roundtrip(one(dtype="")).lakes[0].tables[0].columns[0].data_type == "unknown"


def test_type_whitespace_is_normalised() -> None:
    assert "<decimal(10, 2)>" in to_cmeta(one(dtype="  decimal(10,   2)\n"))


@pytest.mark.parametrize("data_type", ["a<b", "a>b", "list<item: string", "x>y<z"])
def test_types_that_cannot_be_written_are_refused(data_type: str) -> None:
    with pytest.raises(CMetaFormatError):
        to_cmeta(one(dtype=data_type))


# ------------------------------------------------------------------ errors

BAD_TEXTS = [
    ("  T[d]:\n", "Table without lake"),
    ("L:\n    * c<string>\n", "Column without table"),
    ("L:\n  T:\n  * c<string>\n", "Columns must be indented at level 2"),
    ("L:\n  T:\n    * c<string>[never closed\n", "Unterminated description"),
    ("L:\n  T:\n    * c<string\n", "Unterminated type"),
    ("L:\n  T:\n    * c<>\n", "Empty type"),
    ('L:\n  T:\n    * "never closed<string>\n', "Unterminated quoted name"),
    ("L:\n  T:\n    * c<string> trailing\n", "Unexpected text"),
    ("L:\n  T:\n    *  c\n", "Expected a name"),
    ("L\n", "Expected ':'"),
    ("L:\n  T:x\n", "Expected ':'"),
    ("sales:2024:\n", "Invalid name"),
    ("      a:\n", "Unexpected container indent"),
    ("~ a.b -> c.d\n", "Joins must be indented"),
]


@pytest.mark.parametrize(("text", "reason"), BAD_TEXTS)
def test_bad_text_is_rejected_with_a_reason(text: str, reason: str) -> None:
    with pytest.raises(CMetaParseError, match=reason):
        parse_cmeta(text)


def test_errors_name_the_real_line_number_even_after_blank_lines() -> None:
    with pytest.raises(CMetaParseError, match="at line 5"):
        parse_cmeta("L:\n\n  T:\n\n    * c<string\n")


def test_empty_model_and_text() -> None:
    assert to_cmeta(Model()) == "\n"
    assert parse_cmeta("") == Model()
    assert parse_cmeta("\n  \n") == Model()


def test_lake_without_tables_and_table_without_columns() -> None:
    model = Model([Lake("A", "d", []), Lake("B", None, [Table("T", "t", [])])])
    assert roundtrip(model) == model


def test_crlf_text_parses() -> None:
    assert parse_cmeta(V1_TEXT.replace("\n", "\r\n")) == parse_cmeta(V1_TEXT)
