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

# 1. Compile the grammar to constrain a decoder (see the engine section below for real masking).
grammar = compile_grammar(manifest)

# 2. Normalize any streamed prefix into a renderable partial tree.
parse_partial('{"type":"Button"', manifest)
# -> {"type": "Button", "__partial": True}
```

## Status

v0.3: pure-Python core, optional llguidance engine adapter, and a streaming-render demo. Bindings and the standard-import adapter are on the roadmap.

## Engine: real token masking (optional)

Install the engine extra (no model or GPU needed, just a tokenizer):

    pip install "genui-grammar[engine]"

```python
from genui_grammar import loads_manifest, serialize
from genui_grammar.engine import build_matcher, lltokenizer_from_tiktoken

kit = '''
max_depth = 2
[components.Button]
props.label = { type = "string" }
props.variant = { type = "enum", values = ["primary", "secondary"], required = false }
'''
manifest = loads_manifest(kit)

tok = lltokenizer_from_tiktoken("gpt2")
matcher = build_matcher(manifest, tok)

# A valid component tree is accepted token by token by the real engine.
toks = tok.tokenize_str(serialize({"type": "Button", "label": "Buy"}, manifest))
assert matcher.validate_tokens(toks) == len(toks)
```

The same grammar that masks here is the one a server hands to vLLM or llama.cpp through llguidance, so the UI a model emits is valid by construction.

## Demo: watch a UI assemble live (optional)

From a checkout of the repo:

    pip install -e ".[demo]"
    uvicorn demo.app:app --reload

Open http://127.0.0.1:8000. Pick an example or paste your own kit and tree, and watch the
component tree build token by token. Every frame is produced by the library's parse_partial,
so the UI is renderable at every step and never flashes broken. The stream is a deterministic
replay (no model, no GPU), which is exactly what makes it recordable.

## Publishing

Commits may be created locally unsigned (for example by tooling without the signing key). Sign
every commit, then push the full-stack branch as main to a new GitHub repo:

    # 1. Sign all commits in history (commit.gpgsign is already enabled)
    git rebase --root --exec 'git commit --amend --no-edit -S'

    # 2. Make the current full-stack branch the main line
    git branch -M main

    # 3. Create the GitHub repo and push (requires an authenticated gh CLI)
    gh repo create genui-grammar --public --source=. --remote=origin --push

To add the remote by hand instead of using gh:

    git remote add origin git@github.com:<you>/genui-grammar.git
    git push -u origin main
