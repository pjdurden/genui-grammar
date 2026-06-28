"""M1: Exercise NUMBER and BOOL prop kinds through serialize + compiler + partial."""
from pathlib import Path

import pytest
from lark import Lark

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
from genui_grammar.partial import parse_partial

FIXTURE = Path(__file__).parent / "fixtures" / "scalar_kit.toml"
M = load_manifest(FIXTURE)
PARSER = Lark(compile_grammar(M), parser="earley", lexer="dynamic_complete")


@pytest.mark.parametrize("node", [
    {"type": "Gauge", "value": 42},
    {"type": "Gauge", "value": 3.5},
    {"type": "Gauge", "value": 0, "active": True},
    {"type": "Gauge", "value": 100, "active": False},
])
def test_scalar_grammar_accepts_and_round_trips(node):
    s = serialize(node, M)
    PARSER.parse(s)                     # (a) compiled grammar accepts the bytes
    assert parse_partial(s, M) == node  # (b) exact round-trip
