"""Agent 5.4: Source Discovery Agent (metadata collection, deduplication, and multi-factor ranking)."""

from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session
from app.models.database import DocumentRecord
from app.sources.base import SearchResultItem, SourceCategory
from app.sources.registry import source_registry
from app.core.logging_config import logger


class SourceDiscoveryAgent:
    """
    Queries permitted engineering source adapters, collects metadata prior to downloading,
    filters out duplicates already in the database, and ranks candidates by engineering usefulness.
    """

    role = "source_discovery_agent"

    CREDIBILITY_WEIGHTS = {
        "NASA NTRS": 0.95,
        "DOE OSTI Technical Reports": 0.92,
        "NIST Technical Publications": 0.92,
        "NIST Fundamental Physical Constants": 0.98,
        "PubChem": 0.92,
        "arXiv": 0.85,
        "Europe PMC": 0.88,
        "OpenAlex": 0.85,
        "Crossref": 0.85,
        "Semantic Scholar": 0.85,
        "USPTO PatentsView": 0.82,
        "Google Patents Public": 0.80,
    }

    def discover_candidates(
        self,
        queries: List[str],
        categories: List[str],
        db: Session,
        max_per_source: int = 3,
        max_total: int = 10,
    ) -> List[Dict[str, Any]]:
        # Build deduplication indexes from existing DB
        existing_urls: Set[str] = {
            r[0] for r in db.query(DocumentRecord.url).filter(DocumentRecord.url.isnot(None)).all()
        }
        existing_dois: Set[str] = {
            r[0].lower() for r in db.query(DocumentRecord.doi).filter(DocumentRecord.doi.isnot(None)).all()
        }
        existing_titles: Set[str] = {
            r[0].strip().lower() for r in db.query(DocumentRecord.title).all() if r[0]
        }

        adapters = []
        for cat in categories:
            try:
                adapters.extend(source_registry.list_adapters(SourceCategory(cat)))
            except ValueError:
                continue

        candidates: List[Dict[str, Any]] = []
        seen_keys: Set[str] = set()

        for query in queries[:3]:
            for adapter in adapters:
                try:
                    items = adapter.search(query, limit=max_per_source)
                except Exception as exc:
                    logger.warning(f"SourceDiscoveryAgent adapter {adapter.name} error: {exc}")
                    continue

                for item in items:
                    if item.metadata.get("is_synthetic_fallback"):
                        continue
                    dedup_key = (item.identifier or item.url or item.title).strip().lower()
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    is_dup = (
                        (item.url and item.url in existing_urls)
                        or (item.identifier and item.identifier.lower() in existing_dois)
                        or (item.title and item.title.strip().lower() in existing_titles)
                    )
                    score = self._rank_item(item, query, is_duplicate=is_dup)
                    candidates.append({
                        "item": item,
                        "score": score,
                        "is_duplicate": is_dup,
                        "query": query,
                    })

        candidates.sort(key=lambda c: c["score"], reverse=True)
        non_dups = [c for c in candidates if not c["is_duplicate"]]
        return non_dups[:max_total]

    def _rank_item(self, item: SearchResultItem, query: str, is_duplicate: bool) -> float:
        if is_duplicate:
            return -1.0
        score = 0.0
        q_tokens = {t for t in query.lower().split() if len(t) > 2}
        hay = f"{item.title} {item.abstract or ''}".lower()
        overlap = sum(1 for t in q_tokens if t in hay)
        score += min(0.4, overlap * 0.1)
        score += self.CREDIBILITY_WEIGHTS.get(item.source_name, 0.7) * 0.3
        if item.download_url:
            score += 0.15
        if item.abstract and len(item.abstract) > 80:
            score += 0.1
        if item.open_access:
            score += 0.05
        return round(score, 4)


source_discovery_agent = SourceDiscoveryAgent()

