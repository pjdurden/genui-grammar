# genui-grammar P3 (Streaming Demo) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ship a recordable browser demo where a component tree assembles live and never flashes broken, driven by the library's own `parse_partial` over a replayed token stream, plus a paste-your-own playground.

**Architecture:** A FastAPI backend (optional `[demo]` extra) serves a single static HTML file and a `POST /stream` SSE endpoint. The endpoint serializes a target tree, walks its prefixes token-by-token (gpt2 via tiktoken), runs each prefix through `parse_partial`, and emits the resulting partial tree as an SSE event. The frontend is one self-contained `index.html` that reads the stream and re-renders the partial tree to the DOM, drawing shimmer skeletons for `__skeleton`/`__partial` nodes. No model, no GPU, deterministic and recordable.

**Tech Stack:** Python 3.11+, FastAPI + uvicorn (`[demo]` extra), tiktoken (already in `[engine]`), vanilla JS + CSS (no build step). Verified working: TestClient streams 30 events for a 29-token tree; first event is a skeleton, last is the full tree.

## Global Constraints

- **Demo deps are an optional extra:** `[project.optional-dependencies].demo = ["fastapi>=0.110", "uvicorn>=0.29"]`. `tiktoken` already arrives via the `[engine]` extra; the demo also needs it, so list `demo = ["fastapi>=0.110", "uvicorn>=0.29", "llguidance>=1.7", "tiktoken>=0.7"]` OR document that `[demo]` assumes `[engine]`. Use the explicit list (include tiktoken in `demo`).
- **Core stays zero-dep:** `import genui_grammar` must not import anything from `demo/`. The demo imports the library, never the reverse.
- **No changes to library source** (`src/genui_grammar/*`) except the version string in `__init__.py` (Task 3). The demo is additive, in `demo/`.
- **The stream is a replay, never a model:** serialize a known tree, chunk by gpt2 tokens, feed prefixes to `parse_partial`. Determinism is required for recordability.
- **Every streamed event must be a renderable tree** (the W3 guarantee) — the demo is the live proof, so the test asserts it on every event.
- **Frontend is a single self-contained file** (`demo/index.html`): inline CSS + JS, no build step, no external JS dependencies fetched at runtime except a web font is allowed.
- **Public copy (README additions) contains no em dashes** and no blockquote bars.
- **Commit signing:** signing key unavailable to agents; commit locally with `git -c commit.gpgsign=false commit`. Never push. User re-signs before pushing.
- **Environment:** system Python is 3.10 (too old). Use `/home/pjsump/genui-grammar/.venv` (Python 3.12). Run tests with `/home/pjsump/genui-grammar/.venv/bin/pytest`. `fastapi`, `uvicorn`, `httpx`, `tiktoken` are already installed in this venv.
- **Verified API facts (use exactly):**
  - tiktoken: `enc = tiktoken.get_encoding("gpt2")`; `enc.encode(s) -> list[int]`; `enc.decode_single_token_bytes(tid) -> bytes`.
  - Accumulate token bytes and decode with `acc.decode("utf-8", "ignore")` so a cut mid-multibyte char does not crash.
  - A sync generator passed to `StreamingResponse` runs in a threadpool, so `time.sleep(delay)` for pacing is safe.
  - `TestClient(app).stream("POST", "/stream", json=payload)` then `r.iter_lines()` yields the SSE lines; data lines start with `data:`.

## File Structure

```
demo/__init__.py            # Task 1 — makes `demo` importable for tests
demo/kit.toml               # Task 1 — the visually-rich demo component kit
demo/app.py                 # Task 1 — FastAPI app: /, /examples, POST /stream, example registry
demo/index.html             # Task 2 — single-file renderer + examples UI + paste panel
tests/test_demo_stream.py   # Task 1 — TestClient: stream sequence + validation 400s
pyproject.toml              # Task 1 — [demo] extra; pythonpath; Task 3 — version 0.3.0
README.md                   # Task 3 — demo run instructions
src/genui_grammar/__init__.py  # Task 3 — version bump 0.3.0
```

---

### Task 1: Demo backend (kit, FastAPI app, streaming, examples) + `[demo]` extra + stream tests

**Files:**
- Create: `demo/__init__.py` (empty), `demo/kit.toml`, `demo/app.py`, `tests/test_demo_stream.py`
- Modify: `pyproject.toml` (add `demo` extra; add `"."` to pythonpath so `demo` imports in tests)

