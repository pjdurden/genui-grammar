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
