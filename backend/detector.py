"""Compare distinct code regions within and across files, with semantic scoring."""

from __future__ import annotations
import logging
import time
from dataclasses import dataclass, field

import numpy as np

from config import get_settings
from fragmenter import Fragment, extract_fragments
from classifier import (code_tokens, parameterize_tokens, _clone_description,
                        near_miss_tokens, near_miss_profile, near_miss_upper_bound,
                        near_miss_similarity)
from behavior_check import probe, compare_probes
from difflib import SequenceMatcher
from itertools import combinations

logger   = logging.getLogger(__name__)
settings = get_settings()
# The base GraphCodeBERT service is limited to these languages.  C/header files
# are always scanned structurally; C Type-4 is enabled only after a separately
# evaluated C:C classifier artifact has been deployed.
BASE_SEMANTIC_LANGUAGES = frozenset({'python', 'java'})


def _base_semantic_pair(a: Fragment, b: Fragment) -> bool:
    return {a.language, b.language} <= BASE_SEMANTIC_LANGUAGES


def _linux_c_pair(a: Fragment, b: Fragment) -> bool:
    return a.language == b.language == 'c'

@dataclass
class UploadedFile:
    filename: str
    content:  str


@dataclass
class DetectedClone:
    file_a:         str
    file_b:         str
    lines_a:        list
    lines_b:        list
    clone_lines_a:  list
    clone_lines_b:  list
    clone_type:     str
    similarity:     float
    token_sim:      float
    cross_language: bool
    description:    str
    code_a:         str
    code_b:         str


@dataclass
class DetectionResult:
    clone_pairs:     list  = field(default_factory=list)
    total_fragments: int   = 0
    runtime_seconds: float = 0.0
    stage1_pairs:    int   = 0
    stage2_pairs:    int   = 0
    errors:          list  = field(default_factory=list)
    mode:            str   = "not_run"
    semantic_pairs_checked: int = 0
    semantic_threshold: float | None = None
    semantic_corroborated_threshold: float | None = None
    behavioral_rejections: int = 0
    behavioral_consistent: int = 0
    behavioral_inconclusive: int = 0
    classifier_supported: int = 0
    skipped_stages: list = field(default_factory=list)

    @property
    def analysis_info(self):
        return {"mode": self.mode, "semantic_pairs_checked": self.semantic_pairs_checked,
                "semantic_threshold": self.semantic_threshold,
                "semantic_corroborated_threshold": self.semantic_corroborated_threshold,
                "comparison_scope": "within_and_across_files",
                "detector_revision": "evaluated-classifier-v4",
                "semantic_policy": "validated_classifier_or_diverse_behavioral_agreement",
                "behavioral_rejections": self.behavioral_rejections,
                "behavioral_consistent": self.behavioral_consistent,
                "behavioral_inconclusive": self.behavioral_inconclusive,
                "classifier_supported": self.classifier_supported,
                "progress": {"stage": "complete", "skipped_stages": self.skipped_stages}}


