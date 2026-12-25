"""Enum values outside ASCII: accepted raw (what serialize writes) and as \\u escapes."""
import json

import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
from genui_grammar.manifest import loads_manifest

VALUES = ["\u00e9", "\u65e5\u672c", "\U0001f600", "caf\u00e9 \"x\" \\ /", "\u2028", "\x7f", "plain"]
KIT = loads_manifest(
    "max_depth = 1\n[components.Tag]\n"
    f"props.kind = {{ type = \"enum\", values = {json.dumps(VALUES).replace(chr(0x7f), chr(92) + 'u007f')} }}\n"
    .replace("\\ud83d\\ude00", "\\U0001f600")  # TOML has no surrogate escapes
)
PARSER = Lark(compile_grammar(KIT), parser="earley", lexer="dynamic_complete")


def _tag(literal):
    return "{\"type\":\"Tag\",\"kind\":" + literal + "}"


def _engine_accepts(text):
    llg = pytest.importorskip("llguidance")
    from genui_grammar.engine import build_matcher

    tok = llg.LLTokenizer("byte")
    matcher = build_matcher(KIT, tok)
    ok = matcher.consume_tokens(tok.tokenize_bytes(text.encode("utf-8")))
    return bool(ok) and not matcher.is_error() and matcher.is_accepting()


def test_manifest_holds_the_values():
    assert list(KIT.get("Tag").props[0].values) == VALUES


@pytest.mark.parametrize("value", VALUES, ids=ascii)
def test_raw_and_serialized_value_is_accepted(value):
    text = serialize({"type": "Tag", "kind": value}, KIT)
    assert text == _tag(json.dumps(value, ensure_ascii=False))
    PARSER.parse(text)
    assert _engine_accepts(text)


@pytest.mark.parametrize("value", VALUES, ids=ascii)
def test_escaped_value_is_accepted(value):
    text = _tag(json.dumps(value))
    PARSER.parse(text)
    assert _engine_accepts(text)


@pytest.mark.parametrize("literal", [
    '"e"', '"\u00e8"', r'"\u00e8"', r'"\ud83d"', r'"\ude00"', r'"\ud83d\ude01"', '"\U0001f601"',
])
def test_other_values_are_still_rejected(literal):
    with pytest.raises(LarkError):
        PARSER.parse(_tag(literal))
    assert not _engine_accepts(_tag(literal))
