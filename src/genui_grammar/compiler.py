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
