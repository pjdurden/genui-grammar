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


def test_engine_missing_extra_raises(monkeypatch):
    import builtins
    import pytest
    from genui_grammar.manifest import loads_manifest
    import genui_grammar.engine as engine  # importable WITHOUT the extra

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "llguidance" or name.startswith("llguidance."):
            raise ImportError("simulated: llguidance not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    M = loads_manifest('[components.X]\nprops.k = { type = "string" }\n')
    with pytest.raises(ImportError, match=r"genui-grammar\[engine\]"):
        engine.validate_engine_grammar(M)
