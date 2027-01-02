import unittest

from app.agents.response_generation_agent import ResponseGenerationAgent
from app.retrieval.retrieval_agent import RetrievalAgent


class FakeEmbeddingService:
    def generate_embedding(self, query):
        return [float(len(query))]


class FakeVectorStore:
    def __init__(self, distance):
        self.distance = distance

    def search_similar(self, query_embedding, top_k, document_names=None):
        self.search_args = (query_embedding, top_k, document_names)
        return {
            "documents": [["The Consumer Protection Act, 2019 is a law in India that protects buyers from unfair trade."]],
            "metadatas": [[{"document_name": "CPA.txt", "chunk_number": 1, "page": 1}]],
            "distances": [[self.distance]],
        }

    def list_documents(self):
        return [{"document_name": "CPA.txt"}]


class AcronymVectorStore:
    def __init__(self):
        self.chunks = [
            {
                "text": "The Consumer Protection Act, 2019 is a law in India that protects buyers from unfair trade.",
                "metadata": {"document_name": "CPA.txt", "chunk_number": 1, "page": 1},
                "distance": 0.9,
            },
            {
                "text": "Mediation introduces mediation cells attached to consumer commissions.",
                "metadata": {"document_name": "CPA.txt", "chunk_number": 2, "page": 1},
                "distance": 0.7,
            },
        ]

    def list_documents(self):
        return [{"document_name": "CPA.txt"}]

    def search_similar(self, query_embedding, top_k, document_names=None):
        chunks = self.chunks
        if document_names is not None:
            chunks = [chunk for chunk in chunks if chunk["metadata"]["document_name"] in document_names]
        chunks = sorted(chunks, key=lambda chunk: chunk["distance"])[:top_k]
        return {
            "documents": [[chunk["text"] for chunk in chunks]],
            "metadatas": [[chunk["metadata"] for chunk in chunks]],
            "distances": [[chunk["distance"] for chunk in chunks]],
        }


class RetrievalAgentTests(unittest.TestCase):
    def test_keeps_relevant_chunk_beyond_old_distance_cutoff(self):
        agent = RetrievalAgent(
            embedding_service=FakeEmbeddingService(),
            vector_store=FakeVectorStore(distance=0.8557),
        )

        result = agent.retrieve("what is CPA")

        self.assertTrue(result["has_relevant_context"])
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["relevance_score"], 0.5721)

    def test_falls_back_to_best_chunk_when_all_exceed_max_distance(self):
        agent = RetrievalAgent(
            embedding_service=FakeEmbeddingService(),
            vector_store=FakeVectorStore(distance=1.95),
        )

        result = agent.retrieve("what is CPA")

        self.assertTrue(result["has_relevant_context"])
        self.assertEqual(result["results"][0]["distance"], 1.95)

    def test_document_name_can_ground_acronym_question(self):
        retrieval_output = {
            "has_relevant_context": True,
            "results": [{
                "text": "The Consumer Protection Act, 2019 is a law in India that protects buyers from unfair trade.",
                "relevance_score": 0.5722,
                "metadata": {
                    "document_name": "CPA.txt",
                    "chunk_number": 1,
                    "page": 1,
                    "matched_acronym_expansion": "Consumer Protection Act",
                },
            }],
        }

        result = ResponseGenerationAgent().generate(
            "what is CPA",
            retrieval_output,
            {"query_type": "factual", "route": "retrieval"},
        )

        self.assertTrue(result["grounded"])
        self.assertIn("Consumer Protection Act", result["answer"])
        self.assertEqual(result["confidence_level"], "High")

    def test_acronym_document_retrieval_prioritizes_matching_full_name(self):
        agent = RetrievalAgent(
            embedding_service=FakeEmbeddingService(),
            vector_store=AcronymVectorStore(),
        )

        retrieval = agent.retrieve("what is cpa", allowed_documents=["CPA.txt"])
        result = ResponseGenerationAgent().generate(
            "what is cpa",
            retrieval,
            {"query_type": "factual", "route": "retrieval"},
        )

        self.assertEqual(retrieval["results"][0]["metadata"]["chunk_number"], 1)
        self.assertEqual(
            retrieval["results"][0]["metadata"]["matched_acronym_expansion"],
            "Consumer Protection Act",
        )
        self.assertLessEqual(len(retrieval["results"]), 5)
        self.assertTrue(result["grounded"])
        self.assertIn("Consumer Protection Act", result["answer"])
        self.assertIn("is a law", result["answer"])
        self.assertNotIn("Mediation", result["answer"])
        self.assertEqual(result["confidence_level"], "High")

    def test_direct_dbms_definition_is_high_confidence_and_concise(self):
        retrieval_output = {
            "has_relevant_context": True,
            "results": [{
                "text": "DBMS (Database Management System) A Database Management System (DBMS) is software used to create databases.",
                "relevance_score": 0.6846,
                "metadata": {"document_name": "dbms.txt", "chunk_number": 1, "page": 1},
            }, {
                "text": "Hierarchical DBMS organizes data in a tree-like structure.",
                "relevance_score": 0.65,
                "metadata": {"document_name": "dbms.txt", "chunk_number": 21, "page": 1},
            }],
        }

        result = ResponseGenerationAgent().generate(
            "what is dbms",
            retrieval_output,
            {"query_type": "factual", "route": "retrieval"},
        )

        self.assertEqual(result["confidence_level"], "High")
        self.assertEqual(result["confidence_score"], 0.75)
        self.assertIn("Database Management System", result["answer"])
        self.assertNotIn("Hierarchical", result["answer"])
        self.assertNotIn("widely used", result["answer"])


if __name__ == "__main__":
    unittest.main()