**Interfaces:**
- Produces: `demo.app:app` (FastAPI), `demo.app.DEMO_KIT` (Manifest), `demo.app.EXAMPLES` (dict[str, tree]).
- Endpoints: `GET /` (HTML), `GET /examples` (`{"examples": [...]}`), `POST /stream` (SSE; body `{example?, manifest?, tree?, delay_ms=40}`).

- [ ] **Step 1: Create the demo kit and package marker**

Create `demo/__init__.py` (empty file).

Create `demo/kit.toml`:

```toml
max_depth = 4

[components.Card]
props.children = { type = "children" }
props.title = { type = "string", required = false }

[components.Heading]
props.text = { type = "string" }

[components.Text]
props.text = { type = "string" }

[components.Button]
props.label = { type = "string" }
props.variant = { type = "enum", values = ["primary", "secondary", "ghost"], required = false }

[components.Badge]
props.text = { type = "string" }
props.tone = { type = "enum", values = ["neutral", "success", "warning"], required = false }

[components.BarChart]
props.children = { type = "children" }
props.title = { type = "string", required = false }

[components.Bar]
props.value = { type = "number" }
props.label = { type = "string", required = false }
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_demo_stream.py`:

```python
import json
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("tiktoken")

from fastapi.testclient import TestClient
from demo.app import app, DEMO_KIT, EXAMPLES
from genui_grammar.types import PropKind

client = TestClient(app)


def _assert_renderable(node):
    assert isinstance(node, dict)
    t = node.get("type")
    assert t is not None
    if t == "__skeleton":
        return
    comp = DEMO_KIT.get(t)
    assert comp is not None, f"unknown type {t}"
    valid = {p.name for p in comp.props}
    for key in node:
        if key in ("type", "__partial"):
            continue
        assert key in valid, f"prop {key} invalid for {t}"
    for prop in comp.props:
        if prop.kind is PropKind.CHILDREN and prop.name in node:
            for child in node[prop.name]:
                _assert_renderable(child)


def _stream(payload):
    trees = []
    with client.stream("POST", "/stream", json=payload) as r:
        assert r.status_code == 200, r.read()
        for line in r.iter_lines():
            if line.startswith("data:"):
                body = line[len("data:"):].strip()
                if body and body != "{}":
                    trees.append(json.loads(body))
    return trees


def test_example_streams_from_skeleton_to_full_tree():
    trees = _stream({"example": "product", "delay_ms": 0})
    assert trees, "no events streamed"
    assert trees[0] == {"type": "__skeleton"}
    assert trees[-1] == EXAMPLES["product"]  # final event is the exact full tree, no __partial


def test_every_streamed_event_is_renderable():
    for name in EXAMPLES:
        for tree in _stream({"example": name, "delay_ms": 0}):
            _assert_renderable(tree)


def test_unknown_example_is_404():
    r = client.post("/stream", json={"example": "nope", "delay_ms": 0})
    assert r.status_code == 404


def test_paste_your_own_streams():
    manifest = (
        'max_depth = 2\n'
        '[components.Note]\n'
        'props.text = { type = "string" }\n'
    )
    trees = _stream({"manifest": manifest, "tree": {"type": "Note", "text": "hi"}, "delay_ms": 0})
    assert trees[-1] == {"type": "Note", "text": "hi"}


def test_paste_invalid_tree_is_400():
    manifest = (
        'max_depth = 2\n'
        '[components.Note]\n'
        'props.text = { type = "string" }\n'
    )
    r = client.post("/stream", json={"manifest": manifest, "tree": {"type": "Nope"}, "delay_ms": 0})
    assert r.status_code == 400


def test_examples_listing():
    r = client.get("/examples")
    assert r.status_code == 200
    assert set(r.json()["examples"]) == set(EXAMPLES)
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_demo_stream.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'demo.app'` (and possibly `No module named 'demo'` until pythonpath is set in Step 5).

- [ ] **Step 4: Implement the backend**

Create `demo/app.py`:

