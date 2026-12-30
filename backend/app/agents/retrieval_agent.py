import re


class RetrievalAgent:
    def __init__(self, vector_store, embedding_service, score_threshold: float = 0.05):
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.score_threshold = score_threshold

    def _split_comparison_topics(self, query: str) -> tuple[str | None, str | None]:
        q = (query or "").strip()
        patterns = [
            r"(?:differentiate|compare|contrast|distinguish)\s+(?:between\s+)?(.+?)\s+(?:and|vs\.?|versus)\s+(.+)",
            r"(?:difference|differences)\s+between\s+(.+?)\s+and\s+(.+)",
            r"(.+?)\s+(?:vs\.?|versus)\s+(.+)",
        ]
        for pat in patterns:
            m = re.search(pat, q, flags=re.IGNORECASE)
            if m:
                t1 = re.sub(r"[?.!]+$", "", m.group(1)).strip(" :,-")
                t2 = re.sub(r"[?.!]+$", "", m.group(2)).strip(" :,-")
                if t1 and t2 and t1.lower() != t2.lower():
                    return t1, t2
        return None, None

    def _query_single(self, text: str, top_k: int) -> list[dict]:
        query_embedding = self.embedding_service.embed_query(text)
        raw = self.vector_store.query(query_embedding=query_embedding, top_k=top_k)

        documents = raw.get("documents", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]
        ids = raw.get("ids", [[]])[0]

        items = []
        for idx, doc_text in enumerate(documents):
            meta = metadatas[idx] if idx < len(metadatas) and metadatas[idx] else {}
            dist = distances[idx] if idx < len(distances) else 1.0
            doc_id = ids[idx] if idx < len(ids) else f"chunk_{idx}"

            relevance = max(0.0, round(1.0 - float(dist), 4))
            items.append({
                "id": doc_id,
                "text": doc_text,
                "metadata": meta,
                "distance": round(float(dist), 4),
                "relevance_score": relevance,
            })
        return items

    def retrieve(self, query: str, top_k: int = 3, query_info: dict | None = None) -> dict:
        query_type = (query_info or {}).get("query_type", "general")
        cleaned_query = (query_info or {}).get("cleaned_query") or query

        per_query_k = max(top_k, 4) if query_type == "comparative" else top_k
        candidates = self._query_single(cleaned_query, per_query_k)

        if query_type == "comparative":
            t1, t2 = self._split_comparison_topics(cleaned_query)
            if t1 and t2:
                candidates.extend(self._query_single(t1, 3))
                candidates.extend(self._query_single(t2, 3))

        # Deduplicate by chunk id or text snippet
        unique_items = {}
        for item in candidates:
            key = item["id"] or item["text"][:100]
            if key not in unique_items or item["relevance_score"] > unique_items[key]["relevance_score"]:
                unique_items[key] = item

        ranked = sorted(unique_items.values(), key=lambda x: x["relevance_score"], reverse=True)
        filtered = [item for item in ranked if item["relevance_score"] >= self.score_threshold]
        if not filtered and ranked:
            filtered = ranked[:3]
        
        final_limit = max(top_k, 5) if query_type == "comparative" else top_k
        selected = filtered[:final_limit]

        print(f"[DEBUG] query={query!r} | ranked={len(ranked)} | filtered={len(filtered)}")
        
        if not selected and ranked:
            selected = ranked[:3]
    
        return {
            "query": query,
            "query_type": query_type,
            "total_candidates": len(ranked),
            "filtered_out_count": max(0, len(ranked) - len(selected)),
            "results": selected,
            "has_relevant_context": len(selected) > 0,
        }
