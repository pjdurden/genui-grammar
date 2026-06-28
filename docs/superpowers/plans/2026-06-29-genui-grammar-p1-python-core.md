# genui-grammar P1 (Python Core) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a pip-installable v0.1 of `genui-grammar` whose pure-Python core compiles a UI component kit into a compact recursive grammar (W1/W2) and normalizes any streamed prefix into a renderable partial tree (W3), all proven against synthetic data with no model, GPU, or llguidance.

**Architecture:** Three pure-function modules over a shared serialization spec. `manifest` parses the kit; `canonical` is the single serialization source of truth; `compiler` (L1) emits a Lark grammar from the manifest; `partial` (L2) closes any prefix into a renderable tree. Tests use the `lark` parser as a stand-in for the real decoding engine (llguidance integration is P2), so W1/W2 are provable offline as context-free-grammar properties.

**Tech Stack:** Python 3.11+ (stdlib `tomllib`, `json`), `lark` (test-only grammar acceptance), `hypothesis` (property tests), `pytest`, `hatchling` (build). **Runtime dependencies: none.**

## Global Constraints

- **Python floor:** `requires-python = ">=3.11"` (uses stdlib `tomllib`). Copy verbatim into `pyproject.toml`.
- **Runtime deps:** none. `lark`, `hypothesis`, `pytest` are test-only (`[project.optional-dependencies].test`).
- **No model / GPU / llguidance in P1.** Grammar acceptance is validated with `lark` only. llguidance is P2.
- **Package name:** import package `genui_grammar`; distribution name `genui-grammar`; version `0.1.0`.
- **Single serialization source of truth:** `canonical.serialize` is the ONLY place a tree becomes bytes. `compiler` and `partial` must both be consistent with it; never re-implement serialization elsewhere.
- **Canonical key order:** `"type"` first, then props in manifest canonical order = required props (declared order) then optional props (declared order). No incidental whitespace.
- **Public API (stable names other tasks/phases depend on):** `loads_manifest(text) -> Manifest`, `load_manifest(path) -> Manifest`, `serialize(node, manifest) -> str`, `compile_grammar(manifest) -> str`, `parse_partial(prefix, manifest) -> dict`.
- **Node representation:** a node is a plain `dict[str, Any]` with a `"type"` key; the children prop holds a `list` of nodes. L2 may add `"__partial": True` and may emit `{"type": "__skeleton"}` placeholders.
- **Public copy (README, package description) must contain no em dashes** and must be plain copy-pasteable text.
- **Commit signing:** commits must be signed. If a step's `git commit` is executed by an agent without the signing key, leave the change staged and hand off to the user for the signed commit; do not push.

---

## File Structure

```
genui-grammar/
  pyproject.toml                         # Task 1
  README.md                              # Task 7
  src/genui_grammar/
    __init__.py                          # Task 1 (grows in Task 7)
    types.py                             # Task 1 — PropKind, Prop, Component, Manifest
    manifest.py                          # Task 1 — loads_manifest / load_manifest / parse_manifest
    canonical.py                         # Task 2 — serialize
    compiler.py                          # Task 3 (depth bounding added Task 4) — compile_grammar
    partial.py                           # Task 5 — parse_partial
  tests/
    fixtures/sample_kit.toml             # Task 1
    strategies.py                        # Task 6 — hypothesis tree generator
    test_manifest.py                     # Task 1
    test_canonical.py                    # Task 2
    test_compiler.py                     # Task 3
    test_depth.py                        # Task 4
    test_partial.py                      # Task 5
    test_properties.py                   # Task 6 — W3 + cross-layer seam
```

---

### Task 1: Project skeleton, manifest model, and loader

**Files:**
- Create: `pyproject.toml`, `src/genui_grammar/__init__.py`, `src/genui_grammar/types.py`, `src/genui_grammar/manifest.py`
- Create: `tests/fixtures/sample_kit.toml`, `tests/test_manifest.py`