```python
"""genui-grammar streaming demo backend. Run: uvicorn demo.app:app --reload
Requires the 'demo' extra: pip install 'genui-grammar[demo]'.
"""

import json
import time
from pathlib import Path

import tiktoken
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.canonical import serialize
from genui_grammar.partial import parse_partial

HERE = Path(__file__).parent
DEMO_KIT = load_manifest(HERE / "kit.toml")
_ENC = tiktoken.get_encoding("gpt2")

EXAMPLES = {
    "product": {
        "type": "Card",
        "children": [
            {"type": "Badge", "text": "New", "tone": "success"},
            {"type": "Heading", "text": "Aurora Headphones"},
            {"type": "Text", "text": "Wireless, 40h battery, active noise cancelling."},
            {"type": "Button", "label": "Add to cart", "variant": "primary"},
        ],
        "title": "Featured",
    },
    "dashboard": {
        "type": "Card",
        "children": [
            {"type": "Heading", "text": "Weekly signups"},
            {
                "type": "BarChart",
                "children": [
                    {"type": "Bar", "value": 12, "label": "Mon"},
                    {"type": "Bar", "value": 19, "label": "Tue"},
                    {"type": "Bar", "value": 7, "label": "Wed"},
                    {"type": "Bar", "value": 23, "label": "Thu"},
                    {"type": "Bar", "value": 15, "label": "Fri"},
                ],
                "title": "Last 5 days",
            },
        ],
        "title": "Analytics",
    },
    "nested": {
        "type": "Card",
        "children": [
            {"type": "Heading", "text": "Order summary"},
            {
                "type": "Card",
                "children": [
                    {"type": "Text", "text": "2x Aurora Headphones"},
                    {"type": "Badge", "text": "In stock", "tone": "success"},
                ],
            },
            {"type": "Button", "label": "Checkout", "variant": "primary"},
        ],
        "title": "Cart",
    },
}

app = FastAPI(title="genui-grammar streaming demo")


class StreamRequest(BaseModel):
    example: str | None = None
    manifest: str | None = None
    tree: dict | None = None
    delay_ms: int = 40


def _resolve(req: StreamRequest):
    if req.example is not None:
        if req.example not in EXAMPLES:
            raise HTTPException(status_code=404, detail=f"unknown example {req.example!r}")
        return DEMO_KIT, EXAMPLES[req.example]
    if req.manifest is not None and req.tree is not None:
        try:
            manifest = loads_manifest(req.manifest)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid manifest: {exc}")
        try:
            serialize(req.tree, manifest)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid tree for manifest: {exc}")
        return manifest, req.tree
    raise HTTPException(status_code=400, detail="provide 'example' or both 'manifest' and 'tree'")


def _sse(obj) -> str:
    return f"data: {json.dumps(obj)}\n\n"


@app.get("/")
def index():
    return FileResponse(HERE / "index.html")


@app.get("/examples")
def examples():
    return {"examples": list(EXAMPLES.keys())}


@app.post("/stream")
def stream(req: StreamRequest):
    manifest, tree = _resolve(req)
    full = serialize(tree, manifest)
    token_ids = _ENC.encode(full)
    delay = max(0, req.delay_ms) / 1000.0

    def gen():
        yield _sse(parse_partial("", manifest))
        acc = b""
        for tid in token_ids:
            acc += _ENC.decode_single_token_bytes(tid)
            yield _sse(parse_partial(acc.decode("utf-8", "ignore"), manifest))
            if delay:
                time.sleep(delay)
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
```

- [ ] **Step 5: Add the `[demo]` extra and demo pythonpath**

In `pyproject.toml`:
- Under `[project.optional-dependencies]`, add: `demo = ["fastapi>=0.110", "uvicorn>=0.29", "llguidance>=1.7", "tiktoken>=0.7"]`
- In `[tool.pytest.ini_options]`, change `pythonpath = ["src"]` to `pythonpath = ["src", "."]` so the `demo` package imports in tests.

