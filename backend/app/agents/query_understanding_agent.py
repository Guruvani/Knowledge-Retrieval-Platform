import re


class QueryUnderstandingAgent:
    def __init__(self):
        self.comparative_patterns = [
            r"\bcompare\b", r"\bcomparison\b", r"\bdifference\b", r"\bdifferences\b",
            r"\bdifferentiate\b", r"\bdistinguish\b",
            r"\bvs\b", r"\bversus\b", r"\bbetter\b", r"\bcontrast\b", r"\bwhereas\b",
            r"\bbetween\b.+\band\b"
        ]
        self.procedural_patterns = [
            r"\bhow to\b", r"\bhow does\b", r"\bhow do\b", r"\bsteps\b", r"\bprocess\b",
            r"\bprocedure\b", r"\bworkflow\b", r"\bimplement\b", r"\bcreate\b", r"\bbuild\b"
        ]
        self.factual_patterns = [
            r"\bwhat is\b", r"\bwhat are\b", r"\bdefine\b", r"\bdefinition\b",
            r"\bwho\b", r"\bwhen\b", r"\bwhere\b", r"\bexplain\b", r"\bmeaning\b", r"\btell about\b"
        ]
        self.vague_terms = {
            "it", "this", "that", "they", "them", "these", "those",
            "more", "details", "detail", "help", "info", "above", "previous"
        }

    def analyze(self, query: str) -> dict:
        cleaned = (query or "").strip()
        lower = cleaned.lower()
        words = re.findall(r"\b\w+\b", lower)

        if not cleaned or len(words) <= 1:
            return {
                "original_query": query,
                "cleaned_query": cleaned,
                "query_type": "ambiguous",
                "confidence": 0.90,
                "route": "clarification",
                "reason": "Query is too short or incomplete."
            }

        # Treat short/vague reference queries like "explain this" or "tell me more" as ambiguous
        has_vague_ref = any(w in self.vague_terms for w in words)
        if has_vague_ref and len(words) <= 4 and not re.search(r"\b(what is|how does|differentiate|compare)\b", lower):
            return {
                "original_query": query,
                "cleaned_query": cleaned,
                "query_type": "ambiguous",
                "confidence": 0.88,
                "route": "clarification",
                "reason": "Query uses vague reference terms without specifying the exact topic."
            }

        if any(re.search(p, lower) for p in self.comparative_patterns):
            return {
                "original_query": query,
                "cleaned_query": cleaned,
                "query_type": "comparative",
                "confidence": 0.90,
                "route": "retrieval",
                "reason": "Matched comparative intent keywords."
            }

        if any(re.search(p, lower) for p in self.procedural_patterns):
            return {
                "original_query": query,
                "cleaned_query": cleaned,
                "query_type": "procedural",
                "confidence": 0.88,
                "route": "retrieval",
                "reason": "Matched procedural/how-to intent keywords."
            }

        if any(re.search(p, lower) for p in self.factual_patterns) or len(words) >= 3:
            conf = 0.90 if any(re.search(p, lower) for p in self.factual_patterns) else 0.72
            return {
                "original_query": query,
                "cleaned_query": cleaned,
                "query_type": "factual",
                "confidence": conf,
                "route": "retrieval",
                "reason": "Matched factual/informational query pattern."
            }

        return {
            "original_query": query,
            "cleaned_query": cleaned,
            "query_type": "ambiguous",
            "confidence": 0.70,
            "route": "clarification",
            "reason": "Unable to determine clear intent."
        }