**Interfaces:**
- Produces:
  - `PropKind` (str Enum): `STRING="string"`, `NUMBER="number"`, `BOOL="bool"`, `ENUM="enum"`, `ACTION="action"`, `CHILDREN="children"`
  - `Prop(name: str, kind: PropKind, values: tuple[str,...]=(), required: bool=True)` (frozen dataclass)
  - `Component(name: str, props: tuple[Prop,...])` (frozen dataclass)
  - `Manifest(components: tuple[Component,...], max_depth: int=5)` with `get(name) -> Component | None`
  - `loads_manifest(text: str) -> Manifest`, `load_manifest(path) -> Manifest`, `parse_manifest(data: dict) -> Manifest`

- [ ] **Step 1: Create the package skeleton and build config**

Create `pyproject.toml`:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "genui-grammar"
version = "0.1.0"
description = "Compile a UI component kit into a constrained-decoding grammar with streaming partial-render validity."
requires-python = ">=3.11"
dependencies = []

[project.optional-dependencies]
test = ["pytest>=8", "hypothesis>=6", "lark>=1.1"]

[tool.hatch.build.targets.wheel]
packages = ["src/genui_grammar"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

Create empty `src/genui_grammar/__init__.py` with a version marker:

```python
__version__ = "0.1.0"
```

- [ ] **Step 2: Create the sample kit fixture**

Create `tests/fixtures/sample_kit.toml`:

```toml
max_depth = 3

[components.Text]
props.value = { type = "string" }

[components.Button]
props.label = { type = "string" }
props.variant = { type = "enum", values = ["primary", "secondary", "ghost"], required = false }
props.onClick = { type = "action", required = false }

[components.Card]
props.children = { type = "children" }
props.title = { type = "string", required = false }
```

- [ ] **Step 3: Write the failing test**

Create `tests/test_manifest.py`:

```python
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
```

(Note: `Component.get(prop_name)` is a convenience accessor added in Step 5.)

- [ ] **Step 4: Run the test to verify it fails**

Run: `pip install -e ".[test]" && pytest tests/test_manifest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'genui_grammar.types'`

- [ ] **Step 5: Implement types and manifest loader**

Create `src/genui_grammar/types.py`:

```python
from dataclasses import dataclass
from enum import Enum


class PropKind(str, Enum):
    STRING = "string"
    NUMBER = "number"
    BOOL = "bool"
    ENUM = "enum"
    ACTION = "action"
    CHILDREN = "children"


@dataclass(frozen=True)
class Prop:
    name: str
    kind: PropKind
    values: tuple[str, ...] = ()
    required: bool = True


@dataclass(frozen=True)
class Component:
    name: str
    props: tuple[Prop, ...]

    def get(self, prop_name: str) -> "Prop | None":
        for p in self.props:
            if p.name == prop_name:
                return p
        return None

    def children_prop(self) -> "Prop | None":
        for p in self.props:
            if p.kind == PropKind.CHILDREN:
                return p
        return None


@dataclass(frozen=True)
class Manifest:
    components: tuple[Component, ...]
    max_depth: int = 5

    def get(self, name: str) -> "Component | None":
        for c in self.components:
            if c.name == name:
                return c
        return None
```

Create `src/genui_grammar/manifest.py`:

```python
import tomllib
from pathlib import Path

from .types import Component, Manifest, Prop, PropKind


def _parse_prop(name: str, spec: dict) -> Prop:
    kind = PropKind(spec["type"])
    values = tuple(spec.get("values", ()))
    required = bool(spec.get("required", True))
    if kind is PropKind.ENUM and not values:
        raise ValueError(f"enum prop {name!r} must define non-empty 'values'")
    return Prop(name=name, kind=kind, values=values, required=required)


def parse_manifest(data: dict) -> Manifest:
    max_depth = int(data.get("max_depth", 5))
    components = []
    for cname, cspec in data.get("components", {}).items():
        props = [_parse_prop(n, s) for n, s in cspec.get("props", {}).items()]
        if sum(1 for p in props if p.kind is PropKind.CHILDREN) > 1:
            raise ValueError(f"component {cname!r} may declare at most one 'children' prop")
        ordered = tuple([p for p in props if p.required] + [p for p in props if not p.required])
        components.append(Component(name=cname, props=ordered))
    return Manifest(components=tuple(components), max_depth=max_depth)


def loads_manifest(text: str) -> Manifest:
    return parse_manifest(tomllib.loads(text))


def load_manifest(path) -> Manifest:
    return loads_manifest(Path(path).read_text(encoding="utf-8"))
```

- [ ] **Step 6: Run the test to verify it passes**

Run: `pytest tests/test_manifest.py -v`
Expected: PASS (4 passed)

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml src/genui_grammar/__init__.py src/genui_grammar/types.py src/genui_grammar/manifest.py tests/fixtures/sample_kit.toml tests/test_manifest.py
git commit -m "feat: manifest model and loader with canonical prop ordering"
```

---

### Task 2: Canonical serialization (the single source of truth)

**Files:**
- Create: `src/genui_grammar/canonical.py`, `tests/test_canonical.py`

**Interfaces:**
- Consumes: `Manifest`, `Component`, `PropKind` from Task 1.
- Produces: `serialize(node: dict, manifest: Manifest) -> str` — canonical, whitespace-free JSON with `"type"` first then props in `Component.props` order; children recurse.

- [ ] **Step 1: Write the failing test**

Create `tests/test_canonical.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_canonical.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'genui_grammar.canonical'`

- [ ] **Step 3: Implement serialization**

Create `src/genui_grammar/canonical.py`:

```python
import json

from .types import Manifest, PropKind


def _value(prop, value, manifest: Manifest) -> str:
    if prop.kind is PropKind.CHILDREN:
        return "[" + ",".join(serialize(c, manifest) for c in value) + "]"
    if prop.kind in (PropKind.STRING, PropKind.ACTION, PropKind.ENUM):
        return json.dumps(value, ensure_ascii=False)
    if prop.kind is PropKind.BOOL:
        return "true" if value else "false"
    if prop.kind is PropKind.NUMBER:
        return json.dumps(value)
    raise ValueError(f"unhandled prop kind {prop.kind}")


def serialize(node: dict, manifest: Manifest) -> str:
    type_name = node["type"]
    comp = manifest.get(type_name)
    if comp is None:
        raise ValueError(f"unknown component {type_name!r}")
    parts = [f'"type":{json.dumps(type_name)}']
    for prop in comp.props:
        if prop.name in node:
            parts.append(f"{json.dumps(prop.name)}:{_value(prop, node[prop.name], manifest)}")
    return "{" + ",".join(parts) + "}"
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_canonical.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add src/genui_grammar/canonical.py tests/test_canonical.py
git commit -m "feat: canonical whitespace-free serialization as single source of truth"
```

---

### Task 3: L1 grammar compiler core (W1) with Lark acceptance

**Files:**
- Create: `src/genui_grammar/compiler.py`, `tests/test_compiler.py`

**Interfaces:**
- Consumes: `Manifest`, `Component`, `Prop`, `PropKind` (Task 1); `serialize` (Task 2).
- Produces: `compile_grammar(manifest: Manifest) -> str` — a Lark grammar with `start: node`. In this task recursion is unbounded (depth bounding is Task 4). Tests parse with `Lark(grammar, parser="earley", lexer="dynamic_complete")`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_compiler.py`:

```python
from pathlib import Path
import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")


def _parser():
    return Lark(compile_grammar(M), parser="earley", lexer="dynamic_complete")


def test_accepts_valid_trees():
    p = _parser()
    for node in [
        {"type": "Text", "value": "hi"},
        {"type": "Button", "label": "Buy"},
        {"type": "Button", "label": "Buy", "variant": "ghost", "onClick": "go"},
        {"type": "Card", "children": [{"type": "Text", "value": "x"}], "title": "T"},
        {"type": "Card", "children": []},
    ]:
        p.parse(serialize(node, M))  # must not raise


def test_rejects_unknown_component():
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Slider","value":1}')


def test_rejects_foreign_prop():
    # 'value' belongs to Text, not Button
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button","value":"x"}')


def test_rejects_bad_enum_value():
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button","label":"Buy","variant":"huge"}')


def test_rejects_missing_required_prop():
    # Button requires label
    with pytest.raises(LarkError):
        _parser().parse('{"type":"Button"}')


def test_accepts_recursive_nesting():
    nested = {"type": "Card", "children": [
        {"type": "Card", "children": [{"type": "Text", "value": "deep"}]}
    ]}
    _parser().parse(serialize(nested, M))
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_compiler.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'genui_grammar.compiler'`

- [ ] **Step 3: Implement the compiler**

Create `src/genui_grammar/compiler.py`:

```python
from .types import Component, Manifest, Prop, PropKind

_STRING_TERMINAL = r'STRING: /"([^"\\]|\\.)*"/'
_NUMBER_TERMINAL = r"NUMBER: /-?[0-9]+(\.[0-9]+)?/"


def _lit(text: str) -> str:
    """Emit a Lark string-literal terminal matching exactly `text`."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _prop_segment(prop: Prop) -> str:
    key = _lit(f',"{prop.name}":')
    if prop.kind is PropKind.CHILDREN:
        return f'{key} {_lit("[")} (node ({_lit(",")} node)*)? {_lit("]")}'
    if prop.kind is PropKind.ENUM:
        opts = " | ".join(_lit(f'"{v}"') for v in prop.values)
        return f"{key} ({opts})"
    if prop.kind in (PropKind.STRING, PropKind.ACTION):
        return f"{key} STRING"
    if prop.kind is PropKind.BOOL:
        return f'{key} ({_lit("true")} | {_lit("false")})'
    if prop.kind is PropKind.NUMBER:
        return f"{key} NUMBER"
    raise ValueError(f"unhandled prop kind {prop.kind}")


def _component_rule(comp: Component) -> str:
    segments = [_lit(f'{{"type":"{comp.name}"')]
    for prop in comp.props:
        seg = _prop_segment(prop)
        segments.append(seg if prop.required else f"({seg})?")
    segments.append(_lit("}"))
    return " ".join(segments)


def compile_grammar(manifest: Manifest) -> str:
    lines = ["start: node"]
    lines.append("node: " + " | ".join(f"{c.name.lower()}_node" for c in manifest.components))
    for comp in manifest.components:
        lines.append(f"{comp.name.lower()}_node: {_component_rule(comp)}")
    lines.append(_STRING_TERMINAL)
    lines.append(_NUMBER_TERMINAL)
    return "\n".join(lines)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_compiler.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add src/genui_grammar/compiler.py tests/test_compiler.py
git commit -m "feat: L1 grammar compiler with kit-aware validity (W1)"
```

---

### Task 4: L1 depth bounding (W2) and compactness guard

**Files:**
- Modify: `src/genui_grammar/compiler.py` (replace `compile_grammar` and `_component_rule`/`_prop_segment` with depth-leveled versions)
- Create: `tests/test_depth.py`

**Interfaces:**
- Produces: `compile_grammar(manifest)` now emits `node_0 .. node_{max_depth}` and `start: node_{max_depth}`. Definition of depth: the number of non-empty `children` edges from root to the deepest leaf. A tree with `max_depth` nested children edges is accepted; one extra edge is rejected (a `node_0` container may only hold `[]`).

- [ ] **Step 1: Write the failing test**

Create `tests/test_depth.py`:

```python
from pathlib import Path
import pytest
from lark import Lark
from lark.exceptions import LarkError

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")  # max_depth = 3


def _parser(m=M):
    return Lark(compile_grammar(m), parser="earley", lexer="dynamic_complete")


def _chain(n_edges: int):
    """Card nested with n_edges children edges, innermost holds a Text leaf."""
    node = {"type": "Text", "value": "leaf"}
    for _ in range(n_edges):
        node = {"type": "Card", "children": [node]}
    return node


def test_accepts_up_to_max_depth():
    p = _parser()
    p.parse(serialize(_chain(3), M))  # exactly max_depth edges


def test_rejects_beyond_max_depth():
    p = _parser()
    with pytest.raises(LarkError):
        p.parse(serialize(_chain(4), M))  # one edge too deep


def test_rule_count_is_linear_in_components():
    # leveled grammar: (max_depth+1) * (1 group rule + N component rules) + 2 terminals + start
    grammar = compile_grammar(M)
    rule_lines = [ln for ln in grammar.splitlines() if ln and not ln.startswith(("STRING:", "NUMBER:"))]
    expected = 1 + (M.max_depth + 1) * (1 + len(M.components))  # start + leveled groups/components
    assert len(rule_lines) == expected


def test_compactness_scales_linearly_when_doubling_components():
    base = loads_manifest('max_depth = 1\n[components.A]\nprops.x = { type = "string" }\n')
    more = loads_manifest(
        'max_depth = 1\n'
        '[components.A]\nprops.x = { type = "string" }\n'
        '[components.B]\nprops.x = { type = "string" }\n'
    )
    n_base = len([ln for ln in compile_grammar(base).splitlines() if ln])
    n_more = len([ln for ln in compile_grammar(more).splitlines() if ln])
    # adding one component adds (max_depth+1) component rules, a small constant — not multiplicative
    assert n_more - n_base == (base.max_depth + 1)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_depth.py -v`
Expected: FAIL — `test_rejects_beyond_max_depth` fails (unbounded grammar accepts depth 4) and `test_rule_count_is_linear_in_components` fails (no leveled rules yet).

- [ ] **Step 3: Implement depth-leveled emission**

Replace `_prop_segment`, `_component_rule`, and `compile_grammar` in `src/genui_grammar/compiler.py` with leveled versions (keep `_lit`, `_STRING_TERMINAL`, `_NUMBER_TERMINAL` unchanged):

```python
def _prop_segment(prop: Prop, level: int) -> str:
    key = _lit(f',"{prop.name}":')
    if prop.kind is PropKind.CHILDREN:
        if level == 0:
            return f'{key} {_lit("[]")}'
        child = f"node_{level - 1}"
        return f'{key} {_lit("[")} ({child} ({_lit(",")} {child})*)? {_lit("]")}'
    if prop.kind is PropKind.ENUM:
        opts = " | ".join(_lit(f'"{v}"') for v in prop.values)
        return f"{key} ({opts})"
    if prop.kind in (PropKind.STRING, PropKind.ACTION):
        return f"{key} STRING"
    if prop.kind is PropKind.BOOL:
        return f'{key} ({_lit("true")} | {_lit("false")})'
    if prop.kind is PropKind.NUMBER:
        return f"{key} NUMBER"
    raise ValueError(f"unhandled prop kind {prop.kind}")


def _component_rule(comp: Component, level: int) -> str:
    segments = [_lit(f'{{"type":"{comp.name}"')]
    for prop in comp.props:
        seg = _prop_segment(prop, level)
        segments.append(seg if prop.required else f"({seg})?")
    segments.append(_lit("}"))
    return " ".join(segments)


def compile_grammar(manifest: Manifest) -> str:
    depth = manifest.max_depth
    lines = [f"start: node_{depth}"]
    for level in range(depth + 1):
        group = " | ".join(f"{c.name.lower()}_node_{level}" for c in manifest.components)
        lines.append(f"node_{level}: {group}")
        for comp in manifest.components:
            lines.append(f"{comp.name.lower()}_node_{level}: {_component_rule(comp, level)}")
    lines.append(_STRING_TERMINAL)
    lines.append(_NUMBER_TERMINAL)
    return "\n".join(lines)
```

- [ ] **Step 4: Run all grammar tests to verify they pass**

Run: `pytest tests/test_compiler.py tests/test_depth.py -v`
Expected: PASS. Task 3's `test_accepts_recursive_nesting` (depth 2) still passes under the leveled grammar; all depth tests pass.

- [ ] **Step 5: Commit**

```bash
git add src/genui_grammar/compiler.py tests/test_depth.py
git commit -m "feat: depth-bounded recursive grammar (W2) plus compactness guard"
```

---

### Task 5: L2 partial-parser / normalizer (W3)

**Files:**
- Create: `src/genui_grammar/partial.py`, `tests/test_partial.py`

**Interfaces:**
- Consumes: `Manifest`, `PropKind` (Task 1).
- Produces: `parse_partial(prefix: str, manifest: Manifest) -> dict`. Strategy: scan candidate end positions from longest to shortest; `_try_close` returns the prefix with open brackets closed iff that yields valid JSON, else `None`; the first success is `json.loads`-ed and annotated. `_annotate` turns typeless objects into `{"type":"__skeleton"}` and flags nodes missing required props with `"__partial": True`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_partial.py`:

```python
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
    assert out == {"type": "Card", "children": [{"type": "Text", "value": "hi"}]}
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_partial.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'genui_grammar.partial'`

- [ ] **Step 3: Implement the partial parser**

Create `src/genui_grammar/partial.py`:

```python
import json

from .types import Manifest, PropKind


def _try_close(s: str) -> str | None:
    """Return s with open brackets closed iff that yields valid JSON, else None."""
    stack = []
    in_string = False
    escaped = False
    for ch in s:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if not stack:
                return None
            top = stack.pop()
            if (top == "{") != (ch == "}"):
                return None
    if in_string:
        return None
    closing = "".join("}" if c == "{" else "]" for c in reversed(stack))
    candidate = s + closing
    try:
        json.loads(candidate)
    except json.JSONDecodeError:
        return None
    return candidate


def _annotate(node, manifest: Manifest):
    if not isinstance(node, dict):
        return node
    type_name = node.get("type")
    if type_name is None:
        return {"type": "__skeleton"}
    comp = manifest.get(type_name)
    if comp is not None:
        for prop in comp.props:
            if prop.kind is PropKind.CHILDREN and isinstance(node.get(prop.name), list):
                node[prop.name] = [_annotate(c, manifest) for c in node[prop.name]]
        if any(p.required and p.name not in node for p in comp.props):
            node["__partial"] = True
    return node


def parse_partial(prefix: str, manifest: Manifest) -> dict:
    for end in range(len(prefix), -1, -1):
        candidate = _try_close(prefix[:end])
        if candidate is not None:
            return _annotate(json.loads(candidate), manifest)
    return {"type": "__skeleton"}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_partial.py -v`
Expected: PASS (7 passed)

- [ ] **Step 5: Commit**

```bash
git add src/genui_grammar/partial.py tests/test_partial.py
git commit -m "feat: L2 partial-parser with streaming partial-render validity (W3)"
```

---

### Task 6: W3 property test and cross-layer seam test

**Files:**
- Create: `tests/strategies.py`, `tests/test_properties.py`

**Interfaces:**
- Consumes: `serialize` (Task 2), `compile_grammar` (Task 3/4), `parse_partial` (Task 5).
- Produces: a hypothesis strategy `kit_trees(manifest)` generating valid trees, plus the two proof tests: W3 (every prefix renderable) and the L1/L2 seam (serialize is grammar-accepted AND round-trips through parse_partial).

- [ ] **Step 1: Write the strategy and failing property tests**

Create `tests/strategies.py`:

```python
from hypothesis import strategies as st
from genui_grammar.types import PropKind

_SAFE_TEXT = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=6)


