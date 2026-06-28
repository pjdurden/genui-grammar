from pathlib import Path
from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")


def test_serialize_button_minimal():
    assert serialize({"type": "Button", "label": "Buy"}, M) == '{"type":"Button","label":"Buy"}'


def test_serialize_button_full_uses_canonical_order():
    node = {"type": "Button", "onClick": "buy", "variant": "primary", "label": "Buy"}
    # canonical order: type, label (req), variant (opt), onClick (opt)
    assert serialize(node, M) == '{"type":"Button","label":"Buy","variant":"primary","onClick":"buy"}'


def test_serialize_nested_card():
    node = {"type": "Card", "children": [{"type": "Text", "value": "hi"}], "title": "T"}
    assert serialize(node, M) == '{"type":"Card","children":[{"type":"Text","value":"hi"}],"title":"T"}'


def test_serialize_escapes_strings():
    assert serialize({"type": "Text", "value": 'a"b'}, M) == '{"type":"Text","value":"a\\"b"}'


def test_omitted_optional_props_absent():
    assert serialize({"type": "Card", "children": []}, M) == '{"type":"Card","children":[]}'
