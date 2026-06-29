"""genui-grammar streaming demo backend. Run: uvicorn demo.app:app --reload
Requires the 'demo' extra: pip install 'genui-grammar[demo]'.
"""

import json
import time
from pathlib import Path

import tiktoken
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from lark import Lark
from pydantic import BaseModel

from genui_grammar.manifest import load_manifest, loads_manifest
from genui_grammar.canonical import serialize
from genui_grammar.compiler import compile_grammar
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
        if len(req.manifest) > 20000 or len(json.dumps(req.tree)) > 20000:
            raise HTTPException(status_code=413, detail="manifest or tree too large")
        try:
            manifest = loads_manifest(req.manifest)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid manifest: {exc}")
        try:
            serialize(req.tree, manifest)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid tree for manifest: {exc}")
        try:
            grammar = compile_grammar(manifest)
            Lark(grammar, parser="earley", lexer="dynamic_complete").parse(serialize(req.tree, manifest))
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"tree is not valid for this kit: {exc}")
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