def run_detection(files: list, threshold: float = None, engine=None, on_progress=None) -> DetectionResult:
    threshold = settings.DEFAULT_THRESHOLD if threshold is None else threshold
    result = DetectionResult()
    started = time.perf_counter()
    fragments = []
    def progress(stage):
        if on_progress:
            on_progress({"stage": stage, "total_fragments": result.total_fragments,
                         "skipped_stages": list(result.skipped_stages)})

    progress("extracting")
    for source in files:
        # An extraction failure must fail the job, not silently report zero clones.
        fragments.extend(extract_fragments(source.content, source.filename))

    result.total_fragments = len(fragments)
    progress("tokenizing")
    tokens = [code_tokens(f.code, f.language) for f in fragments]
    # Ignore empty/comment-only fragments and isolated closing braces.
    usable = [(f, t) for f, t in zip(fragments, tokens)
              if len(t) >= 3 and any(token.isidentifier() for token in t)
              and not (next((v for v in reversed(t) if v != "NEWLINE"), "") in ("{", ":")
                       and any(k in t for k in ("class", "interface", "enum")))]
    fragments = [f for f, _ in usable]
    tokens = [t for _, t in usable]
    result.total_fragments = len(fragments)
    if len(fragments) > settings.MAX_FRAGMENTS_PER_JOB:
        raise ValueError(
            f"Analysis is limited to {settings.MAX_FRAGMENTS_PER_JOB} code fragments per job; "
            f"received {len(fragments)}. Split the folder into smaller uploads."
        )
    # A single file can contain several cloned functions. Compare separate regions
    # in that file too, but never a nested function with its enclosing function,
    # or two sliding windows sharing source lines: that would compare code to itself.
    candidates = [(i, j) for i, j in combinations(range(len(fragments)), 2)
                  if (fragments[i].file != fragments[j].file
                      or fragments[i].end_line < fragments[j].start_line
                      or fragments[j].end_line < fragments[i].start_line)]
    result.stage1_pairs = len(candidates)
    if not candidates:
        result.skipped_stages = ["structural", "semantic"]
        progress("preparing")
        result.runtime_seconds = round(time.perf_counter() - started, 3)
        return result

    progress("structural")
    parameterized = [parameterize_tokens(f.code, f.language) for f in fragments]
    substantive = [near_miss_tokens(t, p) for t, p in zip(tokens, parameterized)]
    # Reuse a compact token multiset per fragment.  Most pairs in a real project
    # share too little structure to be Type-3; their upper bound can be checked
    # in linear time without invoking SequenceMatcher's costly ordered search.
    structural_profiles = [near_miss_profile(values) for values in substantive]
    scored, pending_semantic, semantic_evidence = {}, [], {}
    for i, j in candidates:
        a, b = fragments[i], fragments[j]
        ctype, score = None, 0.0
        if a.language == b.language:
            if tokens[i] == tokens[j]:
                ctype, score = "Type-1", 1.0
            elif parameterized[i] == parameterized[j]:
                ctype, score = "Type-2", 1.0
            # This is a safe reject, rather than a lexical cutoff: the full
            # ordered Type-3 score cannot exceed the multiset upper bound.
            elif near_miss_upper_bound(structural_profiles[i], structural_profiles[j]) >= max(threshold, 0.75):
                score = near_miss_similarity(substantive[i], substantive[j])
                if score >= max(threshold, 0.75):
                    ctype = "Type-3"
        if ctype and score >= threshold:
            scored[(i, j)] = (ctype, score)
        # Do not invoke the model for already-established Types 1–3. C copied
        # code therefore works even while the optional semantic server is down.
        if ctype is None and (_base_semantic_pair(a, b)
                              or (settings.ENABLE_LINUX_C_CLASSIFIER and _linux_c_pair(a, b))):
            pending_semantic.append((i, j))

    # Load the semantic server only if a pair could benefit from it. This keeps
    # Linux C/header Type-1–3 analysis fully available without a model service.
    semantic_candidates = []
    semantic_available = False
    if pending_semantic:
        if engine is None:
            from graphcodebert.engine import get_engine
            engine = get_engine()
        semantic_available = engine.is_fine_tuned or getattr(engine, "supports_semantics", False)
        if semantic_available:
            c_supported = (engine.is_fine_tuned
                           and 'c:c' in getattr(engine, 'validated_language_pairs', []))
            semantic_candidates = [
                (i, j) for i, j in pending_semantic
                if _base_semantic_pair(fragments[i], fragments[j])
                or (settings.ENABLE_LINUX_C_CLASSIFIER and c_supported
                    and _linux_c_pair(fragments[i], fragments[j]))
            ]
    result.mode = ("classifier" if semantic_available and engine.is_fine_tuned else
                   "embedding" if semantic_available else "structural")
    if semantic_available:
        result.semantic_threshold = max(threshold, settings.TYPE4_SEM_SIM if engine.is_fine_tuned
                                        else settings.TYPE4_EMBEDDING_SIM)
        if engine.is_fine_tuned and getattr(engine, 'classifier_threshold', None) is not None:
            result.semantic_threshold = max(result.semantic_threshold, engine.classifier_threshold)
        if not engine.is_fine_tuned:
            result.semantic_corroborated_threshold = max(threshold, settings.TYPE4_CORROBORATED_EMBEDDING_SIM)

    if semantic_candidates:
        progress("semantic")
    else:
        result.skipped_stages.append("semantic")

    # Probe each Python fragment once. This never executes uploaded Python code;
    # the restricted AST interpreter only manipulates bounded primitive values.
    behavioral = {i: probe(fragments[i].code) if fragments[i].language == 'python' else None
                  for i in {k for pair in semantic_candidates for k in pair}}

    # Embed each fragment once. No lexical/cosine pre-filter or top-k cutoff:
    # semantically equivalent implementations can have very different tokens.
    similarities = None
    if semantic_candidates and not engine.is_fine_tuned:
        semantic_indices = sorted({index for pair in semantic_candidates for index in pair})
        vectors = np.asarray(engine.embed_batch([fragments[index].code for index in semantic_indices],
                                               [fragments[index].language for index in semantic_indices]))
        if vectors.ndim != 2 or len(vectors) != len(semantic_indices) or not np.all(np.isfinite(vectors)):
            raise RuntimeError("The semantic model returned invalid embeddings")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if np.any(norms <= 1e-9):
            raise RuntimeError("The semantic model returned empty embeddings")
        normalized = vectors / norms
        vector_at = {fragment_index: vector_index
                     for vector_index, fragment_index in enumerate(semantic_indices)}
        similarities = {(i, j): float(np.clip(normalized[vector_at[i]] @ normalized[vector_at[j]], -1.0, 1.0))
                        for i, j in semantic_candidates}

    for offset in range(0, len(semantic_candidates), 32):
        batch = semantic_candidates[offset:offset + 32]
        probabilities = ([similarities[i, j] for i, j in batch]
                         if similarities is not None else engine.predict_batch([
            (fragments[i].code, fragments[i].language,
             fragments[j].code, fragments[j].language) for i, j in batch
        ]))
        if (len(probabilities) != len(batch) or not np.all(np.isfinite(probabilities))
                or (engine.is_fine_tuned and any(p < 0 or p > 1 for p in probabilities))):
            raise RuntimeError("The semantic classifier returned invalid scores")
        cutoff = result.semantic_threshold
        result.semantic_pairs_checked += len(batch)
        for (i, j), prob in zip(batch, probabilities):
            # Keep Type-3 for syntactically similar code; Type-4 describes the
            # remaining semantic matches with sufficient behavioral evidence.
            possible_cutoff = (cutoff if engine.is_fine_tuned else
                               min(cutoff, result.semantic_corroborated_threshold))
            if prob >= possible_cutoff and (i, j) not in scored:
                evidence = compare_probes(behavioral[i], behavioral[j])
                if evidence.status == 'different':
                    result.behavioral_rejections += 1
                    continue
                corroborated = (evidence.status == 'consistent' and evidence.checked >= 5
                                and evidence.diverse_outputs >= 3)
                language_pair = ':'.join(sorted((fragments[i].language, fragments[j].language)))
                classifier_supported = (engine.is_fine_tuned
                    and getattr(engine, 'classifier_threshold', None) is not None
                    and language_pair in getattr(engine, 'validated_language_pairs', []))
                # Similar embeddings alone do not establish equivalent behavior.
                # Base scores fail closed without behavioral evidence. A trained
                # head may use its evaluated language scope and threshold, but
                # observed counterexamples above always override its score.
                if not corroborated and not classifier_supported:
                    result.behavioral_inconclusive += 1
                    continue
                if corroborated:
                    result.behavioral_consistent += 1
                else:
                    result.classifier_supported += 1
                scored[(i, j)] = ("Type-4", float(prob))
                semantic_evidence[(i, j)] = evidence

    progress("preparing")
    for (i, j), (ctype, score) in scored.items():
        a, b = fragments[i], fragments[j]
        # Raw token similarity is presentation data.  Calculate it only for
        # accepted results, not for every unrelated project pair.
        tok = 1.0 if ctype == "Type-1" else SequenceMatcher(
            None, tokens[i], tokens[j], autojunk=False).ratio()
        cross = a.language != b.language
        description = _clone_description(ctype, cross)
        if ctype == "Type-4":
            evidence = semantic_evidence[(i, j)]
            model = "base-model semantic similarity" if result.mode == "embedding" else "classifier score"
            checks = (f"{evidence.checked} bounded Python samples agree; not proof of equivalence"
                      if evidence.status == 'consistent' and evidence.checked >= 5 and evidence.diverse_outputs >= 3
                      else 'evaluated classifier for this language pair; behavior unverified; review required')
            description = f"Type-4 candidate — {model}; {checks}"
        result.clone_pairs.append(DetectedClone(
            file_a=a.file, file_b=b.file,
            lines_a=[a.start_line, a.end_line], lines_b=[b.start_line, b.end_line],
            clone_lines_a=a.line_range, clone_lines_b=b.line_range,
            clone_type=ctype, similarity=round(score, 6), token_sim=round(tok, 6),
            cross_language=cross,
            description=description,
            code_a=a.code, code_b=b.code,
        ))
    result.clone_pairs.sort(key=lambda p: (p.clone_type != "Type-4", -p.similarity,
                                           p.file_a, p.file_b, p.lines_a, p.lines_b))
    result.stage2_pairs = len(result.clone_pairs)
    result.runtime_seconds = round(time.perf_counter() - started, 3)
    return result
