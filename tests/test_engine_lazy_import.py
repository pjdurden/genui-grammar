import importlib
import sys


def test_importing_package_does_not_import_engine_deps():
    # import genui_grammar must not pull llguidance/tiktoken into sys.modules
    for mod in ("genui_grammar", "genui_grammar.engine", "llguidance", "tiktoken"):
        sys.modules.pop(mod, None)
    importlib.import_module("genui_grammar")
    assert "llguidance" not in sys.modules
    assert "tiktoken" not in sys.modules


def test_version_is_0_2_0():
    import genui_grammar
    importlib.reload(genui_grammar)
    assert genui_grammar.__version__ == "0.2.0"
