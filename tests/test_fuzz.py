"""Seeded random tests: whatever goes in a model comes back out, and nothing a parser is handed
can make it fail in any way other than CMetaParseError."""

import random
from typing import List, Optional

import pytest

from cmeta import Column, Join, Lake, Model, Table, parse_cmeta, to_cmeta
from cmeta.exceptions import CMetaParseError

# Everything that has a meaning in CMeta, plus the characters that tend to break line-based formats
ALPHABET = list("abcXYZ019 _-.:[]<>\\\"*~\t") + ["\n", "\r", " ", "\x0b", "\x1c", "é", "€", " "]
TYPES = ["string", "int", "bigint", "double", "list<item: string>", "map<string, list<int>>",
         "decimal(10, 2)", "timestamp[ns]", "unknown", "x y"]
CARDINALITIES: List[Optional[str]] = [None, "many:1", "1:1", "many:many"]


def text(rng: random.Random, lo: int = 1, hi: int = 12) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(rng.randint(lo, hi)))


def maybe(rng: random.Random) -> Optional[str]:
    return text(rng) if rng.random() < 0.6 else None


def random_model(rng: random.Random) -> Model:
    lakes = []
    for _ in range(rng.randint(1, 3)):
        tables = [
            Table(text(rng), maybe(rng), [
                Column(text(rng), rng.choice(TYPES), maybe(rng)) for _ in range(rng.randint(0, 4))
            ])
            for _ in range(rng.randint(0, 3))
        ]
        joins = [
            Join(text(rng), text(rng), text(rng), text(rng), rng.choice(CARDINALITIES), maybe(rng))
            for _ in range(rng.randint(0, 3))
        ]
        lakes.append(Lake(text(rng), maybe(rng), tables, joins))
    return Model(lakes)


@pytest.mark.parametrize("seed", range(400))
def test_any_model_round_trips(seed: int) -> None:
    model = random_model(random.Random(seed))
    written = to_cmeta(model)
    assert parse_cmeta(written) == model
    assert to_cmeta(parse_cmeta(written)) == written  # and writing is stable


@pytest.mark.parametrize("seed", range(400))
def test_parser_only_ever_raises_cmeta_errors(seed: int) -> None:
    rng = random.Random(10_000 + seed)
    lines = []
    for _ in range(rng.randint(1, 8)):
        indent = " " * rng.choice([0, 1, 2, 3, 4, 6])
        lines.append(indent + rng.choice(["", "* ", "~ ", "\"", "["]) + text(rng, 0, 20))
    try:
        parse_cmeta(rng.choice(["\n", "\r\n"]).join(lines))
    except CMetaParseError:
        pass
