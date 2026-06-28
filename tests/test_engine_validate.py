from pathlib import Path
import pytest

pytest.importorskip("llguidance")

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.engine import validate_engine_grammar

FIX = Path(__file__).parent / "fixtures"


def test_sample_kit_is_engine_valid():
    assert validate_engine_grammar(load_manifest(FIX / "sample_kit.toml")) == []


def test_scalar_kit_is_engine_valid():
    assert validate_engine_grammar(load_manifest(FIX / "scalar_kit.toml")) == []


def test_tricky_escaping_kit_is_engine_valid():
    # enum values containing a double-quote and a backslash: the escaping seam
    # must hold in the REAL engine, not just in the lark test harness.
    kit = loads_manifest(
        'max_depth = 1\n'
        '[components.Tag]\n'
        'props.kind = { type = "enum", values = ["a\\"b", "c\\\\d", "plain"] }\n'
    )
    assert validate_engine_grammar(kit) == []