def kit_trees(manifest, max_depth=None):
    depth = manifest.max_depth if max_depth is None else max_depth

    def node_at(level):
        choices = []
        for comp in manifest.components:
            choices.append(_component(comp, level))
        return st.one_of(choices)

    def _component(comp, level):
        @st.composite
        def build(draw):
            node = {"type": comp.name}
            for prop in comp.props:
                if not prop.required and draw(st.booleans()):
                    continue
                if prop.kind is PropKind.CHILDREN:
                    n = 0 if level == 0 else draw(st.integers(min_value=0, max_value=2))
                    node[prop.name] = [draw(node_at(level - 1)) for _ in range(n)]
                elif prop.kind is PropKind.ENUM:
                    node[prop.name] = draw(st.sampled_from(prop.values))
                elif prop.kind in (PropKind.STRING, PropKind.ACTION):
                    node[prop.name] = draw(_SAFE_TEXT)
                elif prop.kind is PropKind.NUMBER:
                    node[prop.name] = draw(st.integers(min_value=-999, max_value=999))
                elif prop.kind is PropKind.BOOL:
                    node[prop.name] = draw(st.booleans())
            return node

        return build()

    return node_at(depth)
```

Create `tests/test_properties.py`:

```python
from pathlib import Path
from hypothesis import given, settings
from lark import Lark

