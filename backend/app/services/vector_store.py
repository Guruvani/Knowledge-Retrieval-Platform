from collections import Counter
from pathlib import Path
import chromadb

BASE_DIR = Path(__file__).resolve().parents[2]
CHROMA_PATH = BASE_DIR / "chroma_data"


class VectorStore:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        self.collection = self.client.get_or_create_collection(
            name="knowledge_documents",
            metadata={"hnsw:space": "cosine"},
        )
        print("ChromaDB connected successfully!")

    def store_chunks(self, chunks, embeddings):
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks and embeddings must match.")
        if not chunks:
            return

        max_batch_size = self.client.get_max_batch_size()
        stored_count = 0

        for start in range(0, len(chunks), max_batch_size):
            chunk_batch = chunks[start : start + max_batch_size]
            ids = []
            documents = []
            metadatas = []

            for chunk in chunk_batch:
                ids.append(chunk["chunk_id"])
                documents.append(chunk["text"])
                metadata = {
                    "document_name": chunk["document_name"],
                    "chunk_number": chunk["chunk_number"],
                }
                if chunk.get("page") is not None:
                    metadata["page"] = chunk["page"]
                if chunk.get("section") is not None:
                    metadata["section"] = str(chunk["section"])
                metadatas.append(metadata)

            self.collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings[start : start + max_batch_size],
                metadatas=metadatas,
            )
            stored_count += len(ids)

        print(f"Successfully stored {stored_count} chunks!")

    def get_max_batch_size(self) -> int:
        return self.client.get_max_batch_size()

    def list_documents(self) -> list[dict]:
        total = self.collection.count()
        if total == 0:
            return []
        data = self.collection.get(include=["metadatas"])
        metas = data.get("metadatas") or []
        counts = Counter(
            m.get("document_name", "unknown")
            for m in metas
            if isinstance(m, dict) and m.get("document_name")
        )
        return [
            {"document_name": name, "chunks": count}
            for name, count in sorted(counts.items(), key=lambda x: x[0].lower())
        ]

    def delete_document(self, document_name: str) -> int:
        if self.collection.count() == 0 or not document_name:
            return 0
        existing = self.collection.get(where={"document_name": document_name})
        deleted_count = len(existing.get("ids") or [])
        if deleted_count > 0:
            self.collection.delete(where={"document_name": document_name})
        return deleted_count

    def search_similar(self, query_embedding, top_k=3, document_names: list[str] | None = None):
        if self.collection.count() == 0:
            return []

        if document_names is not None:
            cleaned_names = [d for d in document_names if d]
            if len(cleaned_names) == 0:
                return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
            where_filter = (
                {"document_name": cleaned_names[0]}
                if len(cleaned_names) == 1
                else {"document_name": {"$in": cleaned_names}}
            )
            matching = self.collection.get(where=where_filter)
            available = len(matching.get("ids") or [])
            if available == 0:
                return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
            return self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(top_k, available),
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )

        return self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.collection.count()),
            include=["documents", "metadatas", "distances"],
        )

    def get_total_chunks(self):
        return self.collection.count()
