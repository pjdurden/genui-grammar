from pathlib import Path
import pytest

pytest.importorskip("llguidance")
pytest.importorskip("tiktoken")

from genui_grammar.manifest import load_manifest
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
    accepted, total = _accepts_prefix_of('{"type":"Button","value":"x"}')
    assert accepted < total


def test_unknown_component_rejected_partway():
    accepted, total = _accepts_prefix_of('{"type":"Slider","value":1}')
    assert accepted < total