from genui_grammar.manifest import load_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
from genui_grammar.partial import parse_partial
from genui_grammar.types import PropKind
from tests.strategies import kit_trees

M = load_manifest(Path(__file__).parent / "fixtures" / "sample_kit.toml")
PARSER = Lark(compile_grammar(M), parser="earley", lexer="dynamic_complete")


def _assert_renderable(node, manifest):
    assert isinstance(node, dict), node
    type_name = node.get("type")
    assert type_name is not None
    if type_name == "__skeleton":
        return
    comp = manifest.get(type_name)
    assert comp is not None, f"unknown type {type_name}"
    valid = {p.name for p in comp.props}
    for key in node:
        if key in ("type", "__partial"):
            continue
        assert key in valid, f"prop {key} not valid for {type_name}"
    for prop in comp.props:
        if prop.kind is PropKind.CHILDREN and prop.name in node:
            for child in node[prop.name]:
                _assert_renderable(child, manifest)


@given(tree=kit_trees(M))
@settings(max_examples=300)
def test_w3_every_prefix_is_renderable(tree):
    s = serialize(tree, M)
    for i in range(len(s) + 1):
        _assert_renderable(parse_partial(s[:i], M), M)


@given(tree=kit_trees(M))
@settings(max_examples=300)
def test_seam_serialize_is_accepted_and_round_trips(tree):
    s = serialize(tree, M)
    PARSER.parse(s)                      # L1 accepts the canonical bytes
    assert parse_partial(s, M) == tree   # L2 round-trips the complete output exactly
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_properties.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tests.strategies'` (until `tests/strategies.py` exists) — confirm both files are created, then the tests collect and run.

