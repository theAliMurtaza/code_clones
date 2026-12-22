"""
classifier.py
Determines the clone type (Type-1 through Type-4) for a pair of
code fragments given their GraphCodeBERT embeddings and tokens.

Classification taxonomy:
  Type-1: Token similarity ≥ TYPE1_TOKEN_SIM (exact copy / whitespace/comment only)
  Type-2: Sem ≥ TYPE2_SEM_SIM AND tok ≥ TYPE2_TOK_SIM (structurally same, renamed)
  Type-3: Sem ≥ TYPE3_SEM_SIM AND tok ≥ TYPE3_TOK_SIM (near-miss — syntactic overlap)
  Type-4: Cross-language OR tok < TYPE3_TOK_SIM (pure semantic clone — different syntax)
  None:   Sem < threshold (not a clone)

Each threshold is configurable via settings.
"""

from __future__ import annotations
import re
import difflib
import io
import keyword
import tokenize
import textwrap
import logging
from collections import Counter
from dataclasses import dataclass
from typing import Optional

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from config import get_settings
from fragmenter import Fragment

logger   = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class CloneResult:
    clone_type:     str         # "Type-1" … "Type-4"
    similarity:     float       # cosine similarity of embeddings
    token_sim:      float       # difflib token ratio
    description:    str
    cross_language: bool


