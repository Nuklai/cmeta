from typing import Any, Dict, List, Optional, Tuple

from .models import Column, Join, Lake, Model, Table


def _join_to_dict(join: Join) -> Dict[str, Any]:
    return {
        "fromTable": join.from_table,
        "fromColumn": join.from_column,
        "toTable": join.to_table,
        "toColumn": join.to_column,
        "cardinality": join.cardinality,
        "description": join.description,
    }


def _dict_to_join(data: Dict[str, Any]) -> Join:
    return Join(
        from_table=data["fromTable"],
        from_column=data["fromColumn"],
        to_table=data["toTable"],
        to_column=data["toColumn"],
        cardinality=data.get("cardinality"),
        description=data.get("description"),
    )


# Compact JSON: [{"name","description","tables":[{"name","description","columns":[{"name","type","description"}]}]}]
# A lake that has joins also gets "joins": [{"fromTable","fromColumn","toTable","toColumn","cardinality","description"}]
def model_to_compact_json(model: Model) -> List[Dict[str, Any]]:
    lakes: List[Dict[str, Any]] = []
    for lake in model.lakes:
        entry: Dict[str, Any] = {
            "name": lake.name,
            "description": lake.description,
            "tables": [
                {
                    "name": t.name,
                    "description": t.description,
                    "columns": [
                        {"name": c.name, "type": c.data_type, "description": c.description}
                        for c in t.columns
                    ],
                }
                for t in lake.tables
            ],
        }
        if lake.joins:
            entry["joins"] = [_join_to_dict(j) for j in lake.joins]
        lakes.append(entry)
    return lakes


def compact_json_to_model(data: List[Dict[str, Any]]) -> Model:
    lakes: List[Lake] = []
    for lake in data:
        tables: List[Table] = []
        for t in lake.get("tables", []):
            cols = [
                Column(
                    name=c["name"],
                    data_type=c.get("type", "string"),
                    description=c.get("description"),
                )
                for c in t.get("columns", [])
            ]
            tables.append(Table(name=t["name"], description=t.get("description"), columns=cols))
        joins = [_dict_to_join(j) for j in lake.get("joins", [])]
        lakes.append(
            Lake(name=lake["name"], description=lake.get("description"), tables=tables, joins=joins)
        )
    return Model(lakes=lakes)


# Extended JSON: flat rows per column, verbose keys
def model_to_extended_json(model: Model) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for lake in model.lakes:
        for table in lake.tables:
            for col in table.columns:
                rows.append(
                    {
                        "columnName": col.name,
                        "columnDescription": col.description,
                        "dataType": col.data_type,
                        "sourceDescription": lake.description,
                        "sourceName": lake.name,
                        "tableDescription": table.description,
                        "tableName": table.name,
                    }
                )
    return rows


# Joins don't fit the one-row-per-column shape above, so they get rows of their own
def model_to_join_rows(model: Model) -> List[Dict[str, Any]]:
    return [
        {"sourceName": lake.name, **_join_to_dict(join)}
        for lake in model.lakes
        for join in lake.joins
    ]


def extended_json_to_model(
    rows: List[Dict[str, Any]], join_rows: Optional[List[Dict[str, Any]]] = None
) -> Model:
    # Reconstruct grouped structure from flat rows
    by_lake: Dict[str, Lake] = {}
    by_table: Dict[Tuple[str, str], Table] = {}
    for row in rows:
        lake_name = row["sourceName"]
        lake = by_lake.get(lake_name)
        if not lake:
            lake = Lake(name=lake_name, description=row.get("sourceDescription"), tables=[])
            by_lake[lake_name] = lake

        # table
        table_name = row["tableName"]
        table = by_table.get((lake_name, table_name))
        if not table:
            table = Table(name=table_name, description=row.get("tableDescription"), columns=[])
            by_table[(lake_name, table_name)] = table
            lake.tables.append(table)

        # column
        col = Column(
            name=row["columnName"],
            data_type=row.get("dataType", "string"),
            description=row.get("columnDescription"),
        )
        table.columns.append(col)

    for join_row in join_rows or []:
        lake_name = join_row["sourceName"]
        lake = by_lake.get(lake_name)
        if not lake:
            lake = Lake(name=lake_name, description=None, tables=[])
            by_lake[lake_name] = lake
        lake.joins.append(_dict_to_join(join_row))

    return Model(lakes=list(by_lake.values()))