- [ ] **Step 3: Run the property tests to verify they pass**

Run: `pytest tests/test_properties.py -v`
Expected: PASS (2 passed). If hypothesis surfaces a counterexample, it is a real defect in `parse_partial`, `serialize`, or `compile_grammar` — fix the implementation (not the test) per the renderable invariant in the spec, then re-run.

- [ ] **Step 4: Run the full suite**

Run: `pytest -q`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add tests/strategies.py tests/test_properties.py
git commit -m "test: W3 every-prefix-renderable property and L1/L2 seam proof"
```

---

### Task 7: Package the public API and ship v0.1

**Files:**
- Modify: `src/genui_grammar/__init__.py`
- Create: `README.md`
- Create: `tests/test_public_api.py`

**Interfaces:**
- Produces: the importable public surface from Global Constraints, re-exported from `genui_grammar`.

- [ ] **Step 1: Write the failing public-API test**

Create `tests/test_public_api.py`:

```python
from pathlib import Path
import genui_grammar as g

FIXTURE = Path(__file__).parent / "fixtures" / "sample_kit.toml"


def test_public_surface():
    assert g.__version__ == "0.1.0"
    m = g.load_manifest(FIXTURE)
    grammar = g.compile_grammar(m)
    assert "start:" in grammar
    s = g.serialize({"type": "Button", "label": "Buy"}, m)
    assert s == '{"type":"Button","label":"Buy"}'
    assert g.parse_partial('{"type":"Button"', m) == {"type": "Button", "__partial": True}
    m2 = g.loads_manifest('[components.X]\nprops.k = { type = "string" }\n')
    assert m2.get("X") is not None
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_public_api.py -v`
Expected: FAIL with `AttributeError: module 'genui_grammar' has no attribute 'load_manifest'`

- [ ] **Step 3: Re-export the public API**

Replace `src/genui_grammar/__init__.py`:

```python
from .canonical import serialize
from .compiler import compile_grammar
from .manifest import load_manifest, loads_manifest, parse_manifest
from .partial import parse_partial
from .types import Component, Manifest, Prop, PropKind

