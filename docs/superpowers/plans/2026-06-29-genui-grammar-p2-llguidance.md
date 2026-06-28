# genui-grammar P2 (llguidance Engine) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ship v0.2 proving the P1 grammar drives real token masking in the llguidance engine, exposed via an optional `[engine]` extra, with no model and no GPU required.

**Architecture:** A new `genui_grammar/engine.py` submodule wraps llguidance. It is imported explicitly (never from the package `__init__`), so `import genui_grammar` keeps zero runtime dependencies. The P1 Lark grammar is already valid llguidance Lark unchanged (empirically confirmed: `LLMatcher.validate_grammar` returns no error), so this phase adds adapters + tests, not grammar changes.

**Tech Stack:** Python 3.11+, `llguidance>=1.7` (real masking engine), `tiktoken>=0.7` (model-free tokenizer for the quickstart and masking test). Both are in a new optional `[engine]` extra.

## Global Constraints

- **Engine deps are an optional extra only:** `[project.optional-dependencies].engine = ["llguidance>=1.7", "tiktoken>=0.7"]`. Core runtime `dependencies` stays `[]`.
- **`genui_grammar/__init__.py` must NOT import `engine`, llguidance, or tiktoken.** `import genui_grammar` must succeed with neither installed. Engine code is reached only via `from genui_grammar.engine import ...`.
- **Lazy import with a clear error:** engine functions call a helper that imports llguidance and, on `ImportError`, raises `ImportError("genui-grammar engine features require the 'engine' extra: pip install 'genui-grammar[engine]'")`.
- **Tests degrade gracefully:** engine tests begin with `pytest.importorskip("llguidance")` (and `"tiktoken"` for the masking test) so the core suite passes whether or not the extra is installed.
- **No grammar changes:** do not modify `compiler.py`, `canonical.py`, `partial.py`, `manifest.py`, or `types.py` in P2. P2 is additive.
- **Environment:** system Python is 3.10 (too old). Use the project venv `/home/pjsump/genui-grammar/.venv` (Python 3.12); run tests with `/home/pjsump/genui-grammar/.venv/bin/pytest`. `llguidance==1.7.6` and `tiktoken` are already installed in this venv.
- **Public copy (README) contains no em dashes** and no blockquote bars.
- **Commit signing:** the signing key is unavailable to agents; make LOCAL commits with `git -c commit.gpgsign=false commit`. Never push. The user re-signs before pushing.
- **Verified API facts (use exactly these):**
  - `llguidance.LLMatcher.validate_grammar(lark_str)` returns `""` when valid, else an error string.
  - `llguidance.LLMatcher.grammar_from_lark(lark_str)` returns a grammar spec object.
  - `llguidance.LLMatcher(tokenizer, grammar_spec)` constructs a matcher.
  - `matcher.validate_tokens(token_ids)` returns the count of accepted tokens (== len for a fully valid sequence).
  - `tokenizer.tokenize_str(s)` returns token ids; build the tokenizer via `from llguidance.tiktoken import lltokenizer_from_encoding` + `tiktoken.get_encoding("gpt2")`.
  - `validate_tokens` may be stateful per matcher; build a FRESH matcher before each validation.

## File Structure

```
src/genui_grammar/engine.py            # Task 1 — validate_engine_grammar, grammar_for_engine, build_matcher, lltokenizer_from_tiktoken
pyproject.toml                         # Task 1 — add [engine] extra; Task 3 — version bump 0.2.0
tests/test_engine_validate.py          # Task 1 — hermetic engine-validity + escaping seam (importorskip llguidance)
tests/test_engine_masking.py           # Task 2 — real masking with tiktoken (importorskip llguidance + tiktoken)
README.md                              # Task 3 — engine quickstart, status bump
tests/test_engine_lazy_import.py       # Task 3 — import genui_grammar works; engine error message contract
```

---

### Task 1: Engine adapter module + hermetic engine-validity tests + `[engine]` extra

**Files:**
- Create: `src/genui_grammar/engine.py`, `tests/test_engine_validate.py`
- Modify: `pyproject.toml` (add the `[engine]` optional-dependency)

**Interfaces:**
- Produces:
  - `validate_engine_grammar(manifest: Manifest) -> list[str]` — `[]` when the compiled grammar is valid in llguidance, else `[error_str]`.
  - `grammar_for_engine(manifest: Manifest)` — the llguidance grammar spec from the manifest's Lark grammar.
  - `build_matcher(manifest: Manifest, tokenizer)` — an `LLMatcher` masking to the grammar.
  - `lltokenizer_from_tiktoken(encoding_name: str = "gpt2")` — a model-free `LLTokenizer`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine_validate.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_validate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'genui_grammar.engine'` (not skipped — llguidance is installed in the venv).

- [ ] **Step 3: Implement the engine adapter**

Create `src/genui_grammar/engine.py`:

```python
"""Optional llguidance engine adapter. Import explicitly:
    from genui_grammar.engine import build_matcher
Requires the 'engine' extra: pip install 'genui-grammar[engine]'.
"""

