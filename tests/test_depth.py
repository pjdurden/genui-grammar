from pathlib import Path
import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")  # max_depth = 3


def _parser(m=M):
    return Lark(compile_grammar(m), parser="earley", lexer="dynamic_complete")


def _chain(n_edges: int):
    """Card nested with n_edges children edges, innermost holds a Text leaf."""
    node = {"type": "Text", "value": "leaf"}
    for _ in range(n_edges):
        node = {"type": "Card", "children": [node]}
    return node


def test_accepts_up_to_max_depth():
    p = _parser()
    p.parse(serialize(_chain(3), M))  # exactly max_depth edges


def test_rejects_beyond_max_depth():
    p = _parser()
    with pytest.raises(LarkError):
        p.parse(serialize(_chain(4), M))  # one edge too deep


def test_rule_count_is_linear_in_components():
    # leveled grammar: (max_depth+1) * (1 group rule + N component rules) + 2 terminals + start
    grammar = compile_grammar(M)
    rule_lines = [ln for ln in grammar.splitlines() if ln and not ln.startswith(("STRING:", "NUMBER:"))]
    expected = 1 + (M.max_depth + 1) * (1 + len(M.components))  # start + leveled groups/components
    assert len(rule_lines) == expected


def test_compactness_scales_linearly_when_doubling_components():
    base = loads_manifest('max_depth = 1\n[components.A]\nprops.x = { type = "string" }\n')
    more = loads_manifest(
        'max_depth = 1\n'
        '[components.A]\nprops.x = { type = "string" }\n'
        '[components.B]\nprops.x = { type = "string" }\n'
    )
    n_base = len([ln for ln in compile_grammar(base).splitlines() if ln])
    n_more = len([ln for ln in compile_grammar(more).splitlines() if ln])
    # adding one component adds (max_depth+1) component rules, a small constant — not multiplicative
    assert n_more - n_base == (base.max_depth + 1)
