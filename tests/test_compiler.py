from pathlib import Path
import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")


def _parser():
    return Lark(compile_grammar(M), parser="earley", lexer="dynamic_complete")


def test_accepts_valid_trees():
    p = _parser()
    for node in [
        {"type": "Text", "value": "hi"},
        {"type": "Button", "label": "Buy"},
        {"type": "Button", "label": "Buy", "variant": "ghost", "onClick": "go"},
        {"type": "Card", "children": [{"type": "Text", "value": "x"}], "title": "T"},
        {"type": "Card", "children": []},
    ]:
        p.parse(serialize(node, M))  # must not raise


def test_rejects_unknown_component():
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Slider","value":1}')


def test_rejects_foreign_prop():
    # 'value' belongs to Text, not Button
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button","value":"x"}')


def test_rejects_bad_enum_value():
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button","label":"Buy","variant":"huge"}')


def test_rejects_missing_required_prop():
    # Button requires label
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button"}')


def test_accepts_recursive_nesting():
    nested = {"type": "Card", "children": [
        {"type": "Card", "children": [{"type": "Text", "value": "deep"}]}
    ]}
    _parser().parse(serialize(nested, M))
