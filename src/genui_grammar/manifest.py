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
