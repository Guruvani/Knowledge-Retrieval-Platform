from collections import Counter
from datetime import datetime, timezone
import re


class QueryAnalyticsService:
    def __init__(self, low_confidence_threshold: float = 0.65):
        self.low_confidence_threshold = low_confidence_threshold
        self.events: list[dict] = []

    def _infer_domain(self, query: str, sources: list[dict]) -> str:
        doc_names = " ".join((s.get("document_name") or "").lower() for s in (sources or []))
        q_low = (query or "").lower()

        if any(k in doc_names or k in q_low for k in ["dbms", "sql", "normalization", "relational", "network database", "schema", "acid"]):
            return "Database Systems"
        if any(k in doc_names or k in q_low for k in ["rag", "retrieval", "embedding", "chunk", "vector", "chroma"]):
            return "AI & Knowledge Retrieval"
        if any(k in doc_names or k in q_low for k in ["cloud", "aws", "azure", "gcp", "dbaas", "spanner"]):
            return "Cloud & Infrastructure"
        return "General / Unmapped"

    def _extract_topic_key(self, query: str) -> str:
        words = [
            w.lower()
            for w in re.findall(r"[A-Za-z0-9]+", query or "")
            if len(w) > 2
            and w.lower()
            not in {
                "what", "how", "why", "when", "where", "tell", "about", "explain",
                "define", "compare", "differentiate", "between", "and", "the", "for",
                "with", "this", "that", "more", "please", "show"
            }
        ]
        return " ".join(words[:4]) if words else (query or "").strip().lower()

    @staticmethod
    def _normalize_filter_value(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()

    def record_query_event(self, payload: dict) -> dict:
        sources = payload.get("sources") or []
        confidence_score = float(payload.get("confidence_score") or 0.0)
        confidence_level = payload.get("confidence_level") or "Low"
        status = payload.get("status") or "success"
        grounded = bool(payload.get("grounded", False))

        is_clarification = status == "clarification_needed"
        is_unanswered = (not grounded and not is_clarification) or len(sources) == 0
        is_low_confidence = (
            confidence_level == "Low"
            or confidence_score < self.low_confidence_threshold
            or is_unanswered
        )

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": payload.get("session_id") or "default",
            "query": payload.get("query") or "",
            "effective_query": payload.get("effective_query") or payload.get("query") or "",
            "topic_key": self._extract_topic_key(payload.get("effective_query") or payload.get("query") or ""),
            "domain": self._infer_domain(payload.get("effective_query") or payload.get("query") or "", sources),
            "query_type": payload.get("query_type") or "general",
            "status": status,
            "grounded": grounded,
            "is_clarification": is_clarification,
            "is_unanswered": is_unanswered,
            "is_low_confidence": is_low_confidence,
            "confidence_level": confidence_level,
            "confidence_score": round(confidence_score, 4),
            "retrieval_count": int(payload.get("retrieval_count") or 0),
            "documents": [s.get("document_name") for s in sources if s.get("document_name")],
        }
        self.events.append(event)
        return event

    def _filter_events(
        self,
        domain: str | None = None,
        query_type: str | None = None,
        confidence_level: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        rows = self.events
        if domain and domain.lower() != "all":
            selected = self._normalize_filter_value(domain)
            rows = [
                event
                for event in rows
                if self._normalize_filter_value(event["domain"]) == selected
                or selected
                in {
                    self._normalize_filter_value(document.rsplit(".", 1)[0])
                    for document in event["documents"]
                }
                or self._normalize_filter_value(event["topic_key"]) == selected
            ]
        if query_type and query_type.lower() != "all":
            rows = [e for e in rows if e["query_type"].lower() == query_type.lower()]
        if confidence_level and confidence_level.lower() != "all":
            rows = [e for e in rows if e["confidence_level"].lower() == confidence_level.lower()]
        if status and status.lower() != "all":
            rows = [e for e in rows if e["status"].lower() == status.lower()]
        return rows

    def get_summary(
        self,
        domain: str | None = None,
        query_type: str | None = None,
        confidence_level: str | None = None,
        status: str | None = None,
    ) -> dict:
        rows = self._filter_events(domain, query_type, confidence_level, status)
        total = len(rows)
        avg_conf = round(sum(e["confidence_score"] for e in rows) / total, 4) if total else 0.0

        type_counts = dict(Counter(e["query_type"] for e in rows))
        domain_counts = dict(Counter(e["domain"] for e in rows))
        theme_counts = [
            {"topic": k, "count": v}
            for k, v in Counter(e["topic_key"] for e in rows if e["topic_key"]).most_common(6)
        ]

        unanswered_queries = [
            e for e in rows if e["is_unanswered"] or e["is_low_confidence"]
        ][-10:]

        return {
            "total_queries": total,
            "average_confidence_score": avg_conf,
            "clarification_count": sum(1 for e in rows if e["is_clarification"]),
            "unanswered_or_low_confidence_count": len(
                [e for e in rows if e["is_unanswered"] or e["is_low_confidence"]]
            ),
            "query_type_breakdown": type_counts,
            "domain_breakdown": domain_counts,
            "top_query_themes": theme_counts,
            "recent_low_confidence_or_unanswered": unanswered_queries,
        }

    def get_knowledge_gaps(
        self,
        domain: str | None = None,
        query_type: str | None = None,
        confidence_level: str | None = None,
        status: str | None = None,
    ) -> dict:
        filtered_events = self._filter_events(domain, query_type, confidence_level, status)
        gap_events = [e for e in filtered_events if e["is_unanswered"] or e["is_low_confidence"]]
        grouped: dict[str, list[dict]] = {}
        for ev in gap_events:
            key = ev["topic_key"] or ev["query"].lower()
            grouped.setdefault(key, []).append(ev)

        gaps = []
        for topic, items in grouped.items():
            scores = [x["confidence_score"] for x in items]
            gaps.append({
                "topic_or_theme": topic,
                "occurrences": len(items),
                "is_repeated_gap": len(items) >= 2,
                "domains": sorted({x["domain"] for x in items}),
                "avg_confidence_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
                "sample_queries": list(dict.fromkeys(x["query"] for x in items))[:3],
            })

        gaps.sort(key=lambda g: (-g["occurrences"], g["avg_confidence_score"]))
        return {
            "total_gap_events": len(gap_events),
            "unique_gap_topics": len(gaps),
            "gaps": gaps,
        }
