"""GraphCodeBERT embeddings and optional fine-tuned clone classification."""

from __future__ import annotations
from collections import OrderedDict
from threading import Lock
import os, sys, logging, hashlib, re
import numpy as np
from typing import Optional
from pathlib import Path

from config import get_settings

logger   = logging.getLogger(__name__)
settings = get_settings()
_HERE        = Path(__file__).parent
_SAVED_MODEL = str(Path(__file__).parent.parent / "saved_models" / "model.bin")

MODEL_NAME  = "microsoft/graphcodebert-base"
CODE_LENGTH = 512
DFG_LENGTH  = 128
MAX_SEQ_LEN = CODE_LENGTH + DFG_LENGTH
_EMBED_CACHE_MAX = 4096

_engine_instance: Optional["GraphCodeBERTEngine"] = None


def get_engine() -> "GraphCodeBERTEngine":
    global _engine_instance
    if settings.DETECTION_ENGINE.strip().lower() == "remote":
        if settings.SEMANTIC_API_TRANSPORT.strip().lower() == "gradio":
            from graphcodebert.gradio_remote import GradioSemanticEngine
            return GradioSemanticEngine()
        if settings.SEMANTIC_API_TRANSPORT.strip().lower() != "http":
            raise ValueError('SEMANTIC_API_TRANSPORT must be http or gradio')
        from graphcodebert.remote import RemoteSemanticEngine
        # Re-check readiness and model mode for every job, including after outages.
        return RemoteSemanticEngine()
    if _engine_instance is None:
        _engine_instance = GraphCodeBERTEngine()
    return _engine_instance


def _is_low_memory_env() -> bool:
    """Detect memory-constrained cloud environments (e.g. Render 512MB free tier)."""
    if (
        os.getenv("RENDER")
        or os.getenv("RENDER_SERVICE_ID")
        or os.getenv("RENDER_INSTANCE_ID")
        or os.getenv("RAILWAY_ENVIRONMENT")
        or os.getenv("FLY_APP_NAME")
    ):
        return True

    # Check Linux cgroup memory limit (common in Docker/Render/cloud containers)
    for path in (
        "/sys/fs/cgroup/memory.max",
        "/sys/fs/cgroup/memory/memory.limit_in_bytes",
    ):
        try:
            if os.path.isfile(path):
                with open(path, "r") as f:
                    val = f.read().strip()
                    if val != "max" and int(val) < 2 * 1024 * 1024 * 1024:  # < 2 GB
                        return True
        except Exception:
            pass

    # Check system physical RAM
    try:
        if hasattr(os, "sysconf"):
            if "SC_PAGE_SIZE" in os.sysconf_names and "SC_PHYS_PAGES" in os.sysconf_names:
                total_mem = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
                if total_mem < 2 * 1024 * 1024 * 1024:  # < 2 GB
                    return True
    except Exception:
        pass

    return False


