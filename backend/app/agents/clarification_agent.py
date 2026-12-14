import re


class ClarificationAgent:
    def __init__(self):
        self.vague_terms = {
            "it", "this", "that", "they", "them", "these", "those",
            "more", "details", "detail", "help", "info", "above", "previous"
        }

    def _has_multi_part_intent(self, lower_query: str) -> list[str]:
        parts = re.split(r"\s+(?:and also|also|and|plus)\s+", lower_query)
        distinct_parts = [p.strip() for p in parts if len(p.strip()) >= 8]
        if len(distinct_parts) >= 2:
            question_like = [
                p for p in distinct_parts
                if re.search(r"\b(what|how|why|when|where|explain|define|compare|differentiate|tell|list|show)\b", p)
            ]
            if len(question_like) >= 2:
                return question_like
        return []

    def needs_clarification(self, query: str, query_info: dict, memory_context: dict | None = None) -> dict:
        cleaned = (query or "").strip()
        lower = cleaned.lower()
        words = re.findall(r"\b\w+\b", lower)
        q_type = (query_info or {}).get("query_type", "general")
        route = (query_info or {}).get("route", "retrieval")

        has_active_topic = bool((memory_context or {}).get("last_topic"))

        if not cleaned or len(words) == 0:
            return {
                "needs_clarification": True,
                "reason": "Query is empty.",
                "follow_up_question": "What specific topic or question from your documents would you like help with?",
                "sub_queries": [],
            }

        # Clear question / topic queries like "what is normalization" or "Normalization" should not be blocked
        if re.search(r"\b(what is|what are|define|explain|tell about|how does|how to|differentiate|compare)\b", lower):
            return {
                "needs_clarification": False,
                "reason": "Query states a clear question or topic.",
                "follow_up_question": None,
                "sub_queries": [],
            }

        if len(words) == 1 and words[0] not in self.vague_terms:
            return {
                "needs_clarification": False,
                "reason": "Single-word topic query is clear for retrieval.",
                "follow_up_question": None,
                "sub_queries": [],
            }

        has_vague = any(w in self.vague_terms for w in words)
        if (q_type == "ambiguous" or route == "clarification") and not re.search(r"\b(what is|what are|define|explain|tell about|how does|how to|differentiate|compare)\b", lower):
            return {
                "needs_clarification": True,
                "reason": "Query uses an ambiguous reference without context.",
                "follow_up_question": (
                    "Which specific topic, concept, or document section are you referring to "
                    "(for example, 'Normalization', 'RAG', or 'Network vs Relational database')?"
                ),
                "sub_queries": [],
            }

        if has_vague and len(words) <= 3 and not has_active_topic:
            return {
                "needs_clarification": True,
                "reason": "Reference term used without prior conversation context.",
                "follow_up_question": "Could you specify what 'this' or 'it' refers to in your uploaded documents?",
                "sub_queries": [],
            }

        multi_parts = self._has_multi_part_intent(lower)
        if multi_parts:
            return {
                "needs_clarification": True,
                "reason": "Query contains multiple distinct questions/requirements.",
                "follow_up_question": (
                    f"Your query has multiple parts ({len(multi_parts)} parts). "
                    "Would you like me to answer all of them together, or should we start with one specific part first?"
                ),
                "sub_queries": multi_parts,
            }

        return {
            "needs_clarification": False,
            "reason": "Query is clear enough for direct processing.",
            "follow_up_question": None,
            "sub_queries": [],
        }

    def refine_query(self, original_query: str, clarification_response: str) -> str:
        orig = (original_query or "").strip().rstrip("?.!")
        clar = (clarification_response or "").strip().rstrip("?.!")

        if not orig:
            return clar
        if not clar:
            return orig

        low_clar = clar.lower()
        if low_clar in {"all", "both", "yes", "answer all", "all of them"}:
            return orig

        if len(orig.split()) <= 4 and re.search(r"\b(this|that|it|more|details|explain|tell)\b", orig.lower()):
            return f"{orig} regarding {clar}"

        return f"{orig} (clarification: {clar})"
