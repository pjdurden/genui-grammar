import json
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("tiktoken")
pytest.importorskip("lark")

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


def test_paste_out_of_enum_value_is_400():
    manifest = (
        'max_depth = 1\n'
        '[components.Tag]\n'
        'props.kind = { type = "enum", values = ["a", "b"] }\n'
    )
    r = client.post("/stream", json={"manifest": manifest, "tree": {"type": "Tag", "kind": "z"}, "delay_ms": 0})
    assert r.status_code == 400


def test_paste_missing_required_prop_is_400():
    manifest = (
        'max_depth = 1\n'
        '[components.Tag]\n'
        'props.kind = { type = "string" }\n'
    )
    r = client.post("/stream", json={"manifest": manifest, "tree": {"type": "Tag"}, "delay_ms": 0})
    assert r.status_code == 400
