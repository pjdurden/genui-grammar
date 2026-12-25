import json

from .types import Component, Manifest, Prop, PropKind

# Exactly the string and number tokens of RFC 8259. [0-9] rather than \d, which
# also matches non-ASCII digits.
_STRING_TERMINAL = (
    r'STRING: /"([^"\\\x00-\x1f]|\\(["\\\/bfnrt]|u[0-9a-fA-F]{4}))*"/'
)
_NUMBER_TERMINAL = r"NUMBER: /-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?/"


def _lit(text: str) -> str:
    """Emit a Lark string-literal terminal matching exactly `text`."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("\x7f", "\\x7f")  # llguidance refuses a raw DEL
    return f'"{escaped}"'


def _prop_segment(prop: Prop, level: int) -> str:
    key = _lit(',' + json.dumps(prop.name) + ':')
    if prop.kind is PropKind.CHILDREN:
        if level == 0:
            return f'{key} {_lit("[]")}'
        child = f"node_{level - 1}"
        return f'{key} {_lit("[")} ({child} ({_lit(",")} {child})*)? {_lit("]")}'
    if prop.kind is PropKind.ENUM:
        # Raw UTF-8 is what canonical.serialize writes; the \u spelling is equal JSON.
        spellings = dict.fromkeys(
            json.dumps(v, ensure_ascii=ascii_only) for v in prop.values for ascii_only in (False, True)
        )
        opts = " | ".join(_lit(s) for s in spellings)
        return f"{key} ({opts})"
    if prop.kind in (PropKind.STRING, PropKind.ACTION):
        return f"{key} STRING"
    if prop.kind is PropKind.BOOL:
        return f'{key} ({_lit("true")} | {_lit("false")})'
    if prop.kind is PropKind.NUMBER:
        return f"{key} NUMBER"
    raise ValueError(f"unhandled prop kind {prop.kind}")


def _component_rule(comp: Component, level: int) -> str:
    segments = [_lit('{"type":' + json.dumps(comp.name))]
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
