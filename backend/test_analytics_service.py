import unittest

from app.analytics.analytics_service import QueryAnalyticsService


class QueryAnalyticsServiceTests(unittest.TestCase):
    def setUp(self):
        self.analytics = QueryAnalyticsService()
        self.analytics.record_query_event({
            "query": "what is CPA",
            "query_type": "factual",
            "status": "success",
            "grounded": False,
            "confidence_level": "Low",
            "confidence_score": 0.2,
            "sources": [{"document_name": "CPA.txt"}],
        })
        self.analytics.record_query_event({
            "query": "what is DBMS",
            "query_type": "factual",
            "status": "success",
            "grounded": False,
            "confidence_level": "Low",
            "confidence_score": 0.3,
            "sources": [{"document_name": "dbms.txt"}],
        })

    def test_document_name_filter_matches_uploaded_file(self):
        result = self.analytics.get_summary(domain="CPA")

        self.assertEqual(result["total_queries"], 1)
        self.assertEqual(result["top_query_themes"][0]["topic"], "cpa")

    def test_topic_filter_matches_when_query_has_no_source(self):
        self.analytics.record_query_event({
            "query": "what is CPA",
            "query_type": "factual",
            "status": "success",
            "grounded": False,
            "confidence_level": "Low",
            "confidence_score": 0.2,
            "sources": [],
        })

        result = self.analytics.get_summary(domain="CPA")

        self.assertEqual(result["total_queries"], 2)

    def test_knowledge_gaps_respect_document_filter(self):
        result = self.analytics.get_knowledge_gaps(domain="CPA")

        self.assertEqual(result["total_gap_events"], 1)
        self.assertEqual(result["gaps"][0]["topic_or_theme"], "cpa")


if __name__ == "__main__":
    unittest.main()