- [ ] **Step 6: Run the test to verify it passes**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_demo_stream.py -v`
Expected: PASS (6 passed). The stream begins with a skeleton and ends with the exact full tree; every event is renderable; bad input yields 404/400.

- [ ] **Step 7: Commit**

```bash
git add demo/__init__.py demo/kit.toml demo/app.py tests/test_demo_stream.py pyproject.toml
git -c commit.gpgsign=false commit -m "feat: demo backend - SSE token-replay streaming + examples + paste validation"
```

---

### Task 2: Single-file frontend renderer (`demo/index.html`)

**Files:**
- Create: `demo/index.html`

**Interfaces:**
- Consumes: `GET /examples`, `POST /stream` (SSE) from Task 1.

NOTE: this is visual eye-candy; it is verified by a markers smoke test (Task 3 covers `GET /` serving it) and by manual/recorded inspection, not by DOM unit tests. Build the renderer to handle every demo-kit component plus `__skeleton` and `__partial`.

- [ ] **Step 1: Create the frontend file**

Create `demo/index.html`:

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>genui-grammar streaming demo</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, Segoe UI, Roboto, sans-serif;
         background: #0d1117; color: #e6edf3; }
  header { padding: 18px 24px; border-bottom: 1px solid #21262d; }
  header h1 { margin: 0; font-size: 18px; }
  header p { margin: 4px 0 0; color: #8b949e; font-size: 13px; }
  main { display: grid; grid-template-columns: 320px 1fr; gap: 0; min-height: calc(100vh - 70px); }
  .side { padding: 18px; border-right: 1px solid #21262d; }
  .side h2 { font-size: 12px; text-transform: uppercase; letter-spacing: .06em; color: #8b949e; }
  .ex { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }
  .ex button { background: #21262d; color: #e6edf3; border: 1px solid #30363d;
               border-radius: 6px; padding: 6px 10px; cursor: pointer; font-size: 13px; }
  .ex button:hover { border-color: #58a6ff; }
  textarea { width: 100%; background: #010409; color: #e6edf3; border: 1px solid #30363d;
             border-radius: 6px; padding: 8px; font-family: ui-monospace, monospace; font-size: 12px; }
  .run { margin-top: 8px; width: 100%; background: #238636; color: #fff; border: 0;
         border-radius: 6px; padding: 9px; cursor: pointer; font-size: 14px; }
  .stage { padding: 32px; }
  .err { color: #ff7b72; font-family: ui-monospace, monospace; white-space: pre-wrap; }

  .card { background: #161b22; border: 1px solid #30363d; border-radius: 10px;
          padding: 16px; margin: 10px 0; }
  .card-title { font-size: 11px; text-transform: uppercase; letter-spacing: .06em;
                color: #8b949e; margin-bottom: 8px; }
  .heading { font-size: 20px; font-weight: 700; margin: 6px 0; }
  .text { color: #c9d1d9; margin: 6px 0; }
  .btn { display: inline-block; border-radius: 6px; padding: 8px 14px; font-size: 14px;
         border: 1px solid #30363d; margin-top: 6px; }
  .btn.primary { background: #238636; border-color: #238636; color: #fff; }
  .btn.secondary { background: #21262d; }
  .btn.ghost { background: transparent; }
  .badge { display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: 12px;
           border: 1px solid #30363d; margin: 2px 4px 2px 0; }
  .badge.success { background: #1a3326; border-color: #238636; color: #57d97e; }
  .badge.warning { background: #3a2d10; border-color: #9e6a03; color: #e3b341; }
  .bars { display: flex; align-items: flex-end; gap: 10px; height: 140px; margin-top: 10px; }
  .bar { width: 36px; background: linear-gradient(#58a6ff, #1f6feb); border-radius: 4px 4px 0 0;
         display: flex; flex-direction: column; justify-content: flex-end; }
  .bar span { font-size: 11px; color: #8b949e; text-align: center; margin-top: 4px; }

  .skeleton { background: linear-gradient(90deg, #161b22 25%, #21262d 50%, #161b22 75%);
              background-size: 200% 100%; animation: sh 1.1s infinite; border-radius: 6px;
              height: 16px; min-width: 80px; margin: 6px 0; }
  @keyframes sh { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
</style>
</head>
<body>
<header>
  <h1>genui-grammar &mdash; streaming render</h1>
  <p>The same parse_partial that guards your generation, assembling a UI token by token. Never broken mid-stream.</p>
</header>
<main>
  <div class="side">
    <h2>Examples</h2>
    <div class="ex" id="examples"></div>
    <h2>Paste your own</h2>
    <textarea id="manifest" rows="7" placeholder="manifest TOML"></textarea>
    <textarea id="tree" rows="6" placeholder='tree JSON, e.g. {"type":"Card","children":[]}'></textarea>
    <button class="run" id="run">Stream</button>
  </div>
  <div class="stage" id="stage"></div>
</main>
<script>
const stage = document.getElementById("stage");

function render(node) {
  if (!node || typeof node !== "object") return document.createComment("");
  const t = node.type;
  if (t === "__skeleton") { const d = document.createElement("div"); d.className = "skeleton"; return d; }
  const kids = (node.children || []).map(render);
  switch (t) {
    case "Card": {
      const el = document.createElement("div"); el.className = "card";
      if (node.title) { const h = document.createElement("div"); h.className = "card-title"; h.textContent = node.title; el.appendChild(h); }
      kids.forEach(k => el.appendChild(k));
      if (node.__partial && !node.title) el.appendChild(skel()); return el;
    }
    case "Heading": { const el = document.createElement("div"); el.className = "heading"; el.textContent = node.text ?? ""; if (node.__partial) el.appendChild(skel()); return el; }
    case "Text": { const el = document.createElement("div"); el.className = "text"; el.textContent = node.text ?? ""; if (node.__partial) el.appendChild(skel()); return el; }
    case "Button": { const el = document.createElement("div"); el.className = "btn " + (node.variant || "secondary"); el.textContent = node.label ?? ""; return el; }
    case "Badge": { const el = document.createElement("span"); el.className = "badge " + (node.tone || "neutral"); el.textContent = node.text ?? ""; return el; }
    case "BarChart": {
      const el = document.createElement("div"); el.className = "card";
      if (node.title) { const h = document.createElement("div"); h.className = "card-title"; h.textContent = node.title; el.appendChild(h); }
      const bars = document.createElement("div"); bars.className = "bars";
      const vals = (node.children || []).map(c => c.value || 0); const max = Math.max(1, ...vals);
      (node.children || []).forEach(c => {
        const b = document.createElement("div"); b.className = "bar";
        b.style.height = (12 + 88 * ((c.value || 0) / max)) + "%";
        const s = document.createElement("span"); s.textContent = c.label || ""; b.appendChild(s);
        bars.appendChild(b);
      });
      el.appendChild(bars); return el;
    }
    case "Bar": { const el = document.createElement("div"); el.className = "text"; el.textContent = (node.label || "") + ": " + (node.value ?? ""); return el; }
    default: return skel();
  }
}
function skel() { const d = document.createElement("div"); d.className = "skeleton"; return d; }

async function streamPayload(payload) {
  stage.innerHTML = "";
  let resp;
  try { resp = await fetch("/stream", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }); }
  catch (e) { stage.innerHTML = '<div class="err">' + e + '</div>'; return; }
  if (!resp.ok) { const t = await resp.text(); stage.innerHTML = '<div class="err">' + resp.status + ' ' + t + '</div>'; return; }
  const reader = resp.body.getReader(); const dec = new TextDecoder(); let buf = "";
  while (true) {
    const { value, done } = await reader.read(); if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
      const line = chunk.split("\n").find(l => l.startsWith("data:"));
      if (!line) continue;
      const body = line.slice(5).trim();
      if (!body || body === "{}") continue;
      try { const tree = JSON.parse(body); stage.replaceChildren(render(tree)); } catch (e) {}
    }
  }
}

async function loadExamples() {
  const box = document.getElementById("examples");
  try {
    const names = (await (await fetch("/examples")).json()).examples;
    names.forEach(n => { const b = document.createElement("button"); b.textContent = n; b.onclick = () => streamPayload({ example: n, delay_ms: 45 }); box.appendChild(b); });
    if (names[0]) streamPayload({ example: names[0], delay_ms: 45 });
  } catch (e) {}
}
document.getElementById("run").onclick = () => {
  let tree; try { tree = JSON.parse(document.getElementById("tree").value); }
  catch (e) { stage.innerHTML = '<div class="err">tree is not valid JSON</div>'; return; }
  streamPayload({ manifest: document.getElementById("manifest").value, tree, delay_ms: 45 });
};
loadExamples();
</script>
</body>
</html>
```

