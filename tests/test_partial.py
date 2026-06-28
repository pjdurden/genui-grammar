from pathlib import Path
from genui_grammar.manifest import load_manifest
from genui_grammar.partial import parse_partial

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")


def test_empty_prefix_is_skeleton():
    assert parse_partial("", M) == {"type": "__skeleton"}


def test_complete_node_is_unchanged():
    assert parse_partial('{"type":"Button","label":"Buy"}', M) == {"type": "Button", "label": "Buy"}


def test_node_missing_required_prop_is_partial():
    assert parse_partial('{"type":"Button"', M) == {"type": "Button", "__partial": True}


def test_cut_mid_value_drops_partial_token_and_flags_partial():
    # cut inside the label string value -> label not yet complete
    assert parse_partial('{"type":"Button","label":"Bu', M) == {"type": "Button", "__partial": True}


def test_open_child_object_becomes_skeleton():
    out = parse_partial('{"type":"Card","children":[{', M)
    assert out == {"type": "Card", "children": [{"type": "__skeleton"}]}


def test_open_children_array_is_empty_card():
    out = parse_partial('{"type":"Card","children":[', M)
    assert out == {"type": "Card", "children": []}


def test_completed_child_plus_partial_sibling():
    prefix = '{"type":"Card","children":[{"type":"Text","value":"hi"},{"type":"Butto'
    out = parse_partial(prefix, M)
    assert out == {
        "type": "Card",
        "children": [
            {"type": "Text", "value": "hi"},
            {"type": "__skeleton"},
        ],
    }
