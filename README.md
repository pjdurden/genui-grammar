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