- [ ] **Step 2: Manually verify the file is well-formed (no test framework for HTML)**

Run: `/home/pjsump/genui-grammar/.venv/bin/python -c "import pathlib, html.parser as h; 
class P(h.HTMLParser): pass
P().feed(pathlib.Path('demo/index.html').read_text()); print('html parses, bytes:', len(pathlib.Path('demo/index.html').read_text()))"`
Expected: prints `html parses, bytes: <n>` with no exception. (This only confirms the HTML is parseable; the visual behavior is verified in Task 3 by running the server.)

- [ ] **Step 3: Commit**

```bash
git add demo/index.html
git -c commit.gpgsign=false commit -m "feat: single-file streaming-render frontend with skeleton placeholders"
```

---

### Task 3: README demo section, v0.3 bump, and live-server verification

**Files:**
- Modify: `README.md`, `pyproject.toml` (version), `src/genui_grammar/__init__.py` (version)
- Create: `tests/test_demo_index.py`

**Interfaces:**
- Consumes: `demo.app:app`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_demo_index.py`:

```python
import importlib
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("tiktoken")

from fastapi.testclient import TestClient
from demo.app import app

client = TestClient(app)


def test_index_serves_html_with_renderer_markers():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    body = r.text
    assert "streaming render" in body
    assert 'id="examples"' in body
    assert "/stream" in body  # the frontend posts to the stream endpoint


