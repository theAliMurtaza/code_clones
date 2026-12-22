"""Authenticated inference client; never imports torch or substitutes fake vectors."""
from collections import OrderedDict
import hashlib
from threading import Lock
from urllib.parse import urlsplit

import httpx
import numpy as np

from config import get_settings
from graphcodebert.training_artifact import SUPPORTED_LANGUAGE_PAIRS

_REMOTE_CACHE_MAX = 2048


class RemoteSemanticEngine:
    supports_semantics = True
    is_lightweight = False
    # Standard HTTP model servers retain their conservative protocol limit.
    preferred_embedding_request_size = 8

    def __init__(self):
        settings = get_settings()
        self.url = settings.SEMANTIC_API_URL.rstrip("/")
        parsed = urlsplit(self.url)
        local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query
                or parsed.fragment or parsed.scheme not in {"http", "https"}
                or (parsed.scheme != "https" and not local)):
            raise ValueError("Set SEMANTIC_API_URL to the HTTPS model service URL")
        if not settings.SEMANTIC_API_KEY:
            raise ValueError("SEMANTIC_API_KEY is required for remote inference")
        self.headers = {"Authorization": f"Bearer {settings.SEMANTIC_API_KEY}"}
        self.timeout = settings.SEMANTIC_API_TIMEOUT
        self._embed_cache: OrderedDict[tuple[str, str], np.ndarray] = OrderedDict()
        self._cache_lock = Lock()
        # Remain compatible with already-deployed model services until their
        # advertised protocol explicitly confirms the larger request size.
        self.embedding_request_size = 8
        info = self._request("GET", "/info")
        self.mode = info.get("mode")
        if self.mode not in {"embedding", "classifier"}:
            raise RuntimeError("Remote model is not ready for Type-4 analysis")
        self.is_fine_tuned = self.mode == "classifier"
        self.classifier_threshold = info.get('classifier_threshold')
        self.validated_language_pairs = info.get('validated_language_pairs', [])
        self.supports_score_pairs = bool(info.get('supports_score_pairs', False))
        advertised_batch = info.get('max_embedding_batch')
        if type(advertised_batch) is int and 1 <= advertised_batch <= 64:
            self.embedding_request_size = min(self.preferred_embedding_request_size,
                                              advertised_batch)
        if (self.classifier_threshold is not None and
                (type(self.classifier_threshold) not in (float, int)
                 or not 0 < self.classifier_threshold <= 1)):
            raise RuntimeError('Invalid remote classifier threshold')
        if (not isinstance(self.validated_language_pairs, list)
                or any(p not in SUPPORTED_LANGUAGE_PAIRS
                       for p in self.validated_language_pairs)
                or (self.validated_language_pairs and
                    (not self.is_fine_tuned or self.classifier_threshold is None))):
            raise RuntimeError('Invalid remote classifier evaluation metadata')

    def _request(self, method, path, payload=None):
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                response = client.request(method, self.url + path, headers=self.headers, json=payload)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict) or data.get("protocol") != 1:
                    raise ValueError("Invalid response")
                return data
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Remote semantic service returned HTTP {exc.response.status_code}. "
                "Check model service readiness and the shared API key; retry the analysis."
            ) from None
        except (httpx.HTTPError, ValueError):
            raise RuntimeError(
                "Cannot reach a ready semantic service. Check SEMANTIC_API_URL and "
                "model server logs, then retry the analysis. Type-4 was not completed."
            ) from None

    def _infer(self, path, payload):
        data = self._request("POST", path, payload)
        if data.get("mode") != self.mode:
            raise RuntimeError("Remote model mode changed during analysis; retry the job")
        if (data.get('classifier_threshold') != self.classifier_threshold
                or data.get('validated_language_pairs', []) != self.validated_language_pairs):
            raise RuntimeError('Remote classifier metadata changed during analysis; retry the job')
        return data

    def embed_batch(self, codes, langs):
        if len(codes) != len(langs):
            raise ValueError("Each fragment must have a language")
        if not codes:
            return np.zeros((0, 768), dtype=np.float32)

        # Deduplicate identical fragments within a request and reuse cached vectors
        # so repeat functions never pay extra remote/GPU calls.
        keys = [(lang, hashlib.sha256(code.encode("utf-8", errors="replace")).hexdigest())
                for code, lang in zip(codes, langs)]
        missing: list[tuple[tuple[str, str], str, str]] = []
        seen_missing = set()
        resolved: dict[tuple[str, str], np.ndarray] = {}

        with self._cache_lock:
            for key, code, lang in zip(keys, codes, langs):
                if key in resolved or key in seen_missing:
                    continue
                hit = self._embed_cache.get(key)
                if hit is not None:
                    self._embed_cache.move_to_end(key)
                    resolved[key] = hit
                else:
                    seen_missing.add(key)
                    missing.append((key, code, lang))

        for start in range(0, len(missing), self.embedding_request_size):
            chunk = missing[start:start + self.embedding_request_size]
            fragments = [{"code": c, "language": l} for _, c, l in chunk]
            data = self._infer("/embed", {"fragments": fragments})
            try:
                batch = np.asarray(data.get("vectors"), dtype=np.float32)
                valid = (batch.shape == (len(fragments), 768) and np.all(np.isfinite(batch))
                         and np.all(np.linalg.norm(batch, axis=1) > 1e-9))
            except (TypeError, ValueError):
                valid = False
            if not valid:
                raise RuntimeError("Remote model returned invalid embeddings")
            with self._cache_lock:
                for (key, _, _), vec in zip(chunk, batch):
                    resolved[key] = vec
                    self._embed_cache[key] = vec
                    self._embed_cache.move_to_end(key)
                    while len(self._embed_cache) > _REMOTE_CACHE_MAX:
                        self._embed_cache.popitem(last=False)

        return np.asarray([resolved[key] for key in keys], dtype=np.float32).reshape(-1, 768)

    def score_fragment_pairs(self, codes, langs, pair_indices):
        if len(codes) != len(langs):
            raise ValueError("Each fragment must have a language")
        if not pair_indices:
            return []
        if (self.supports_score_pairs
                and len(codes) <= self.embedding_request_size
                and len(pair_indices) <= 2048):
            fragments = [{"code": c, "language": l} for c, l in zip(codes, langs)]
            pairs_payload = [[int(i), int(j)] for i, j in pair_indices]
            data = self._infer("/score_pairs", {"fragments": fragments, "pairs": pairs_payload})
            try:
                values = np.asarray(data.get("scores"), dtype=float)
                lower = 0 if self.is_fine_tuned else -1
                valid = (values.shape == (len(pair_indices),) and np.all(np.isfinite(values))
                         and np.all((values >= lower) & (values <= 1)))
            except (TypeError, ValueError):
                valid = False
            if not valid:
                raise RuntimeError("Remote model returned invalid scores")
            return values.tolist()
        return self.predict_batch([(codes[i], langs[i], codes[j], langs[j]) for i, j in pair_indices])

    def predict_batch(self, pairs):
        if not pairs:
            return []
        if self.supports_score_pairs:
            unique_index = {}
            codes, langs, pair_indices = [], [], []
            for a, la, b, lb in pairs:
                ka = (a, la)
                if ka not in unique_index:
                    unique_index[ka] = len(codes)
                    codes.append(a)
                    langs.append(la)
                kb = (b, lb)
                if kb not in unique_index:
                    unique_index[kb] = len(codes)
                    codes.append(b)
                    langs.append(lb)
                pair_indices.append((unique_index[ka], unique_index[kb]))
            if len(codes) <= self.embedding_request_size and len(pair_indices) <= 2048:
                return self.score_fragment_pairs(codes, langs, pair_indices)

        scores = []
        for start in range(0, len(pairs), 4):
            batch = [{"a": {"code": a, "language": la}, "b": {"code": b, "language": lb}}
                     for a, la, b, lb in pairs[start:start + 4]]
            data = self._infer("/predict", {"pairs": batch})
            try:
                values = np.asarray(data.get("scores"), dtype=float)
                lower = 0 if self.is_fine_tuned else -1
                valid = (values.shape == (len(batch),) and np.all(np.isfinite(values))
                         and np.all((values >= lower) & (values <= 1)))
            except (TypeError, ValueError):
                valid = False
            if not valid:
                raise RuntimeError("Remote model returned invalid scores")
            scores.extend(values.tolist())
        return scores
