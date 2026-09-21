from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Column:
    name: str  # supports dot notation e.g. car.engine.hp
    data_type: str  # e.g. string, int, boolean, date, timestamp, decimal, float, double
    description: Optional[str] = None


@dataclass
class Table:
    name: str
    description: Optional[str] = None
    columns: List[Column] = field(default_factory=list)


@dataclass
class Join:
    """How two tables of a lake can be joined: a column of one holds values of a column of the
    other. `from_*` is conventionally the referencing ("many") side and `to_*` the referenced
    ("one") side. `cardinality` is a short token such as ``many:1``, ``1:1`` or ``many:many``;
    `description` is free text (e.g. how reliable the join is)."""

    from_table: str
    from_column: str
    to_table: str
    to_column: str
    cardinality: Optional[str] = None
    description: Optional[str] = None


@dataclass
class Lake:
    name: str
    description: Optional[str] = None
    tables: List[Table] = field(default_factory=list)
    joins: List[Join] = field(default_factory=list)


@dataclass
class Model:
    lakes: List[Lake] = field(default_factory=list)