from .compiler import compile_grammar
from .types import Manifest

_EXTRA_HINT = (
    "genui-grammar engine features require the 'engine' extra: "
    "pip install 'genui-grammar[engine]'"
)


def _require_llguidance():
    try:
        import llguidance
    except ImportError as exc:  # pragma: no cover - exercised via lazy-import test
        raise ImportError(_EXTRA_HINT) from exc
    return llguidance


def validate_engine_grammar(manifest: Manifest) -> list[str]:
    """Validate the manifest's compiled grammar in the llguidance engine.

    Returns an empty list when the grammar is engine-valid, otherwise a
    single-element list with the engine's error string.
    """
    llg = _require_llguidance()
    error = llg.LLMatcher.validate_grammar(compile_grammar(manifest))
    return [error] if error else []


def grammar_for_engine(manifest: Manifest):
    """Return the llguidance grammar spec built from the manifest's Lark grammar."""
    llg = _require_llguidance()
    return llg.LLMatcher.grammar_from_lark(compile_grammar(manifest))


def build_matcher(manifest: Manifest, tokenizer):
    """Build an llguidance LLMatcher that masks tokens to the manifest's grammar.

    `tokenizer` must be an llguidance LLTokenizer (see lltokenizer_from_tiktoken).
    """
    llg = _require_llguidance()
    return llg.LLMatcher(tokenizer, grammar_for_engine(manifest))


def lltokenizer_from_tiktoken(encoding_name: str = "gpt2"):
    """Build a model-free LLTokenizer from a tiktoken encoding.

    Requires the 'engine' extra (tiktoken). Downloads the encoding vocab on
    first use.
    """
    _require_llguidance()
    try:
        import tiktoken
        from llguidance.tiktoken import lltokenizer_from_encoding
    except ImportError as exc:
        raise ImportError(_EXTRA_HINT) from exc
    return lltokenizer_from_encoding(tiktoken.get_encoding(encoding_name))
```

- [ ] **Step 4: Add the `[engine]` extra**

In `pyproject.toml`, under `[project.optional-dependencies]`, add the `engine` key alongside the existing `test` key:

```toml
[project.optional-dependencies]
test = ["pytest>=8", "hypothesis>=6", "lark>=1.1"]
engine = ["llguidance>=1.7", "tiktoken>=0.7"]
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_validate.py -v`
Expected: PASS (3 passed). This proves the P1 grammar (including the fixed escaping) is valid in the real llguidance engine.

- [ ] **Step 6: Commit**

```bash
git add src/genui_grammar/engine.py tests/test_engine_validate.py pyproject.toml
git -c commit.gpgsign=false commit -m "feat: llguidance engine adapter + engine-validity tests + [engine] extra"
```

---

### Task 2: Real masking integration test (tiktoken, opt-in)

**Files:**
- Create: `tests/test_engine_masking.py`

**Interfaces:**
- Consumes: `build_matcher`, `lltokenizer_from_tiktoken` (Task 1); `serialize` (P1); `load_manifest` (P1).

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine_masking.py`:

```python
from pathlib import Path
import pytest

pytest.importorskip("llguidance")
pytest.importorskip("tiktoken")

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.engine import build_matcher, lltokenizer_from_tiktoken

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")
TOK = lltokenizer_from_tiktoken("gpt2")  # downloads gpt2 vocab on first use


def _accepts_all(node) -> bool:
    matcher = build_matcher(M, TOK)  # fresh matcher per check (stateful)
    toks = TOK.tokenize_str(serialize(node, M))
    return matcher.validate_tokens(toks) == len(toks)


def _accepts_prefix_of(raw: str):
    matcher = build_matcher(M, TOK)
    toks = TOK.tokenize_str(raw)
    return matcher.validate_tokens(toks), len(toks)


def test_valid_trees_fully_masked_through():
    assert _accepts_all({"type": "Button", "label": "Buy", "variant": "primary"})
    assert _accepts_all({"type": "Text", "value": "hello"})
    assert _accepts_all({"type": "Card", "children": [{"type": "Text", "value": "x"}]})


def test_foreign_prop_rejected_partway():
    # 'value' belongs to Text, not Button: the engine masks it out mid-sequence.
    accepted, total = _accepts_prefix_of('{"type":"Button","value":"x"}')
    assert accepted < total


def test_unknown_component_rejected_partway():
    accepted, total = _accepts_prefix_of('{"type":"Slider","value":1}')
    assert accepted < total
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_masking.py -v`
Expected: FAIL with `ImportError` on `from genui_grammar.engine import ... lltokenizer_from_tiktoken` only if Task 1 is incomplete; otherwise this is a NEW test file, so first run it to confirm it currently does not exist / collects, then proceed. (If gpt2 vocab cannot download in this environment, the test will error on `lltokenizer_from_tiktoken`; if that happens, report it — see Step 4.)

