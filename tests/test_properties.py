from pathlib import Path
from hypothesis import given, settings
from lark import Lark

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
from genui_grammar.partial import parse_partial
from genui_grammar.types import PropKind
from tests.strategies import kit_trees

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")
PARSER = Lark(compile_grammar(M), parser="earley", lexer="dynamic_complete")


def _assert_renderable(node, manifest):
    assert isinstance(node, dict), node
    type_name = node.get("type")
    assert type_name is not None
    if type_name == "__skeleton":
        return
    comp = manifest.get(type_name)
    assert comp is not None, f"unknown type {type_name}"
    valid = {p.name for p in comp.props}
    for key in node:
        if key in ("type", "__partial"):
            continue
        assert key in valid, f"prop {key} not valid for {type_name}"
    for prop in comp.props:
        if prop.kind is PropKind.CHILDREN and prop.name in node:
            for child in node[prop.name]:
                _assert_renderable(child, manifest)


@given(tree=kit_trees(M))
@settings(max_examples=300)
def test_w3_every_prefix_is_renderable(tree):
    s = serialize(tree, M)
    for i in range(len(s) + 1):
        _assert_renderable(parse_partial(s[:i], M), M)


@given(tree=kit_trees(M))
@settings(max_examples=300)
def test_seam_serialize_is_accepted_and_round_trips(tree):
    s = serialize(tree, M)
    PARSER.parse(s)                      # L1 accepts the canonical bytes
    assert parse_partial(s, M) == tree   # L2 round-trips the complete output exactly
