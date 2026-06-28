from pathlib import Path
import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.manifest import load_manifest, loads_manifest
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


# I1: enum values with special characters must round-trip through
# compile_grammar + serialize without raising. This test exposed that the old
# manually-quoted f-strings in _component_rule/_prop_segment disagreed with
# canonical.serialize (which uses json.dumps). After the fix both use json.dumps.
def test_enum_values_with_special_chars():
    # TOML literal strings (single-quoted) pass all characters through verbatim --
    # no escape processing. So 'a"b' yields a"b and 'c\d' yields c\d (one backslash).
    # In the Python triple-quoted string, '\\' is one backslash character, so the
    # TOML text will contain 'c\d' (which TOML reads as c\d).
    toml = """
max_depth = 1
[components.Tricky]
props.kind = { type = "enum", values = ['a"b', 'c\\d', 'plain'] }
"""
    # After tomllib.loads: enum values are exactly:
    #   'a"b'  - one double-quote
    #   'c\\d' - one backslash (Python repr; actual chars c, \, d)
    #   'plain'
    M2 = loads_manifest(toml)
    parser = Lark(compile_grammar(M2), parser="earley", lexer="dynamic_complete")
    # Use the same actual strings (Python repr: one " and one \)
    for val in ('a"b', 'c\\d', 'plain'):
        node = {"type": "Tricky", "kind": val}
        # Must not raise -- serialize uses json.dumps, compiler must agree
        parser.parse(serialize(node, M2))