__version__ = "0.1.0"

__all__ = [
    "serialize",
    "compile_grammar",
    "load_manifest",
    "loads_manifest",
    "parse_manifest",
    "parse_partial",
    "Component",
    "Manifest",
    "Prop",
    "PropKind",
    "__version__",
]
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_public_api.py -v`
Expected: PASS

- [ ] **Step 5: Write the README (no em dashes in this file)**

Create `README.md`:

```markdown
# genui-grammar

Compile a UI component kit into a constrained-decoding grammar so a language model can only emit a component tree that is valid for your kit, and so every streamed prefix is a renderable partial tree.

## Why

Generative UI is a structured-output problem. A flat JSON schema fed to a decoder cannot cheaply express "this component takes only these props" and gives no guarantee that a half-streamed response is renderable. genui-grammar compiles a compact, recursive, kit-aware grammar (W1, W2) and ships a partial parser that closes any prefix into a valid tree with typed skeletons (W3).

## Install

    pip install genui-grammar

## Quickstart

```python
from genui_grammar import loads_manifest, compile_grammar, parse_partial

kit = '''
max_depth = 3
[components.Button]
props.label = { type = "string" }
props.variant = { type = "enum", values = ["primary", "secondary"], required = false }
'''

manifest = loads_manifest(kit)

# 1. Compile the grammar to constrain a decoder (llguidance integration lands in the next release).
grammar = compile_grammar(manifest)

# 2. Normalize any streamed prefix into a renderable partial tree.
parse_partial('{"type":"Button"', manifest)
# -> {"type": "Button", "__partial": True}
```

