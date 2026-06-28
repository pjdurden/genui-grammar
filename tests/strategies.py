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