def test_version_is_0_3_0():
    import genui_grammar
    importlib.reload(genui_grammar)
    assert genui_grammar.__version__ == "0.3.0"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_demo_index.py -v`
Expected: FAIL on `test_version_is_0_3_0` (version is still `0.2.0`); the index test should already pass.

- [ ] **Step 3: Bump version (both places) and the public-api test**

- `pyproject.toml`: set `version = "0.3.0"`.
- `src/genui_grammar/__init__.py`: set `__version__ = "0.3.0"`.
- `tests/test_public_api.py`: update the version assertion to `"0.3.0"` (it tracks the package version).

- [ ] **Step 4: Add the demo section to the README (no em dashes)**

Append to `README.md`:

```markdown
## Demo: watch a UI assemble live (optional)

    pip install "genui-grammar[demo]"
    uvicorn demo.app:app --reload

Open http://127.0.0.1:8000. Pick an example or paste your own kit and tree, and watch the
component tree build token by token. Every frame is produced by the library's parse_partial,
so the UI is renderable at every step and never flashes broken. The stream is a deterministic
replay (no model, no GPU), which is exactly what makes it recordable.
```

Update the Status line to: `v0.3: pure-Python core, optional llguidance engine adapter, and a streaming-render demo. Bindings and the standard-import adapter are on the roadmap.`

- [ ] **Step 5: Run the tests and the full suite**

Run: `/home/pjsump/genui-grammar/.venv/bin/pytest tests/test_demo_index.py -v`
Expected: PASS (2 passed).
Run: `/home/pjsump/genui-grammar/.venv/bin/pytest -q`
Expected: all tests pass (P1 + P2 + demo tests).

- [ ] **Step 6: Live-server end-to-end verification**

Start the server in the background and curl the stream to prove it works outside TestClient:

```bash
/home/pjsump/genui-grammar/.venv/bin/uvicorn demo.app:app --port 8137 &
SERVER_PID=$!
sleep 2
curl -s http://127.0.0.1:8137/ | grep -c "streaming render"
curl -s -N -X POST http://127.0.0.1:8137/stream -H "Content-Type: application/json" -d '{"example":"product","delay_ms":0}' | grep -c "^data:"
kill $SERVER_PID
```
Expected: the first grep prints `1` (index served); the second prints a count greater than `1` (multiple SSE data events streamed). Record the output in the report.

- [ ] **Step 7: Commit**

```bash
git add README.md pyproject.toml src/genui_grammar/__init__.py tests/test_public_api.py tests/test_demo_index.py
git -c commit.gpgsign=false commit -m "feat: v0.3 demo docs, version bump, index + live-server verification"
```

---

## Self-Review

**Spec coverage (P3 scope from the design doc):**
- FastAPI SSE endpoint -> Task 1 (`POST /stream`).
- Minimal React/JS renderer, UI assembles live, never broken -> Task 2 (`index.html`, skeletons for `__skeleton`/`__partial`).
- Replay-driven, deterministic, no model -> Task 1 (tiktoken token replay through `parse_partial`).
- Paste-a-manifest playground (minimal) pulled forward -> Task 1 (paste path + validation) + Task 2 (paste panel).
- Curated examples -> Task 1 (`EXAMPLES`) + Task 2 (examples bar).
- v0.3 + run instructions -> Task 3.
- Demo is the live W3 proof -> Task 1 test asserts every event is renderable and the final event equals the full tree.

**Placeholder scan:** none; all code (backend, frontend, tests) is complete. The frontend is intentionally verified by markers + manual/recorded inspection (stated in Task 2), not DOM unit tests, because it is throwaway visual eye-candy.

**Type consistency:** `demo.app:app`, `DEMO_KIT`, `EXAMPLES`, the `StreamRequest` fields (`example`, `manifest`, `tree`, `delay_ms`), and the SSE `data:` framing are used identically across tasks and tests. Library functions `serialize`, `parse_partial`, `load_manifest`, `loads_manifest` are unchanged P1 functions.

**Isolation:** the demo imports the library, never the reverse; `import genui_grammar` is unaffected; demo deps are an optional `[demo]` extra; the only library-source change is the version string.
```
