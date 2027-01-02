import unittest

from app.services.vector_store import VectorStore


class FakeCollection:
    def __init__(self):
        self.upsert_batches = []

    def upsert(self, **kwargs):
        self.upsert_batches.append(kwargs)


class FakeClient:
    def __init__(self, max_batch_size):
        self.max_batch_size = max_batch_size

    def get_max_batch_size(self):
        return self.max_batch_size


class VectorStoreBatchingTests(unittest.TestCase):
    def test_store_chunks_splits_requests_at_chroma_batch_limit(self):
        store = object.__new__(VectorStore)
        store.client = FakeClient(max_batch_size=5461)
        store.collection = FakeCollection()
        chunks = [
            {
                "chunk_id": f"document_chunk_{index}",
                "document_name": "document.pdf",
                "chunk_number": index,
                "text": f"chunk {index}",
                "page": 1,
            }
            for index in range(5710)
        ]
        embeddings = [[float(index)] for index in range(5710)]

        store.store_chunks(chunks, embeddings)

        self.assertEqual([len(batch["ids"]) for batch in store.collection.upsert_batches], [5461, 249])
        self.assertEqual(
            [batch["ids"][0] for batch in store.collection.upsert_batches],
            ["document_chunk_0", "document_chunk_5461"],
        )
        self.assertEqual(
            [batch["embeddings"][0] for batch in store.collection.upsert_batches],
            [[0.0], [5461.0]],
        )


if __name__ == "__main__":
    unittest.main()
