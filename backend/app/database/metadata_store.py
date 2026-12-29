import os
from datetime import datetime, timezone
from pymongo import MongoClient # type: ignore


class MetadataStore:
    def __init__(self, uri: str | None = None, db_name: str = "rag_system"):
        uri = uri or os.getenv("MONGO_URI") or os.getenv("MONGODB_URI") or "mongodb://localhost:27017/"
        self.client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self.db = self.client[db_name]
        self.documents = self.db["documents"]
        self.chunks = self.db["chunks"]

    def save_ingestion_metadata(self, ingestion_result: dict) -> dict:
        doc_name = ingestion_result.get("document_name", "unknown")
        chunks = ingestion_result.get("chunks", [])
        now = datetime.now(timezone.utc)

        doc_record = {
            "document_name": doc_name,
            "file_type": ingestion_result.get("file_type", doc_name.split(".")[-1].lower()),
            "total_chunks": len(chunks),
            "updated_at": now,
        }
        self.documents.update_one(
            {"document_name": doc_name},
            {"$set": doc_record, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )

        saved_chunks = 0
        for idx, chunk in enumerate(chunks, start=1):
            meta = chunk.get("metadata", {})
            chunk_num = meta.get("chunk_number", idx)
            chunk_id = chunk.get("chunk_id") or f"{doc_name}_chunk_{chunk_num}"
            text = chunk.get("text", "")

            chunk_record = {
                "chunk_id": chunk_id,
                "document_name": doc_name,
                "chunk_number": chunk_num,
                "page": meta.get("page", 1),
                "text_length": len(text),
                "text_preview": text[:160],
                "updated_at": now,
            }
            self.chunks.update_one(
                {"chunk_id": chunk_id},
                {"$set": chunk_record, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
            saved_chunks += 1

        return {"document_name": doc_name, "saved_chunks": saved_chunks}

    def get_counts(self) -> dict:
        return {
            "documents": self.documents.count_documents({}),
            "chunks": self.chunks.count_documents({}),
        }
