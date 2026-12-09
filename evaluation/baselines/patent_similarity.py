"""Pure-Python deterministic TF-IDF + cosine similarity patent baseline (no sklearn)."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from evaluation.adapters.chainreaction import strip_reference_fields

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> List[str]:
    return TOKEN_PATTERN.findall((text or "").lower())


def _load_jsonl(path: Union[str, Path]) -> List[Dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"JSONL file not found: {p}")
    rows: List[Dict[str, Any]] = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _doc_text(doc: Dict[str, Any]) -> str:
    parts = [
        str(doc.get("title") or ""),
        str(doc.get("abstract") or ""),
        str(doc.get("abstract_summary") or ""),
        str(doc.get("claims") or ""),
        str(doc.get("text") or ""),
        str(doc.get("description") or ""),
    ]
    return " ".join(p for p in parts if p)


def _build_query_text(scenario: Dict[str, Any]) -> str:
    clean = strip_reference_fields(scenario)
    parts: List[str] = []
    for key in (
        "question",
        "query",
        "description",
        "start_entity_name",
        "start_entity_id",
        "start_parameter_id",
        "target_entity_name",
        "target_entity_id",
        "target_parameter_id",
    ):
        val = clean.get(key)
        if val:
            parts.append(str(val))
    target = clean.get("target")
    if isinstance(target, dict):
        for key in ("entity_name", "entity_id", "parameter_id"):
            if target.get(key):
                parts.append(str(target[key]))
    ctx = clean.get("context")
    if isinstance(ctx, dict):
        for k, v in sorted(ctx.items()):
            parts.append(f"{k} {v}")
    return " ".join(parts)


class PatentSimilarityBaseline:
    """Deterministic pure-Python TF-IDF + cosine similarity ranker over patent families."""

    method_id: str = "patent_similarity"

    def __init__(
        self,
        corpus_docs: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_mapping: Optional[Sequence[Dict[str, Any]]] = None,
        corpus_version: Optional[str] = None,
    ) -> None:
        self._raw_docs: List[Dict[str, Any]] = list(corpus_docs or [])
        self._mapping_rows: List[Dict[str, Any]] = list(candidate_mapping or [])
        self._corpus_version = corpus_version
        self._indexed = False
        self._dedup_docs: List[Dict[str, Any]] = []
        self._doc_vectors: List[Dict[str, float]] = []
        self._idf: Dict[str, float] = {}
        self._doc_to_candidates: Dict[str, List[str]] = {}
        self._all_mapped_candidates: set[str] = set()

        if self._raw_docs:
            self._build_index()

    @classmethod
    def from_paths(
        cls,
        corpus_path: Union[str, Path],
        mapping_path: Union[str, Path],
        corpus_version: Optional[str] = None,
    ) -> "PatentSimilarityBaseline":
        docs = _load_jsonl(corpus_path)
        mappings = _load_jsonl(mapping_path)
        return cls(corpus_docs=docs, candidate_mapping=mappings, corpus_version=corpus_version)

    def _build_index(self) -> None:
        # Deduplicate by patent_family_id deterministically
        by_family: Dict[str, Dict[str, Any]] = {}
        for idx, doc in enumerate(self._raw_docs):
            doc_id = str(doc.get("doc_id") or doc.get("patent_id") or f"doc-{idx}")
            fam_id = str(doc.get("patent_family_id") or doc_id)
            candidate_entry = dict(doc)
            candidate_entry["_doc_id"] = doc_id
            candidate_entry["_family_id"] = fam_id
            if fam_id not in by_family:
                by_family[fam_id] = candidate_entry
            else:
                if doc_id < by_family[fam_id]["_doc_id"]:
                    by_family[fam_id] = candidate_entry

        self._dedup_docs = [by_family[k] for k in sorted(by_family.keys())]

        # Build mapping from doc_id / patent_id / patent_family_id -> candidate_ids
        self._doc_to_candidates = {}
        self._all_mapped_candidates = set()
        for row in self._mapping_rows:
            keys = [
                row.get("patent_family_id"),
                row.get("patent_id"),
                row.get("doc_id"),
            ]
            cids: List[str] = []
            if row.get("candidate_id"):
                cids.append(str(row["candidate_id"]))
            for cid in (row.get("candidate_ids") or row.get("candidate_entity_ids") or []):
                cids.append(str(cid))
            for k in keys:
                if k:
                    k_str = str(k)
                    existing = self._doc_to_candidates.setdefault(k_str, [])
                    for cid in cids:
                        if cid not in existing:
                            existing.append(cid)
                        self._all_mapped_candidates.add(cid)

        # Compute DF and IDF
        n_docs = len(self._dedup_docs)
        df: Counter[str] = Counter()
        doc_tokens_list: List[List[str]] = []
        for doc in self._dedup_docs:
            toks = _tokenize(_doc_text(doc))
            doc_tokens_list.append(toks)
            df.update(set(toks))

        self._idf = {
            term: math.log((1.0 + n_docs) / (1.0 + freq)) + 1.0
            for term, freq in df.items()
        }

        # Build L2-normalized TF-IDF vectors
        self._doc_vectors = []
        for toks in doc_tokens_list:
            self._doc_vectors.append(self._vectorize(toks))

        if not self._corpus_version:
            sig = "|".join(d["_family_id"] for d in self._dedup_docs)
            self._corpus_version = "corpus-" + hashlib.sha256(sig.encode("utf-8")).hexdigest()[:12]

        self._indexed = True

    def _vectorize(self, tokens: Sequence[str]) -> Dict[str, float]:
        if not tokens:
            return {}
        tf = Counter(tokens)
        vec: Dict[str, float] = {}
        norm_sq = 0.0
        for term, count in tf.items():
            idf = self._idf.get(term)
            if idf is None:
                continue
            w = float(count) * idf
            vec[term] = w
            norm_sq += w * w
        if norm_sq <= 0.0:
            return {}
        norm = math.sqrt(norm_sq)
        return {term: w / norm for term, w in vec.items()}

    @staticmethod
    def _cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        if len(a) > len(b):
            a, b = b, a
        return sum(val * b.get(term, 0.0) for term, val in a.items())

    def predict(
        self,
        scenario: Dict[str, Any],
        corpus_path: Optional[Union[str, Path]] = None,
        mapping_path: Optional[Union[str, Path]] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = dict(config or {})
        clean_scenario = strip_reference_fields(scenario)
        scenario_id = str(clean_scenario.get("scenario_id", "unknown"))
        direction = str(clean_scenario.get("direction", "forward")).lower()

        if not self._indexed and corpus_path is not None and mapping_path is not None:
            self._raw_docs = _load_jsonl(corpus_path)
            self._mapping_rows = _load_jsonl(mapping_path)
            self._build_index()

        if not self._indexed or not self._dedup_docs:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "scenario_id": scenario_id,
                "direction": direction,
                "status": "unresolved",
                "epistemic_status": "unknown",
                "ranked_candidates": [],
                "coverage": 0.0,
                "corpus_version": self._corpus_version or "empty",
                "deduplicated_doc_count": 0,
                "path_metrics_applicable": False,
                "path_metrics_status": "not_applicable",
                "paths": [],
                "diagnostic": "empty_corpus",
                "runtime_ms": elapsed_ms,
            }

        query_text = _build_query_text(clean_scenario)
        q_vec = self._vectorize(_tokenize(query_text))

        cand_scores: Dict[str, Tuple[float, str]] = {}
        for doc, d_vec in zip(self._dedup_docs, self._doc_vectors):
            sim = self._cosine(q_vec, d_vec)
            mapped: List[str] = []
            for key in (doc["_family_id"], doc["_doc_id"]):
                mapped.extend(self._doc_to_candidates.get(key, []))
            for cid in mapped:
                prev = cand_scores.get(cid)
                if prev is None or sim > prev[0]:
                    cand_scores[cid] = (sim, doc["_family_id"])

        top_k = cfg.get("top_k")
        sorted_cands = sorted(cand_scores.items(), key=lambda kv: (-kv[1][0], kv[0]))
        if isinstance(top_k, int) and top_k > 0:
            sorted_cands = sorted_cands[:top_k]

        ranked_candidates: List[Dict[str, Any]] = []
        positive_count = 0
        for rank_idx, (cid, (sim, fam_id)) in enumerate(sorted_cands, start=1):
            if sim > 0.0:
                positive_count += 1
            ranked_candidates.append(
                {
                    "rank": rank_idx,
                    "candidate_id": cid,
                    "entity_id": cid,
                    "score": round(float(sim), 8),
                    "metadata": {"best_patent_family_id": fam_id},
                }
            )

        denom = len(self._all_mapped_candidates) if self._all_mapped_candidates else 1
        coverage = round(positive_count / denom, 6)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        return {
            "scenario_id": scenario_id,
            "direction": direction,
            "status": "completed",
            "epistemic_status": "unknown",
            "ranked_candidates": ranked_candidates,
            "coverage": coverage,
            "corpus_version": self._corpus_version,
            "deduplicated_doc_count": len(self._dedup_docs),
            "path_metrics_applicable": False,
            "path_metrics_status": "not_applicable",
            "paths": [],
            "runtime_ms": elapsed_ms,
        }
