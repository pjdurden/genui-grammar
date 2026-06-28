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
