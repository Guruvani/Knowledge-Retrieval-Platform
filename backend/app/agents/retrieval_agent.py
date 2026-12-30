from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore


class RetrievalAgent:
    def __init__(self, embedding_service=None, vector_store=None, max_distance: float = 1.8):
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_store = vector_store or VectorStore()
        self.max_distance = max_distance

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        query_info: dict | None = None,
        allowed_documents: list[str] | None = None,
    ) -> dict:
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return {
                "query": query,
                "query_type": (query_info or {}).get("query_type", "unknown"),
                "results": [],
                "filtered_out_count": 0,
                "has_relevant_context": False,
            }

        query_embedding = self.embedding_service.generate_embedding(cleaned_query)
        raw = self.vector_store.search_similar(
            query_embedding=query_embedding,
            top_k=top_k,
            document_names=allowed_documents,
        )

        docs = (raw or {}).get("documents", [[]])[0] or []
        metas = (raw or {}).get("metadatas", [[]])[0] or []
        dists = (raw or {}).get("distances", [[]])[0] or []

        all_candidates = []
        ranked_results = []
        filtered_out = 0

        for idx, doc_text in enumerate(docs):
            dist = float(dists[idx]) if idx < len(dists) else 1.0
            meta = dict(metas[idx]) if idx < len(metas) and isinstance(metas[idx], dict) else {}

            relevance_score = round(max(0.0, min(1.0, 1.0 - (dist / 2.0))), 4)
            candidate = {
                "rank": 0,
                "text": doc_text,
                "distance": round(dist, 4),
                "relevance_score": relevance_score,
                "metadata": {
                    "document_name": meta.get("document_name", "unknown"),
                    "chunk_number": meta.get("chunk_number"),
                    "page": meta.get("page", 1),
                },
            }
            all_candidates.append(candidate)

            if dist > self.max_distance:
                filtered_out += 1
                continue

            ranked_results.append(candidate)

        # Fallback: agar saare chunks max_distance se zyada hon, toh best top_k phir bhi return karo
        if not ranked_results and all_candidates:
            ranked_results = sorted(all_candidates, key=lambda item: item["distance"])[:top_k]
            filtered_out = max(0, len(all_candidates) - len(ranked_results))

        ranked_results.sort(key=lambda item: item["distance"])
        for i, item in enumerate(ranked_results, start=1):
            item["rank"] = i

        return {
            "query": cleaned_query,
            "query_type": (query_info or {}).get("query_type", "general"),
            "results": ranked_results,
            "filtered_out_count": filtered_out,
            "has_relevant_context": len(ranked_results) > 0,
        }