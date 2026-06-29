"""Optional llguidance engine adapter. Import explicitly:
    from genui_grammar.engine import build_matcher
Requires the 'engine' extra: pip install 'genui-grammar[engine]'.
"""

from .compiler import compile_grammar
from .types import Manifest

_EXTRA_HINT = (
    "genui-grammar engine features require the 'engine' extra: "
    "pip install 'genui-grammar[engine]'"
)


def _require_llguidance():
    try:
        import llguidance
    except ImportError as exc:  # exercised via test_engine_missing_extra_raises
        raise ImportError(_EXTRA_HINT) from exc
    return llguidance


def validate_engine_grammar(manifest: Manifest) -> list[str]:
    """Validate the manifest's compiled grammar in the llguidance engine.

    Returns an empty list when the grammar is engine-valid, otherwise a
    single-element list with the engine's error string.
    """
    llg = _require_llguidance()
    error = llg.LLMatcher.validate_grammar(compile_grammar(manifest))
    return [error] if error else []


def grammar_for_engine(manifest: Manifest):
    """Return the llguidance grammar spec built from the manifest's Lark grammar."""
    llg = _require_llguidance()
    return llg.LLMatcher.grammar_from_lark(compile_grammar(manifest))


def build_matcher(manifest: Manifest, tokenizer):
    """Build an llguidance LLMatcher that masks tokens to the manifest's grammar.

    `tokenizer` must be an llguidance LLTokenizer (see lltokenizer_from_tiktoken).
    The returned matcher is stateful; build a fresh one per validation.
    """
    llg = _require_llguidance()
    return llg.LLMatcher(tokenizer, grammar_for_engine(manifest))


def lltokenizer_from_tiktoken(encoding_name: str = "gpt2"):
    """Build a model-free LLTokenizer from a tiktoken encoding.

    Requires the 'engine' extra (tiktoken). Downloads the encoding vocab on
    first use.
    """
    _require_llguidance()
    try:
        import tiktoken
        from llguidance.tiktoken import lltokenizer_from_encoding
    except ImportError as exc:
        raise ImportError(_EXTRA_HINT) from exc
    return lltokenizer_from_encoding(tiktoken.get_encoding(encoding_name))
