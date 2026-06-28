from pathlib import Path
import pytest
from genui_grammar.manifest import load_manifest, loads_manifest, parse_manifest
from genui_grammar.types import PropKind

FIXTURE = Path(__file__).parent / "fixtures" / "sample_kit.toml"


def test_loads_sample_kit():
    m = load_manifest(FIXTURE)
    assert m.max_depth == 3
    assert [c.name for c in m.components] == ["Text", "Button", "Card"]

    button = m.get("Button")
    # required props come first in canonical order, then optional in declared order
    assert [p.name for p in button.props] == ["label", "variant", "onClick"]
    assert button.get("label").required is True
    variant = button.get("variant")
    assert variant.kind == PropKind.ENUM
    assert variant.values == ("primary", "secondary", "ghost")
    assert variant.required is False


def test_card_required_children_first():
    m = load_manifest(FIXTURE)
    card = m.get("Card")
    # children is required (default) so it sorts before optional title
    assert [p.name for p in card.props] == ["children", "title"]


def test_enum_without_values_rejected():
    with pytest.raises(ValueError):
        loads_manifest('[components.X]\nprops.k = { type = "enum" }\n')


def test_two_children_props_rejected():
    text = (
        '[components.X]\n'
        'props.a = { type = "children" }\n'
        'props.b = { type = "children" }\n'
    )
    with pytest.raises(ValueError):
        loads_manifest(text)
