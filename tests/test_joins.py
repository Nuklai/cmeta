import pytest

from cmeta import (
    Column,
    Join,
    Lake,
    Model,
    Table,
    compact_json_to_model,
    extended_json_to_model,
    model_to_compact_json,
    model_to_extended_json,
    model_to_join_rows,
    parse_cmeta,
    to_cmeta,
)
from cmeta.exceptions import CMetaFormatError, CMetaParseError

TEXT = """Shop[The shop]:
  Orders[Customer orders]:
    * order_id<string>
    * customer_id<string>
  Customers:
    * customer_id<string>
  ~ Orders.customer_id -> Customers.customer_id<many:1>
  ~ "Support Tickets".customer_id -> Customers.customer_id<many:1>[unconfirmed: 60% of values match]
Other:
  Widgets:
    * widget_id<string>
"""


def model() -> Model:
    return parse_cmeta(TEXT)


def test_joins_are_read() -> None:
    joins = model().lakes[0].joins
    assert joins == [
        Join("Orders", "customer_id", "Customers", "customer_id", "many:1", None),
        Join("Support Tickets", "customer_id", "Customers", "customer_id", "many:1",
             "unconfirmed: 60% of values match"),
    ]
    assert model().lakes[1].joins == []


def test_text_with_joins_is_written_back_unchanged() -> None:
    assert to_cmeta(model()) == TEXT


def test_joins_come_after_the_tables_of_their_lake() -> None:
    lines = to_cmeta(model()).splitlines()
    assert lines.index("  Customers:") < lines.index("  ~ Orders.customer_id -> Customers.customer_id<many:1>")
    assert lines.index("Other:") > max(i for i, ln in enumerate(lines) if ln.startswith("  ~"))


def test_a_join_may_come_before_the_tables() -> None:
    parsed = parse_cmeta("L:\n  ~ a.x -> b.y\n  a:\n    * x<int>\n  b:\n    * y<int>\n")
    assert parsed.lakes[0].joins == [Join("a", "x", "b", "y")]
    assert [t.name for t in parsed.lakes[0].tables] == ["a", "b"]


@pytest.mark.parametrize(
    "join",
    [
        Join("Orders", "customer_id", "Customers", "customer_id"),
        Join("Orders", "customer_id", "Customers", "customer_id", "1:1", "one invoice per order"),
        Join("Support Tickets", "customer id", "Customers", "customer_id", "many:1"),
        Join("Orders", "car.model", "Cars", "model", None, "column with a dot"),
        Join("we]ird", "co<l>", 'q"t', "back\\slash", "many:many", "line\nbreak \\ ] [ < >"),
        Join("", "", "", ""),
        Join("a->b", "c -> d", "e", "f"),
    ],
)
def test_joins_round_trip(join: Join) -> None:
    original = Model([Lake("L", None, [], [join])])
    assert parse_cmeta(to_cmeta(original)) == original


def test_names_are_quoted_in_joins_when_they_hold_dots_or_spaces() -> None:
    text = to_cmeta(Model([Lake("L", None, [], [Join("Support Tickets", "car.model", "C", "id")])]))
    assert '  ~ "Support Tickets"."car.model" -> C.id\n' in text


def test_joins_stay_with_their_own_lake() -> None:
    parsed = parse_cmeta("A:\n  ~ t.x -> u.y\nB:\n  ~ v.x -> w.y\n")
    assert [j.from_table for j in parsed.lakes[0].joins] == ["t"]
    assert [j.from_table for j in parsed.lakes[1].joins] == ["v"]


BAD_JOINS = [
    ("L:\n  ~ a.x b.y\n", "Expected ' -> '"),
    ("L:\n  ~ a.x->b.y\n", "Expected ' -> '"),
    ("L:\n  ~ a.x -> b\n", "Expected 'table.column'"),
    ("L:\n  ~ a -> b.y\n", "Expected 'table.column'"),
    ("L:\n  ~ a.car.model -> b.y\n", "quote names that contain '.'"),
    ("L:\n  ~ a.x -> b.y<>\n", "Invalid join cardinality"),
    ("L:\n  ~ a.x -> b.y<many 1>\n", "Invalid join cardinality"),
    ("L:\n  ~ a.x -> b.y<many:1\n", "Invalid join cardinality"),
    ("L:\n  ~ a.x -> b.y[never closed\n", "Unterminated description"),
    ("L:\n  ~ a.x -> b.y junk\n", "Unexpected text"),
    ("L:\n    ~ a.x -> b.y\n", "Joins must be indented at level 1"),
    ("~ a.x -> b.y\n", "Joins must be indented"),
]


@pytest.mark.parametrize(("text", "reason"), BAD_JOINS)
def test_malformed_joins_are_rejected(text: str, reason: str) -> None:
    with pytest.raises(CMetaParseError, match=reason):
        parse_cmeta(text)


def test_a_column_cannot_follow_a_join() -> None:
    with pytest.raises(CMetaParseError, match="Column without table"):
        parse_cmeta("L:\n  T:\n    * a<int>\n  ~ a.x -> b.y\n    * b<int>\n")


@pytest.mark.parametrize("cardinality", ["many 1", "a<b", "x>", "[x]", "a\nb"])
def test_cardinality_must_be_one_plain_token(cardinality: str) -> None:
    with pytest.raises(CMetaFormatError):
        to_cmeta(Model([Lake("L", None, [], [Join("a", "x", "b", "y", cardinality)])]))


# ------------------------------------------------------------------ JSON


def test_compact_json_carries_joins_only_when_there_are_some() -> None:
    compact = model_to_compact_json(model())
    assert compact[0]["joins"][1] == {
        "fromTable": "Support Tickets",
        "fromColumn": "customer_id",
        "toTable": "Customers",
        "toColumn": "customer_id",
        "cardinality": "many:1",
        "description": "unconfirmed: 60% of values match",
    }
    assert "joins" not in compact[1]
    assert compact_json_to_model(compact) == model()


def test_compact_json_without_joins_is_unchanged() -> None:
    plain = Model([Lake("L", "d", [Table("T", "t", [Column("c", "int", "x")])])])
    assert model_to_compact_json(plain) == [{
        "name": "L", "description": "d",
        "tables": [{"name": "T", "description": "t",
                    "columns": [{"name": "c", "type": "int", "description": "x"}]}],
    }]
    assert compact_json_to_model(model_to_compact_json(plain)) == plain


def test_extended_json_takes_joins_as_separate_rows() -> None:
    original = model()
    rows = model_to_extended_json(original)
    assert all("fromTable" not in row for row in rows)  # column rows keep their shape
    join_rows = model_to_join_rows(original)
    assert join_rows[0]["sourceName"] == "Shop"
    assert extended_json_to_model(rows, join_rows).lakes[0].joins == original.lakes[0].joins
    assert extended_json_to_model(rows).lakes[0].joins == []


def test_join_rows_for_a_lake_without_columns_create_the_lake() -> None:
    rebuilt = extended_json_to_model([], [{
        "sourceName": "Empty", "fromTable": "a", "fromColumn": "x", "toTable": "b", "toColumn": "y",
    }])
    assert rebuilt.lakes[0].name == "Empty"
    assert rebuilt.lakes[0].joins == [Join("a", "x", "b", "y")]
