# genui-grammar — Design Spec

**Date:** 2026-06-29
**Status:** Approved design, pre-implementation
**Primary goal:** Real adoption (a generative-UI constrained-decoding library people actually install and use)

## Problem

Generative UI is, underneath, a constrained-decoding / structured-output problem: the model must emit a valid, renderable component tree (A2UI, Open-JSON-UI, MCP Apps all describe UI as structured JSON). Existing tools either (a) constrain to a published JSON schema with a generic engine (already solved, no wedge), or (b) validate/repair after generation (UI can flash broken mid-stream). Neither guarantees *kit-aware* validity or *streaming partial-render* validity.

## What it is

`genui-grammar` compiles a UI component kit into a compact, recursive, kit-aware grammar so that any LLM constrained by it (via llguidance) can **only** emit a component tree valid for that kit, **and** emits it such that **every streamed prefix is a renderable partial tree**.

## Wedge (the defensible claims)

- **W1 — kit-aware validity.** The model cannot name an unregistered component, give a component a prop that belongs to another, or violate a prop's enum/type. Enforced structurally by the grammar, not post-hoc validation.
- **W2 — recursive/depth-bounded trees.** A UI is a recursive component tree; the grammar expresses recursion natively and bounds depth (compactness + no runaway nesting). Falls out of doing W1 right.
- **W3 — streaming partial-render validity.** At any token boundary, the partial output normalizes to a valid, renderable tree (unfinished nodes become typed skeletons). UIs build live and never flash broken.
- **W4 — semantic cross-references (e.g. submit-handler ids must resolve).** Explicitly **cut from v1** (YAGNI; pure constrained decoding can't guarantee it cheaply).

Anti-slop discipline: a thin "constrain to the A2UI schema" wrapper is already solved by llguidance/outlines/xgrammar and would be dismissed. The novelty is in compact recursive *compilation* (W1/W2) and the *partial-render property* (W3), backed by a measurable benchmark vs the flat-schema baseline.

## Key decisions

| Decision | Choice | Rationale |
|---|---|---|
| Wedge | W1 + W3 (W2 free, W4 cut) | Defensible + demoable; W4 is a months-long research sink |
| Engine | Delegate token-masking to **llguidance** | Don't reimplement a decoder; interoperate with the engine in vLLM/llama.cpp |
| v1 target schema | Own minimal kit now; A2UI / MCP-Apps **import adapter** as roadmap (option C) | Protects the hard core-build from a moving external spec; keeps "real hosts" story credible |
| Success metric | **Real adoption** | User's explicit choice; shapes Python-first + bindings + playground + docs |
| Language | **Python-first; Rust core as a later arc** (same API, `outlines-core` playbook) | Adoption audience for constrained decoding is Python; Rust perf irrelevant at v1 scale (LLM is the bottleneck); Rust port becomes a second build-in-public + credibility moment |

## Architecture

Four layers, each independently shippable.

```
L4  Adapters & demo: A2UI/MCP-Apps import adapter (roadmap); TS/React streaming-render playground
L3  Bindings: Python is native (no FFI in v1). TS consumer for app-dev. (Shrinks under Python-first.)
L2  Partial-parser/normalizer [W3]: prefix bytes -> valid partial component tree (+ skeletons)
L1  Grammar compiler [W1, W2]: kit manifest -> compact recursive llguidance grammar
        | emits grammar
        v
   llguidance (token masking)  <- NOT reimplemented
```

The novel core is **L1 + L2** (pure functions). L3/L4 are the adoption surface and content engine.

### L1 — Grammar compiler

**Input: kit manifest** (JSON/TOML; a JSON-Schema *subset* — the restriction keeps the grammar compact):

```toml
[components.Button]
props.label   = { type = "string" }
props.variant = { type = "enum", values = ["primary","secondary","ghost"] }
props.onClick = { type = "action" }          # action-id string; no cross-ref check in v1 (W4 cut)

[components.Card]
props.title    = { type = "string" }
props.children = { type = "children" }        # recursive: array of any component node
```

**Output: compact recursive llguidance grammar.** Core choice: **one rule per component**, not a combinatorial `oneOf` over (components x props):

```
node        ::= button_node | card_node | chart_node
button_node ::= "{\"type\":\"Button\"" "," button_props "}"
button_props::= label_prop ("," variant_prop)? ("," onclick_prop)?      # ONLY Button's props -> W1
card_node   ::= "{\"type\":\"Card\",\"children\":[" ( node ("," node)* )? "]}"  # recursion -> W2
variant_prop::= "\"variant\":" ("\"primary\""|"\"secondary\""|"\"ghost\"")       # enum -> W1
```

- W1 falls out: a component's prop rule cannot contain another component's props or an out-of-enum value.
- W2 falls out: `card_node -> node -> card_node` is grammar recursion, bounded by a `max_depth` compiler option.
- Compactness: O(components + props), not combinatorial. This is the measurable README claim.

**Canonical serialization:** the grammar fixes key order (required props first, then optional in declared order) and disallows incidental whitespace. Tight grammar + L2 knows exactly what a valid prefix looks like.

### L2 — Partial-parser / normalizer (W3)

**Input:** byte prefix streamed so far (grammar-guaranteed to be a valid prefix of some complete tree) + manifest.
**Output:** always a renderable partial tree.

Streaming JSON parser tracking the open-node stack; at the cut point it closes the tree:
- known `type`, props incomplete -> emit with props-so-far + `__partial: true` (renderer skeletons the rest)
- cut inside a string -> emit the partial string
- `type` not yet emitted for an open slot -> emit a generic `__skeleton` node

Pure function of (prefix, manifest). Property: *for every prefix of every valid tree, returns a renderable tree.*

### Cross-layer seam

L1 and L2 both depend on a single `canonical_serialization` module, so they cannot drift about what valid bytes are. Disagreement is made structurally impossible and is tested (see Testing).

### End-to-end data flow

```
1. Dev writes manifest + registers matching React components in the renderer
2. Load:      L1.compile(manifest) -> grammar (cached)
3. Inference: app calls any llguidance-enabled engine (vLLM/llama.cpp) with grammar attached
              -> engine masks tokens -> only grammar-valid tokens sampled
4. Streaming: growing buffer -> L2.parse_partial(buffer, manifest) -> partial tree
              -> renderer mounts/updates -> user watches UI assemble live
5. Done:      final tree valid by construction; no post-hoc validation/repair
```

### L3 — Bindings

Single source of truth: `compile(manifest) -> grammar` and `parse_partial(prefix, manifest) -> tree`. Python-native in v1 (the constrained-decoding/vLLM audience is Python; no FFI). A TS consumer for the app-dev/CopilotKit/Tambo surface arrives in P4. Rust core (P6) sits behind the same Python API.

## Phasing (adoption-first; every phase ships something public)

| Phase | Ships | Artifact | ~Time | Flywheel role |
|---|---|---|---|---|
| P1 Python core | L1 + L2 proven vs synthetic streams (W3 property test); no model/GPU | `pip install genui-grammar` v0.1 + README + green W1/W2/W3 tests | ~2 wks | Artifact exists; adoption can start |
| P2 Real masking | llguidance integration + small-local-model test; canonical-serialization hardened | v0.2 + 30-line quickstart | ~1 wk | Proof it's real |
| P3 Demo + mini playground | FastAPI SSE -> minimal React renderer; UI assembles live; paste-a-manifest playground (minimal) | hosted/recordable demo | ~1 wk | Content engine for X campaign |
| P4 Meet devs where they are | Examples: vLLM-serving, CopilotKit/Tambo, Vercel AI SDK; benchmark vs flat-schema in README | v0.3 + docs site + examples | ~2-3 wks | The actual adoption push |
| P5 Standard reach | A2UI / MCP-Apps import adapter | v0.4 | ~1-2 wks | Expands addressable users |
| P6 Rust core (later arc) | Port L1/L2 to Rust behind same Python API; benchmark speedup | v1.0 + writeup | later | Credibility receipt on a used lib |

**Adoption levers (B lives or dies on these):** a hosted playground (pulled forward into P3, minimal form) to convert curiosity before friction; active distribution via the build-in-public X campaign, `awesome-generative-ui` lists, and the vLLM/CopilotKit/constrained-decoding communities. Adoption you don't seed doesn't happen.

**Motivation-cliff insurance:** disengaging after P3 (~4 weeks, the user's typical danger zone) still leaves a usable, installable library with a live demo — a real artifact, not a stalled repo. Nothing before P4 is left broken.

## Testing & correctness

Core is pure functions -> property-based + golden tests, fast, no GPU in CI.

- **W1:** golden `manifest -> grammar` snapshots; generative conformance — grammar **accepts every valid tree, rejects every invalid** (wrong prop / bad enum / unknown component / wrong type).
- **W2:** nesting up to `max_depth` accepted, beyond unrepresentable; compactness regression guard — grammar size ~linear in (#components + #props).
- **W3 (headline):** for every valid tree, for **every prefix**, `parse_partial` satisfies the renderable invariant (every node typed-or-`__skeleton`; every prop valid for its type; well-formed tree). Round-trip: `parse_partial(full) == tree` with zero partial flags.
- **Cross-layer seam:** generate valid trees -> serialize -> assert **grammar-accepted (L1)** AND **round-trips through parse_partial (L2)**. Makes "can't drift" a tested claim.
- **Integration (P2, slow/optional, local not CI):** prompt -> llguidance-constrained generation on a tiny model -> output parses to a valid tree.
- **Benchmark (P4, anti-slop receipt):** grammar size + decode tokens/sec vs the honest baseline (same kit as flat JSON Schema, same engine).

## Out of scope (v1)

- W4 semantic cross-reference constraints
- Reimplementing a constrained-decoding engine
- Rust core (deferred to P6)
- Full A2UI/MCP-Apps compatibility (import adapter is P5; not a v1 dependency)
- TS-native core (TS is a consumer in P4, not a reimplementation)
