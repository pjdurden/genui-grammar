from pathlib import Path
import pytest

pytest.importorskip("llguidance")
pytest.importorskip("tiktoken")

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.canonical import serialize
from genui_grammar.engine import build_matcher, lltokenizer_from_tiktoken

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")
TOK = lltokenizer_from_tiktoken("gpt2")  # downloads gpt2 vocab on first use


def _accepts_all(node) -> bool:
    matcher = build_matcher(M, TOK)  # fresh matcher per check (stateful)
    toks = TOK.tokenize_str(serialize(node, M))
    return matcher.validate_tokens(toks) == len(toks)


def _accepts_prefix_of(raw: str):
    matcher = build_matcher(M, TOK)
    toks = TOK.tokenize_str(raw)
    return matcher.validate_tokens(toks), len(toks)


def test_valid_trees_fully_masked_through():
    assert _accepts_all({"type": "Button", "label": "Buy", "variant": "primary"})
    assert _accepts_all({"type": "Text", "value": "hello"})
    assert _accepts_all({"type": "Card", "children": [{"type": "Text", "value": "x"}]})


def test_foreign_prop_rejected_partway():
    # 'value' belongs to Text, not Button: the engine masks it out mid-sequence.
    # The required prop 'label' is satisfied first so the foreign prop is the sole rejection reason.
    accepted, total = _accepts_prefix_of('{"type":"Button","label":"x","value":"y"}')
    assert accepted < total


def test_unknown_component_rejected_partway():
    accepted, total = _accepts_prefix_of('{"type":"Slider","value":1}')
    assert accepted < total


def test_escaping_seam_accepted_in_engine():
    kit = loads_manifest(
        'max_depth = 1\n'
        '[components.Tag]\n'
        'props.kind = { type = "enum", values = ["a\\"b", "c\\\\d", "plain"] }\n'
    )
    for value in ['a"b', 'c\\d', 'plain']:
        node = {"type": "Tag", "kind": value}
        matcher = build_matcher(kit, TOK)
        toks = TOK.tokenize_str(serialize(node, kit))
        assert matcher.validate_tokens(toks) == len(toks), value
