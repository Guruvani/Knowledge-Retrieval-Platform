import re

from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore


class RetrievalAgent:
    _QUERY_STOP_WORDS = {
        "what", "is", "are", "the", "a", "an", "of", "in", "on", "to", "for",
        "and", "or", "explain", "define", "definition", "meaning", "about",
    }

    def __init__(self, embedding_service=None, vector_store=None, max_distance: float = 1.8):
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_store = vector_store or VectorStore()
        self.max_distance = max_distance

    @staticmethod
    def _acronym_expansion(text: str, acronym: str) -> str | None:
        words = re.findall(r"[A-Za-z]+", text or "")
        width = len(acronym)
        for start in range(len(words) - width + 1):
            phrase = words[start : start + width]
            if "".join(word[0].lower() for word in phrase) == acronym:
                return " ".join(phrase)
        return None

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

        document_names = allowed_documents
        if document_names is None:
            document_names = [
                item["document_name"]
                for item in self.vector_store.list_documents()
                if item.get("document_name")
            ]

        query_terms = {
            word.lower()
            for word in re.findall(r"[A-Za-z0-9]+", cleaned_query)
            if word.lower() not in self._QUERY_STOP_WORDS
        }
        acronym_documents = [
            name
            for name in document_names
            if name.rsplit(".", 1)[0].lower() in query_terms
        ]

        raw_results = [raw]
        if acronym_documents:
            raw_results.append(
                self.vector_store.search_similar(
                    query_embedding=query_embedding,
                    top_k=max(top_k, 100),
                    document_names=acronym_documents,
                )
            )

        all_candidates = []
        ranked_results = []
        filtered_out = 0
        seen_chunks = set()

        for raw_result in raw_results:
            docs = (raw_result or {}).get("documents", [[]])[0] or []
            metas = (raw_result or {}).get("metadatas", [[]])[0] or []
            dists = (raw_result or {}).get("distances", [[]])[0] or []

            for idx, doc_text in enumerate(docs):
                dist = float(dists[idx]) if idx < len(dists) else 1.0
                meta = dict(metas[idx]) if idx < len(metas) and isinstance(metas[idx], dict) else {}
                doc_name = meta.get("document_name", "unknown")
                chunk_number = meta.get("chunk_number")
                dedupe_key = (doc_name, chunk_number, doc_text)
                if dedupe_key in seen_chunks:
                    continue
                seen_chunks.add(dedupe_key)

                relevance_score = round(max(0.0, min(1.0, 1.0 - (dist / 2.0))), 4)
                result_metadata = {
                    "document_name": doc_name,
                    "chunk_number": chunk_number,
                    "page": meta.get("page", 1),
                }

                candidate = {
                    "rank": 0,
                    "text": doc_text,
                    "distance": round(dist, 4),
                    "relevance_score": relevance_score,
                    "metadata": result_metadata,
                }
                all_candidates.append(candidate)

                if dist > self.max_distance:
                    filtered_out += 1
                    continue

                ranked_results.append(candidate)

        expansions_by_document = {}
        for candidate in sorted(
            all_candidates,
            key=lambda item: item["metadata"].get("chunk_number") or float("inf"),
        ):
            doc_name = candidate["metadata"]["document_name"]
            acronym = doc_name.rsplit(".", 1)[0].lower()
            if acronym in query_terms and doc_name not in expansions_by_document:
                expansion = self._acronym_expansion(candidate["text"], acronym)
                if expansion:
                    expansions_by_document[doc_name] = expansion

        for candidate in all_candidates:
            doc_name = candidate["metadata"]["document_name"]
            expansion = expansions_by_document.get(doc_name)
            if expansion and re.search(
                rf"\b{re.escape(expansion)}\b",
                candidate["text"],
                flags=re.IGNORECASE,
            ):
                candidate["metadata"]["matched_acronym_expansion"] = expansion

        if not ranked_results and all_candidates:
            ranked_results = sorted(all_candidates, key=lambda item: item["distance"])[:top_k]
            filtered_out = max(0, len(all_candidates) - len(ranked_results))

        ranked_results.sort(
            key=lambda item: (
                not bool(item["metadata"].get("matched_acronym_expansion")),
                item["distance"],
            )
        )
        ranked_results = ranked_results[:top_k]
        for i, item in enumerate(ranked_results, start=1):
            item["rank"] = i

        return {
            "query": cleaned_query,
            "query_type": (query_info or {}).get("query_type", "general"),
            "results": ranked_results,
            "filtered_out_count": filtered_out,
            "has_relevant_context": len(ranked_results) > 0,
        }
