"""The STRING and NUMBER terminals must match JSON exactly (RFC 8259).

Too loose and the grammar emits text json.loads refuses; too strict and it
refuses valid JSON.
"""
import json
import math
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.lark import from_lark
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
from genui_grammar.manifest import load_manifest

FIX = Path(__file__).parent / "fixtures"


def _parser(name):
    grammar = compile_grammar(load_manifest(FIX / name))
    return Lark(grammar, parser="earley", lexer="dynamic_complete")


SAMPLE = _parser("sample_kit.toml")
SCALAR = _parser("scalar_kit.toml")


def _text(raw):
    return "{\"type\":\"Text\",\"value\":\"" + raw + "\"}"


def _gauge(raw):
    return "{\"type\":\"Gauge\",\"value\":" + raw + "}"


BAD_STRINGS = [
    "a\nb", "a\tb", "\x00", "\x1f",        # raw control characters
    r"\x41", r"\a", r"\u12", r"\u12G4", "\\\n",  # escapes JSON does not have
]
GOOD_STRINGS = [
    "", " ", "\x7f", "\u00e9", "\u2028", "\U0001f600",
    r"\"\\\/\b\f\n\r\t", r"\u0041", r"\uD83D\uDE00", "/",
]
BAD_NUMBERS = ["007", "-01", "00", "1.", ".5", "+1", "1e", "1e+", "-", "\u0661"]
GOOD_NUMBERS = ["0", "-0", "10", "0.50", "-1.5", "1e3", "1E+3", "2.5e-07", "0e0"]


@pytest.mark.parametrize("raw", BAD_STRINGS)
def test_rejects_invalid_json_string(raw):
    text = _text(raw)
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)
    with pytest.raises(LarkError):
        SAMPLE.parse(text)


@pytest.mark.parametrize("raw", GOOD_STRINGS)
def test_accepts_valid_json_string(raw):
    json.loads(_text(raw))
    SAMPLE.parse(_text(raw))


@pytest.mark.parametrize("raw", BAD_NUMBERS)
def test_rejects_invalid_json_number(raw):
    text = _gauge(raw)
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)
    with pytest.raises(LarkError):
        SCALAR.parse(text)


@pytest.mark.parametrize("raw", GOOD_NUMBERS)
def test_accepts_valid_json_number(raw):
    json.loads(_gauge(raw))
    SCALAR.parse(_gauge(raw))


@given(text=st.one_of(from_lark(SAMPLE), from_lark(SCALAR)))
@settings(max_examples=300, deadline=None)
def test_whatever_the_grammar_generates_is_json(text):
    json.loads(text)


@given(value=st.text(max_size=8))
@settings(deadline=None)
def test_any_serialized_string_is_accepted(value):
    m = load_manifest(FIX / "sample_kit.toml")
    SAMPLE.parse(serialize({"type": "Text", "value": value}, m))


@given(value=st.one_of(st.integers(), st.floats(allow_nan=False, allow_infinity=False)))
@settings(deadline=None)
def test_any_serialized_number_is_accepted(value):
    m = load_manifest(FIX / "scalar_kit.toml")
    text = serialize({"type": "Gauge", "value": value}, m)
    SCALAR.parse(text)
    assert math.isclose(json.loads(text)["value"], value)


def _engine_accepts(kit, text):
    llg = pytest.importorskip("llguidance")
    from genui_grammar.engine import build_matcher

    tok = llg.LLTokenizer("byte")
    matcher = build_matcher(load_manifest(FIX / kit), tok)
    ok = matcher.consume_tokens(tok.tokenize_bytes(text.encode("utf-8")))
    return bool(ok) and not matcher.is_error() and matcher.is_accepting()


@pytest.mark.parametrize("kit,wrap,good,bad", [
    ("sample_kit.toml", _text, GOOD_STRINGS, BAD_STRINGS),
    ("scalar_kit.toml", _gauge, GOOD_NUMBERS, BAD_NUMBERS),
])
def test_engine_agrees_with_json(kit, wrap, good, bad):
    pytest.importorskip("llguidance")
    assert [r for r in good if not _engine_accepts(kit, wrap(r))] == []
    assert [r for r in bad if _engine_accepts(kit, wrap(r))] == []
