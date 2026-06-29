from pathlib import Path
import genui_grammar as g

FIXTURE = Path(__file__).parent / "fixtures" / "sample_kit.toml"


def test_public_surface():
    assert g.__version__ == "0.3.0"
    m = g.load_manifest(FIXTURE)
    grammar = g.compile_grammar(m)
    assert "start:" in grammar
    s = g.serialize({"type": "Button", "label": "Buy"}, m)
    assert s == '{"type":"Button","label":"Buy"}'
    assert g.parse_partial('{"type":"Button"', m) == {"type": "Button", "__partial": True}
    m2 = g.loads_manifest('[components.X]\nprops.k = { type = "string" }\n')
    assert m2.get("X") is not None