- [ ] **Step 3: (no new implementation)**

All implementation is from Task 1. This task adds the integration proof only.

- [ ] **Step 4: Run the test to verify it passes**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_masking.py -v`
Expected: PASS (3 passed). If the gpt2 vocab download is blocked in the sandbox, the masking assertions cannot run; in that case leave the test as written (it is correct and runs where network is available), report the download failure explicitly, and do not weaken the assertions to force a pass.

- [ ] **Step 5: Commit**

```bash
git add tests/test_engine_masking.py
git -c commit.gpgsign=false commit -m "test: real llguidance token masking via tiktoken (opt-in)"
```

---

### Task 3: Lazy-import contract, README quickstart, v0.2 bump

**Files:**
- Create: `tests/test_engine_lazy_import.py`
- Modify: `README.md`, `pyproject.toml` (version), `src/genui_grammar/__init__.py` (version)

**Interfaces:**
- Consumes: the package `__init__` and `engine` module.

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine_lazy_import.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_lazy_import.py -v`
Expected: FAIL on `test_version_is_0_2_0` (version still `0.1.0`). `test_importing_package_does_not_import_engine_deps` should already pass (it guards a constraint).

- [ ] **Step 3: Bump version and confirm `__init__` stays engine-free**

In `pyproject.toml` set `version = "0.2.0"`. In `src/genui_grammar/__init__.py` set `__version__ = "0.2.0"`. Do NOT add any `from .engine import ...` to `__init__.py` (it must stay engine-dependency-free).

- [ ] **Step 4: Add the engine quickstart to the README (no em dashes)**

Append to `README.md`:

```markdown
## Engine: real token masking (optional)

Install the engine extra (no model or GPU needed, just a tokenizer):

    pip install "genui-grammar[engine]"

```python
from genui_grammar import loads_manifest, serialize
from genui_grammar.engine import build_matcher, lltokenizer_from_tiktoken

kit = '''
max_depth = 2
[components.Button]
props.label = { type = "string" }
props.variant = { type = "enum", values = ["primary", "secondary"], required = false }
'''
manifest = loads_manifest(kit)

tok = lltokenizer_from_tiktoken("gpt2")
matcher = build_matcher(manifest, tok)

# A valid component tree is accepted token by token by the real engine.
toks = tok.tokenize_str(serialize({"type": "Button", "label": "Buy"}, manifest))
assert matcher.validate_tokens(toks) == len(toks)
```

The same grammar that masks here is the one a server hands to vLLM or llama.cpp through llguidance, so the UI a model emits is valid by construction.
```

Update the Status line to read: `v0.2: pure-Python core plus an optional llguidance engine adapter (real token masking, property-tested). Bindings and the streaming demo are on the roadmap.`

- [ ] **Step 5: Run the test to verify it passes, then the full suite**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_engine_lazy_import.py -v`
Expected: PASS (2 passed).
Run: `/home/pjsump/genui-grammar/.venv/bin/pytest -q`
Expected: all tests pass (P1 suite + the new engine tests).

- [ ] **Step 6: Commit**

```bash
git add tests/test_engine_lazy_import.py README.md pyproject.toml src/genui_grammar/__init__.py
git -c commit.gpgsign=false commit -m "feat: v0.2 bump, engine quickstart, lazy-import contract"
```

---

## Self-Review

**Spec coverage (P2 scope from the design doc):**
- llguidance integration -> Task 1 (`engine.py`, `validate_engine_grammar`, `build_matcher`).
- "real masking" proof without a model -> Task 2 (tiktoken tokenizer, `validate_tokens` accepts valid / rejects invalid).
- "harden canonical serialization" / cannot-drift seam -> Task 1 `test_tricky_escaping_kit_is_engine_valid` (escaping holds in the real engine).
- v0.2 + ~30-line quickstart -> Task 3.
- Optional `[engine]` extra, core stays zero-dep -> Task 1 (extra) + Task 3 (lazy-import contract test).

**Placeholder scan:** none; every code step is complete. The one conditional is Task 2 Step 4's network caveat, which is an explicit reporting instruction, not a placeholder.

**Type consistency:** `validate_engine_grammar(manifest) -> list[str]`, `build_matcher(manifest, tokenizer)`, `lltokenizer_from_tiktoken(encoding_name)`, `grammar_for_engine(manifest)` are used identically across tasks. `compile_grammar`, `serialize`, `load_manifest`, `loads_manifest` are unchanged P1 functions.

**Additivity:** no P1 source file (`compiler.py`, `canonical.py`, `partial.py`, `manifest.py`, `types.py`) is modified; `__init__.py` changes only the version string.
```