class GraphCodeBERTEngine:
    def __init__(self, device: str = "auto", saved_model_path: str = _SAVED_MODEL):
        self._tokenizer         = None
        self._clf_model         = None
        self._parsers           = {}
        self._device            = None
        self._mock              = False
        self._saved_model_path  = saved_model_path
        self._device_pref       = device
        self._model_loaded      = False
        self._fine_tuned_loaded = False
        self.classifier_threshold = None
        self.validated_language_pairs = []
        self._lightweight       = False
        self._embed_cache: OrderedDict[tuple[str, str], np.ndarray] = OrderedDict()
        self._cache_lock        = Lock()
        self._load()

    # ── Fine-tuned flag ───────────────────────────────────────────────
    @property
    def is_fine_tuned(self) -> bool:
        """
        True only after compatible fine-tuned weights loaded successfully.
        """
        return (
            not self._mock
            and not self._lightweight
            and self._model_loaded
            and self._fine_tuned_loaded
        )

    @property
    def supports_semantics(self) -> bool:
        """Structural/hash fallback vectors must never stand in for the model."""
        return self._model_loaded and not self._mock and not self._lightweight

    @property
    def is_lightweight(self) -> bool:
        """Whether this instance uses the low-memory structural engine."""
        return self._lightweight

    # ── Loader ────────────────────────────────────────────────────────
    def _load(self):
        engine_mode = settings.DETECTION_ENGINE.strip().lower()
        if engine_mode not in {"auto", "full", "lightweight"}:
            logger.warning(
                "Unknown DETECTION_ENGINE=%r; using auto mode", settings.DETECTION_ENGINE
            )
            engine_mode = "auto"

        # Render's 512 MB instances cannot hold GraphCodeBERT's model weights
        # and inference workspace. Use lightweight structural engine in auto mode
        # or when explicitly requested.
        if engine_mode == "lightweight" or (engine_mode == "auto" and _is_low_memory_env()):
            self._lightweight = True
            logger.info("Using lightweight structural clone detection (low-memory mode)")
            return

        try:
            import torch
            from transformers import (
                RobertaTokenizer, RobertaConfig,
                RobertaForSequenceClassification,
            )

            self._device = (
                ("cuda" if torch.cuda.is_available() else "cpu")
                if self._device_pref == "auto" else self._device_pref
            )
            logger.info(f"GraphCodeBERT on {self._device.upper()}")

            self._tokenizer = RobertaTokenizer.from_pretrained(MODEL_NAME)
            config          = RobertaConfig.from_pretrained(MODEL_NAME)

            sys.path.insert(0, str(_HERE.parent))
            from graphcodebert.model import Model

            encoder = RobertaForSequenceClassification.from_pretrained(
                MODEL_NAME, num_labels=2
            )
            self._clf_model = Model(encoder, config, self._tokenizer, args=_DummyArgs())
            self._clf_model.eval()
            self._clf_model.to(self._device)
            self._model_loaded = True

            if os.path.isfile(self._saved_model_path):
                from graphcodebert.training_artifact import load_head_artifact, FORMAT_METRIC_V2
                from graphcodebert.model import MetricPairClassificationHead
                state, metadata = load_head_artifact(self._saved_model_path)
                if metadata.get('format') == FORMAT_METRIC_V2:
                    self._clf_model.classifier = MetricPairClassificationHead(config).to(self._device)
                self._clf_model.classifier.load_state_dict(state, strict=True)
                self._clf_model.classifier.eval()
                self.classifier_threshold = metadata['threshold']
                self.validated_language_pairs = metadata['validated_language_pairs']
                self._fine_tuned_loaded = True
                logger.info(
                    f"Fine-tuned weights loaded from {self._saved_model_path}\n"
                    f"   → Format: {metadata.get('format')} | pairs: {self.validated_language_pairs} | threshold: {self.classifier_threshold:.4f}"
                )
            else:
                logger.info(
                    "No fine-tuned weights found at saved_models/model.bin\n"
                    "   → Embedding similarity will produce uncalibrated semantic candidates\n"
                    "   → Train and evaluate a pairwise head before activating classifier mode"
                )

            self._load_parsers()

        except Exception as exc:
            logger.warning(
                f"GraphCodeBERT could not load ({exc}). "
                "Using lightweight structural clone detection."
            )
            self._lightweight = True

    def _load_parsers(self):
        try:
            import importlib
            from tree_sitter import Language, Parser as TSParser

            sys.path.insert(0, str(_HERE))
            from parser.DFG import DFG_python, DFG_java

            # Load each grammar independently. C support is optional, and a
            # missing/unsupported C wheel must never take Python or Java
            # semantic analysis offline.
            for lang_name, module_name, dfg_fn in [
                ("python", "tree_sitter_python", DFG_python),
                ("java",   "tree_sitter_java", DFG_java),
                ("c",      "tree_sitter_c", None),
            ]:
                try:
                    lang_module = importlib.import_module(module_name)
                    ts_lang = Language(lang_module.language())
                    try:
                        p = TSParser(ts_lang)
                    except TypeError:
                        p = TSParser()
                        p.set_language(ts_lang)
                    self._parsers[lang_name] = [p, dfg_fn]
                    logger.info(f"DFG parser ready for {lang_name}")
                except Exception as e:
                    logger.warning(f"DFG parser failed for {lang_name}: {e}")
        except Exception as exc:
            logger.warning(f"Parser loading failed ({exc}) — DFG will be empty")

    @classmethod
    def for_preprocessing(cls):
        """Use the production tokenizer/DFG encoder without loading model weights."""
        from transformers import RobertaTokenizer
        engine = cls.__new__(cls)
        engine._tokenizer = RobertaTokenizer.from_pretrained(MODEL_NAME, local_files_only=True)
        engine._parsers = {}
        engine._embed_cache = OrderedDict()
        engine._cache_lock = Lock()
        engine._load_parsers()
        return engine

    # ── DFG extraction ────────────────────────────────────────────────
    def _extract_dataflow(self, code: str, lang: str):
        if lang not in self._parsers:
            raise RuntimeError(f"Data-flow parser unavailable for {lang}; semantic analysis was not completed")
        sys.path.insert(0, str(_HERE))
        from parser.utils import (
            remove_comments_and_docstrings,
            tree_to_token_index,
            index_to_code_token,
        )
        parser = self._parsers[lang]
        try:
            code = remove_comments_and_docstrings(code, lang)
        except Exception:
            pass
        try:
            tree        = parser[0].parse(bytes(code, "utf8", errors="replace"))
            root        = tree.root_node
            tok_idx     = tree_to_token_index(root)
            lines       = code.split("\n")
            code_tokens = [index_to_code_token(x, lines) for x in tok_idx]
            idx2code    = {idx: (i, c) for i, (idx, c) in enumerate(zip(tok_idx, code_tokens))}
            try:
                dfg, _ = parser[1](root, idx2code, {}) if parser[1] is not None else ([], {})
            except Exception:
                dfg = []
            dfg  = sorted(dfg, key=lambda x: x[1])
            used = set()
            for d in dfg:
                if len(d[-1]) != 0:
                    used.add(d[1])
                for x in d[-1]:
                    used.add(x)
            dfg = [d for d in dfg if d[1] in used]
            return code_tokens, dfg
        except Exception as exc:
            raise RuntimeError(f"Cannot read {lang} code for semantic analysis") from exc

    # ── Feature encoding ──────────────────────────────────────────────
    def _encode_fragment(self, code: str, lang: str) -> dict:
        tokenizer         = self._tokenizer
        code_tokens, dfg  = self._extract_dataflow(code, lang)
        sub_tokens        = []
        ori2cur           = {-1: (0, 0)}
        for i, tok in enumerate(code_tokens):
            sub = (tokenizer.tokenize("@ " + tok)[1:]
                   if i != 0 else tokenizer.tokenize(tok))
            ori2cur[i] = (ori2cur[i - 1][1], ori2cur[i - 1][1] + len(sub))
            sub_tokens.extend(sub)

        keep       = CODE_LENGTH + DFG_LENGTH - 3 - min(len(dfg), DFG_LENGTH)
        limit = min(keep, 509)
        if len(sub_tokens) > limit:
            raise ValueError(
                f"Code region has {len(sub_tokens)} model tokens; the limit is {limit}. "
                "Split this region into smaller units. Semantic analysis was not completed; "
                "no truncated comparison was used."
            )
        src_tokens = [tokenizer.cls_token] + sub_tokens + [tokenizer.sep_token]
        src_ids    = tokenizer.convert_tokens_to_ids(src_tokens)
        pos_idx    = [i + tokenizer.pad_token_id + 1 for i in range(len(src_tokens))]

        dfg         = dfg[:CODE_LENGTH + DFG_LENGTH - len(src_tokens)]
        src_tokens += [x[0] for x in dfg]
        pos_idx    += [0] * len(dfg)
        src_ids    += [tokenizer.unk_token_id] * len(dfg)

        pad_len     = MAX_SEQ_LEN - len(src_ids)
        pos_idx    += [tokenizer.pad_token_id] * pad_len
        src_ids    += [tokenizer.pad_token_id] * pad_len

        rev         = {x[1]: i for i, x in enumerate(dfg)}
        dfg         = [x[:-1] + ([rev[i] for i in x[-1] if i in rev],) for x in dfg]
        return {
            "input_ids":    src_ids,
            "position_idx": pos_idx,
            "dfg_to_code":  [(ori2cur[x[1]][0]+1, ori2cur[x[1]][1]+1) for x in dfg],
            "dfg_to_dfg":   [x[-1] for x in dfg],
        }

    def _build_attn_mask(self, enc: dict, active_len: int | None = None) -> np.ndarray:
        L        = MAX_SEQ_LEN if active_len is None else active_len
        pos_idx  = enc["position_idx"][:L]
        input_ids= enc["input_ids"][:L]
        mask     = np.zeros((L, L), dtype=bool)
        node_idx = sum(p > 1  for p in pos_idx)
        max_len  = sum(p != 1 for p in pos_idx)
        mask[:node_idx, :node_idx] = True
        for i, tid in enumerate(input_ids):
            if tid in (0, 2):
                mask[i, :max_len] = True
        for i, (a, b) in enumerate(enc["dfg_to_code"]):
            if a < node_idx and b < node_idx and i + node_idx < L:
                mask[i + node_idx, a:b] = True
                mask[a:b, i + node_idx] = True
        for i, nodes in enumerate(enc["dfg_to_dfg"]):
            if i + node_idx >= L:
                break
            for n in nodes:
                j = n + node_idx
                if j < L:
                    mask[i + node_idx, j] = True
        return mask

    def _encodings_for_fragment(self, code: str, lang: str) -> list[tuple[dict, int]]:
        """Encode all source from an overlength region without truncating it."""
        try:
            return [(self._encode_fragment(code, lang), max(len(code), 1))]
        except ValueError as exc:
            if "model tokens" not in str(exc):
                raise
            lines = code.splitlines(keepends=True)
            if len(lines) < 2:
                raise ValueError(
                    "A single source line exceeds GraphCodeBERT's model-token limit. "
                    "Format the line or split the expression before semantic analysis."
                ) from None
            midpoint = len(lines) // 2
            left, right = "".join(lines[:midpoint]), "".join(lines[midpoint:])
            return (self._encodings_for_fragment(left, lang)
                    + self._encodings_for_fragment(right, lang))

    def _cache_get(self, key: tuple[str, str]) -> Optional[np.ndarray]:
        cache = getattr(self, "_embed_cache", None)
        lock = getattr(self, "_cache_lock", None)
        if cache is None or lock is None:
            return None
        with lock:
            vec = cache.get(key)
            if vec is not None:
                cache.move_to_end(key)
            return vec

    def _cache_put(self, key: tuple[str, str], vec: np.ndarray) -> None:
        cache = getattr(self, "_embed_cache", None)
        lock = getattr(self, "_cache_lock", None)
        if cache is None or lock is None:
            return
        with lock:
            cache[key] = vec
            cache.move_to_end(key)
            while len(cache) > _EMBED_CACHE_MAX:
                cache.popitem(last=False)

    # ── Public: Stage-1 embeddings ────────────────────────────────────
    def embed_batch(self, codes: list, langs: list) -> np.ndarray:
        if self._mock or self._lightweight:
            return self._mock_embed(codes)
        import torch
        if len(codes) != len(langs):
            raise ValueError("Each code fragment must have a language")
        if not codes:
            return np.zeros((0, 768), dtype=np.float32)

        # Deduplicate identical fragments and reuse cached CLS vectors.
        keys = [(lang, hashlib.sha256(code.encode("utf-8", errors="replace")).hexdigest())
                for code, lang in zip(codes, langs)]
        unique_missing: dict[tuple[str, str], tuple[str, str]] = {}
        cached_vectors: dict[tuple[str, str], np.ndarray] = {}
        for key, code, lang in zip(keys, codes, langs):
            if key in cached_vectors or key in unique_missing:
                continue
            hit = self._cache_get(key)
            if hit is not None:
                cached_vectors[key] = hit
            else:
                unique_missing[key] = (code, lang)

        if unique_missing:
            missing_keys = list(unique_missing.keys())
            encodings, owners, weights, active_lens = [], [], [], []
            pad_id = self._tokenizer.pad_token_id
            for owner, key in enumerate(missing_keys):
                code, lang = unique_missing[key]
                for enc, weight in self._encodings_for_fragment(code, lang):
                    encodings.append(enc)
                    owners.append(owner)
                    weights.append(weight)
                    active_lens.append(sum(p != pad_id for p in enc["position_idx"]))

            # Length-sort segments before batching so short functions never pay
            # quadratic attention cost for a single long fragment in the same batch.
            order = sorted(range(len(encodings)), key=lambda idx: active_lens[idx])
            raw_ordered = [None] * len(encodings)
            is_cuda = str(self._device).startswith("cuda")
            max_bs = 32 if is_cuda else 16
            batch_size = max(1, min(settings.BATCH_SIZE, max_bs))

            with torch.inference_mode():
                for start in range(0, len(order), batch_size):
                    batch_idxs = order[start: start + batch_size]
                    active = max(active_lens[idx] for idx in batch_idxs)
                    all_ids, all_pos, all_masks = [], [], []
                    for idx in batch_idxs:
                        enc = encodings[idx]
                        all_ids.append(enc["input_ids"][:active])
                        all_pos.append(enc["position_idx"][:active])
                        all_masks.append(self._build_attn_mask(enc, active_len=active))
                    ids_t  = torch.tensor(all_ids, dtype=torch.long, device=self._device)
                    pos_t  = torch.tensor(all_pos, dtype=torch.long, device=self._device)
                    mask_t = torch.tensor(np.array(all_masks), dtype=torch.bool, device=self._device)

                    if is_cuda:
                        with torch.amp.autocast("cuda", dtype=torch.float16):
                            nodes_mask = pos_t.eq(0)
                            token_mask = pos_t.ge(2)
                            word_emb   = self._clf_model.encoder.roberta.embeddings.word_embeddings(ids_t)
                            n2t_mask   = (nodes_mask[:, :, None] & token_mask[:, None, :] & mask_t).float()
                            n2t_mask   = n2t_mask / (n2t_mask.sum(-1, keepdim=True) + 1e-10)
                            avg_emb    = torch.einsum("abc,acd->abd", n2t_mask, word_emb.float()).to(word_emb.dtype)
                            emb        = (word_emb * (~nodes_mask)[:, :, None]
                                          + avg_emb * nodes_mask[:, :, None])
                            out        = self._clf_model.encoder.roberta(
                                inputs_embeds=emb, attention_mask=mask_t,
                                position_ids=pos_t, token_type_ids=pos_t.eq(-1).long(),
                            )[0]
                    else:
                        nodes_mask = pos_t.eq(0)
                        token_mask = pos_t.ge(2)
                        word_emb   = self._clf_model.encoder.roberta.embeddings.word_embeddings(ids_t)
                        n2t_mask   = (nodes_mask[:, :, None] & token_mask[:, None, :] & mask_t)
                        n2t_mask   = n2t_mask.float() / (n2t_mask.float().sum(-1, keepdim=True) + 1e-10)
                        avg_emb    = torch.einsum("abc,acd->abd", n2t_mask, word_emb)
                        emb        = (word_emb * (~nodes_mask)[:, :, None]
                                      + avg_emb * nodes_mask[:, :, None])
                        out        = self._clf_model.encoder.roberta(
                            inputs_embeds=emb, attention_mask=mask_t,
                            position_ids=pos_t, token_type_ids=pos_t.eq(-1).long(),
                        )[0]

                    vecs_np = out[:, 0, :].float().cpu().numpy()
                    for pos_in_batch, orig_idx in enumerate(batch_idxs):
                        raw_ordered[orig_idx] = vecs_np[pos_in_batch]

            raw = np.stack(raw_ordered, axis=0).astype(np.float32)
            pooled = np.zeros((len(missing_keys), raw.shape[1]), dtype=np.float32)
            totals = np.zeros(len(missing_keys), dtype=np.float32)
            for vector, owner, weight in zip(raw, owners, weights):
                pooled[owner] += vector * weight
                totals[owner] += weight
            if np.any(totals <= 0):
                raise RuntimeError("Failed to create a semantic vector for one or more source regions")
            pooled /= totals[:, None]
            for key, vec in zip(missing_keys, pooled):
                cached_vectors[key] = vec
                self._cache_put(key, vec)

        return np.stack([cached_vectors[key] for key in keys], axis=0).astype(np.float32)

    # ── Public: fast vectorized pair scoring from unique fragments ────
    def score_fragment_pairs(self, codes: list, langs: list, pair_indices: list) -> list[float]:
        """Embed each unique fragment once (O(N)) and score all pairs (O(N^2) MLP/cosine)."""
        if not self.supports_semantics:
            raise RuntimeError("GraphCodeBERT is unavailable; structural fallback cannot score Type-4 clones")
        if not pair_indices:
            return []
        vectors = self.embed_batch(codes, langs)
        if not self.is_fine_tuned:
            norms = np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9
            normed = vectors / norms
            return [float(round(float(np.clip(normed[i] @ normed[j], -1.0, 1.0)), 6))
                    for i, j in pair_indices]
        import torch
        probs: list[float] = []
        vec_t = torch.tensor(vectors, dtype=torch.float32, device=self._device)
        with torch.inference_mode():
            for start in range(0, len(pair_indices), 512):
                chunk = pair_indices[start: start + 512]
                idx_a = torch.tensor([i for i, _ in chunk], dtype=torch.long, device=self._device)
                idx_b = torch.tensor([j for _, j in chunk], dtype=torch.long, device=self._device)
                logits = self._clf_model.classifier.forward_vectors(vec_t[idx_a], vec_t[idx_b])
                batch_probs = torch.softmax(logits, dim=-1)[:, 1].cpu().numpy().tolist()
                probs.extend(float(p) for p in batch_probs)
        return probs

    # ── Public: Stage-2 pairwise prediction ───────────────────────────
    def predict_pair(self, code_a, lang_a, code_b, lang_b) -> float:
        return self.predict_batch([(code_a, lang_a, code_b, lang_b)])[0]

    def predict_batch(self, pairs: list) -> list:
        if not self.supports_semantics:
            raise RuntimeError("GraphCodeBERT is unavailable; structural fallback cannot score Type-4 clones")
        if not pairs:
            return []
        unique_index: dict[tuple[str, str], int] = {}
        codes, langs, pair_indices = [], [], []
        for ca, la, cb, lb in pairs:
            ka = (ca, la)
            if ka not in unique_index:
                unique_index[ka] = len(codes)
                codes.append(ca)
                langs.append(la)
            kb = (cb, lb)
            if kb not in unique_index:
                unique_index[kb] = len(codes)
                codes.append(cb)
                langs.append(lb)
            pair_indices.append((unique_index[ka], unique_index[kb]))
        return self.score_fragment_pairs(codes, langs, pair_indices)

    # ── Mock helpers ──────────────────────────────────────────────────
    def _mock_embed(self, codes):
        """Generate stable structural vectors without loading a ML model."""
        vecs = []
        for c in codes:
            tokens = re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", c.lower())
            normalized = [
                token if token in {"def", "class", "return", "if", "else", "elif", "for", "while", "in", "try", "except", "public", "private", "protected", "static", "new", "import", "from"}
                else "NUM" if token.isdigit()
                else "ID" if token[:1].isalpha() or token[:1] == "_"
                else token
                for token in tokens
            ]
            features = normalized + [
                f"{normalized[i]}:{normalized[i + 1]}"
                for i in range(len(normalized) - 1)
            ]
            v = np.zeros(768, dtype=np.float32)
            for feature in features:
                digest = hashlib.blake2b(feature.encode(), digest_size=5).digest()
                index = int.from_bytes(digest[:4], "big") % 768
                v[index] += 1.0 if digest[4] & 1 else -1.0
            v /= np.linalg.norm(v) + 1e-9
            vecs.append(v)
        return np.stack(vecs)

    def _mock_pair(self, a, b):
        import re, difflib
        ta = re.findall(r"\w+", a.lower())
        tb = re.findall(r"\w+", b.lower())
        return difflib.SequenceMatcher(None, ta, tb).ratio()


class _DummyArgs:
    code_length      = CODE_LENGTH
    data_flow_length = DFG_LENGTH
    n_gpu            = 0