## Status

v0.1: pure-Python core (grammar compiler, partial parser, property-tested). Engine integration, bindings, and the streaming demo are on the roadmap.
```

- [ ] **Step 6: Verify the package builds and installs clean**

Run:
```bash
python -m build && pip install dist/genui_grammar-0.1.0-py3-none-any.whl --force-reinstall && python -c "import genui_grammar; print(genui_grammar.__version__)"
```
Expected: prints `0.1.0`. (If `build` is not installed: `pip install build` first.)

- [ ] **Step 7: Run the full suite one final time**

Run: `pytest -q`
Expected: all tests pass.

- [ ] **Step 8: Commit**

```bash
git add src/genui_grammar/__init__.py README.md tests/test_public_api.py
git commit -m "feat: public API re-exports, README, and v0.1 packaging"
```

---

## Self-Review

**Spec coverage:**
- W1 kit-aware validity -> Task 3 (`test_rejects_foreign_prop`, `test_rejects_bad_enum_value`, `test_rejects_unknown_component`, `test_rejects_missing_required_prop`).
- W2 recursion + depth bound -> Task 4 (`test_accepts_up_to_max_depth`, `test_rejects_beyond_max_depth`) + compactness guard (`test_rule_count_is_linear_in_components`, `test_compactness_scales_linearly_when_doubling_components`).
- W3 streaming partial-render validity -> Task 5 (unit cases) + Task 6 (`test_w3_every_prefix_is_renderable`).
- Canonical serialization single source of truth -> Task 2; consumed by compiler (Task 3/4) and the seam test (Task 6).
- Cross-layer "cannot drift" seam -> Task 6 (`test_seam_serialize_is_accepted_and_round_trips`).
- pip-installable v0.1 -> Task 7 (build + install + public API).
- Out-of-scope honored: no model/GPU/llguidance (lark stands in for the engine); W4 cross-references absent; Rust core absent; no A2UI adapter.

**Placeholder scan:** no TBD/TODO; every code step shows complete code; every run step shows the command and expected result.

**Type consistency:** `Manifest.get`, `Component.get`, `Component.children_prop`, `PropKind` members, `serialize(node, manifest)`, `compile_grammar(manifest)`, `parse_partial(prefix, manifest)`, `loads_manifest`/`load_manifest`/`parse_manifest` are used with identical signatures across Tasks 1-7. The leveled `compile_grammar` in Task 4 preserves the Task 3 public signature, so Task 3's tests and the Task 6 parser construction remain valid.

**Note on grammar acceptance:** all W1/W2 proofs use `Lark(..., parser="earley", lexer="dynamic_complete")` because the emitted grammar contains overlapping string literals (shared `{"type":"` prefixes); the dynamic-complete lexer resolves them. P2 will re-validate the same grammar against llguidance's Lark dialect.