# ── Similarity helpers ────────────────────────────────────────────────
def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two 1-D vectors."""
    return float(cosine_similarity(a.reshape(1, -1), b.reshape(1, -1))[0][0])


def _normalise(code: str) -> str:
    """Strip whitespace and lower-case for token comparison."""
    return re.sub(r'\s+', ' ', code.strip().lower())


_JAVA_TOKEN = re.compile(
    r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|'
    r'\b\d+(?:\.\d+)?\b|[A-Za-z_$][\w$]*|>>>?=?|<<=?|==|!=|<=|>=|&&|\|\||'
    r'\+\+|--|\*\*|//|[-+*/%&|^]=|->|\S'
)


def code_tokens(code: str, language: str = "python") -> list[str]:
    """Keep operators, literals and case; ignore comments and formatting only."""
    if language == "python":
        try:
            ignored = {tokenize.COMMENT, tokenize.NL,
                       tokenize.ENDMARKER}
            return [('INDENT' if t.type == tokenize.INDENT else
                     'DEDENT' if t.type == tokenize.DEDENT else
                     'NEWLINE' if t.type == tokenize.NEWLINE else t.string)
                    for t in tokenize.generate_tokens(io.StringIO(textwrap.dedent(code)).readline)
                    if t.type not in ignored and (t.string.strip() or t.type in (tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE))]
        except (tokenize.TokenError, IndentationError):
            pass
    return [t for t in _JAVA_TOKEN.findall(code)
            if not t.startswith(("//", "/*"))]


def token_similarity(code_a: str, code_b: str, language: str = "python") -> float:
    """
    difflib SequenceMatcher ratio on token lists.
    Tokens are split on word boundaries after normalisation.
    """
    tokens_a = code_tokens(code_a, language)
    tokens_b = code_tokens(code_b, language)
    if not tokens_a or not tokens_b:
        return 0.0
    return difflib.SequenceMatcher(None, tokens_a, tokens_b, autojunk=False).ratio()


KEYWORDS = {
    'def', 'return', 'if', 'else', 'elif', 'while', 'for', 'in', 'class',
    'try', 'except', 'finally', 'with', 'as', 'import', 'from', 'pass',
    'break', 'continue', 'and', 'or', 'not', 'is', 'lambda', 'yield',
    'public', 'private', 'protected', 'static', 'void', 'int', 'float',
    'double', 'boolean', 'char', 'interface', 'extends',
    'implements', 'new', 'this', 'super', 'null', 'true', 'false'
}


KEYWORDS.update(keyword.kwlist)
KEYWORDS.update({'INDENT', 'DEDENT', 'NEWLINE'})
KEYWORDS.update({'byte', 'short', 'long', 'final', 'abstract', 'synchronized',
                 'throws', 'throw', 'catch', 'switch', 'case', 'default',
                 'package', 'instanceof', 'enum', 'assert', 'do'})
KEYWORDS.update({'auto', 'break', 'case', 'char', 'const', 'continue', 'default',
                 'do', 'double', 'else', 'enum', 'extern', 'float', 'for', 'goto',
                 'if', 'inline', 'int', 'long', 'register', 'restrict', 'return',
                 'short', 'signed', 'sizeof', 'static', 'struct', 'switch',
                 'typedef', 'union', 'unsigned', 'void', 'volatile', 'while',
                 '_Bool', '_Complex', '_Imaginary', 'NULL', 'true', 'false'})


def parameterize_tokens(code: str, language: str = "python") -> list[str]:
    tokens = code_tokens(code, language)
    param_tokens = []
    id_map = {}
    for tok in tokens:
        if tok in KEYWORDS:
            param_tokens.append(tok)
        elif tok[0].isdigit() or tok.startswith(('"', "'")):
            param_tokens.append('LITERAL')
        elif tok.isidentifier() or re.fullmatch(r'[A-Za-z_$][\w$]*', tok):
            if tok not in id_map:
                id_map[tok] = f'ID_{len(id_map)}'
            param_tokens.append(id_map[tok])
        else:
            param_tokens.append(tok)
    return param_tokens


def parameterized_token_similarity(code_a: str, code_b: str) -> float:
    """
    Computes token similarity after normalizing identifier names (parameterization).
    Identical AST/syntax structures with renamed variables achieve high score.
    """
    pt_a = parameterize_tokens(code_a)
    pt_b = parameterize_tokens(code_b)
    if not pt_a or not pt_b:
        return 0.0
    return difflib.SequenceMatcher(None, pt_a, pt_b).ratio()


PYTHON_BUILTINS = frozenset({
    'abs', 'all', 'any', 'ascii', 'bin', 'bool', 'bytearray', 'bytes', 'callable',
    'chr', 'dict', 'divmod', 'enumerate', 'filter', 'float', 'format', 'frozenset',
    'getattr', 'hasattr', 'hash', 'hex', 'int', 'isinstance', 'issubclass', 'iter',
    'len', 'list', 'map', 'max', 'min', 'next', 'oct', 'ord', 'pow', 'print',
    'range', 'repr', 'reversed', 'round', 'set', 'slice', 'sorted', 'str', 'sum',
    'tuple', 'type', 'zip',
})


def near_miss_tokens(tokens, parameterized):
    # Type-2 already handles literal-only changes. For near misses retain literal
    # values, standard built-in calls (min/max/sum/len/all/any), and attribute/method
    # names after '.' (.index vs .remove) so distinct operations do not collide as Type-3.
    result = []
    for idx, (original, normalized) in enumerate(zip(tokens, parameterized)):
        if normalized == 'LITERAL':
            result.append(original)
        elif original in PYTHON_BUILTINS:
            result.append(original)
        elif idx > 0 and tokens[idx - 1] == '.' and normalized.startswith('ID_'):
            result.append(original)
        else:
            result.append(normalized)
    return result


_NEAR_MISS_DELIMITERS = frozenset({'(', ')', '{', '}', ':', ',', ';', 'INDENT', 'DEDENT', 'NEWLINE'})


def _near_miss_weight(token: str) -> float:
    """Return the same structural weight used by Type-3 scoring."""
    return 0.1 if token in _NEAR_MISS_DELIMITERS else 0.5 if token.startswith('ID_') else 1.0


def near_miss_profile(tokens: list[str]) -> tuple[Counter, float]:
    """Compact, reusable Type-3 profile for a fragment.

    The ordered matcher is deliberately not used here.  This profile gives a
    cheap *upper bound* on the eventual ordered score and lets the detector
    avoid running an O(n²) matcher for pairs that cannot meet the threshold.
    """
    counts = Counter(tokens)
    return counts, sum(_near_miss_weight(token) * count for token, count in counts.items())


def near_miss_upper_bound(a_profile: tuple[Counter, float],
                          b_profile: tuple[Counter, float]) -> float:
    """Maximum possible Type-3 score before token order is considered.

    Ordered matching cannot consume more occurrences of a token than either
    side contains.  Therefore this multiset overlap is a true upper bound on
    :func:`near_miss_similarity`, not a heuristic filter: a pair rejected here
    could not have qualified as Type-3 under the existing scoring rule.
    """
    a_counts, a_total = a_profile
    b_counts, b_total = b_profile
    total = a_total + b_total
    if not total:
        return 0.0
    shared = sum(_near_miss_weight(token) * min(count, b_counts.get(token, 0))
                 for token, count in a_counts.items())
    return 2 * shared / total


def near_miss_similarity(a, b):
    """Weighted token overlap: delimiters must not dominate algorithm content.

    Identifiers receive half weight and syntax delimiters one tenth; operators,
    control keywords and literal values retain full weight. This is a structural
    heuristic, not a calibrated probability or semantic equivalence check.
    """
    total = sum(map(_near_miss_weight, a)) + sum(map(_near_miss_weight, b))
    if not total:
        return 0.0
    # SequenceMatcher tie-breaking can be asymmetric; use the conservative result.
    def matched(x, y):
        return sum(sum(map(_near_miss_weight, x[i:i + size]))
                   for i, _, size in difflib.SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks())
    return 2 * min(matched(a, b), matched(b, a)) / total


def _clone_description(clone_type: str, cross_lang: bool) -> str:
    descs = {
        "Type-1": "Exact copy — only whitespace or comment differences",
        "Type-2": "Same structure, identifiers or literals renamed",
        "Type-3": "Near-miss — statements added, removed, or modified",
        "Type-4": "Semantic clone — different implementation, same behaviour",
    }
    if cross_lang:
        return "Semantic clone — cross-language implementation" if clone_type == "Type-4" else f"{descs.get(clone_type, '')} · cross-language"
    return descs.get(clone_type, "")


# ── Main classifier ───────────────────────────────────────────────────
def classify_pair(
    frag_a:    Fragment,
    frag_b:    Fragment,
    vec_a:     np.ndarray,
    vec_b:     np.ndarray,
    threshold: float = None,
) -> Optional[CloneResult]:
    """
    Classify a pair of fragments.
    Returns None if the pair does not meet the minimum threshold.
    """
    threshold = threshold or settings.DEFAULT_THRESHOLD
    sem       = cosine_sim(vec_a, vec_b)

    if sem < threshold:
        return None   # not a clone

    tok         = token_similarity(frag_a.code, frag_b.code)
    cross_lang  = frag_a.language != frag_b.language

    # ── Cross-language pairs are Type-4 semantic clones by definition ───
    if cross_lang:
        clone_type = "Type-4"

    # ── Type-1: exact (or whitespace-only) copy ───────────────────────
    elif tok >= settings.TYPE1_TOKEN_SIM:
        clone_type = "Type-1"

    else:
        param_tok = parameterized_token_similarity(frag_a.code, frag_b.code)
        lines_a = [l.strip() for l in frag_a.code.splitlines() if l.strip()]
        lines_b = [l.strip() for l in frag_b.code.splitlines() if l.strip()]
        same_stmt_count = (len(lines_a) == len(lines_b))

        # ── Type-2: structurally identical, identifiers/literals renamed
        if same_stmt_count and (tok >= settings.TYPE2_TOK_SIM or param_tok >= 0.85) and sem >= settings.TYPE2_SEM_SIM:
            clone_type = "Type-2"

        # ── Type-3: near-miss — syntactic modifications, substantial token overlap
        elif (tok >= settings.TYPE3_TOK_SIM or param_tok >= 0.55) and sem >= settings.TYPE3_SEM_SIM:
            clone_type = "Type-3"

        # ── Type-4: purely semantic equivalence (different syntax / implementation)
        else:
            clone_type = "Type-4"

    return CloneResult(
        clone_type   = clone_type,
        similarity   = round(sem, 6),
        token_sim    = round(tok, 6),
        description  = _clone_description(clone_type, cross_lang),
        cross_language = cross_lang,
    )
