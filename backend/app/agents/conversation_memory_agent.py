import json
from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parents[2]
MEMORY_FILE = BASE_DIR / "conversation_memory.json"


class ConversationMemoryAgent:
    def __init__(self, max_turns: int = 12):
        self.max_turns = max_turns
        self.sessions: dict[str, dict] = self._load_sessions()

    def _load_sessions(self) -> dict[str, dict]:
        if not MEMORY_FILE.exists():
            return {}
        try:
            data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_sessions(self) -> None:
        try:
            MEMORY_FILE.write_text(json.dumps(self.sessions, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _get_session(self, session_id: str) -> dict:
        sid = session_id or "default_session"
        if sid not in self.sessions:
            self.sessions[sid] = {
                "turns": [],
                "pending_clarification": None,
                "last_topic": None,
                "last_documents": [],
            }
        return self.sessions[sid]

    def get_pending_clarification(self, session_id: str) -> dict | None:
        session = self._get_session(session_id)
        return session.get("pending_clarification")

    def set_pending_clarification(self, session_id: str, payload: dict | None) -> None:
        session = self._get_session(session_id)
        session["pending_clarification"] = payload
        self._save_sessions()

    def _extract_topic_hint(self, query: str) -> str | None:
        q = (query or "").strip()
        if not q:
            return None

        clar_match = re.search(r"\(clarification:\s*(.+?)\)\s*$", q, flags=re.IGNORECASE)
        if clar_match:
            q = clar_match.group(1).strip()

        cleaned = re.sub(
            r"^(?:please\s+)?(?:differentiate|compare|contrast|distinguish)\s+(?:between\s+)?",
            "",
            q,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(
            r"^(?:what\s+(?:is|are)|how\s+(?:does|do|to)|tell\s+(?:me\s+)?about|explain|define|describe|show)\s+(?:the\s+|a\s+|an\s+)?",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\(context topic:.*?\)", "", cleaned, flags=re.IGNORECASE).strip(" ?.,!\"'")

        low_words = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", cleaned)]
        follow_only = {
            "more", "details", "detail", "example", "examples", "why", "how",
            "also", "continue", "it", "its", "this", "that", "they", "them"
        }
        if not low_words or all(w in follow_only for w in low_words):
            return None

        cleaned = re.split(
            r"\b(?:in\s+relational\s+databases|in\s+a\s+database|in\s+your\s+documents|for\s+me)\b",
            cleaned,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ?.,!\"'-")

        words = cleaned.split()
        if not words:
            return None

        concise = " ".join(words[:5]).strip()
        return concise.title() if concise.islower() else concise

    def get_relevant_context(self, session_id: str, current_query: str) -> dict:
        session = self._get_session(session_id)
        recent_turns = session["turns"][-3:]
        low = (current_query or "").lower().strip()
        words = re.findall(r"\b\w+\b", low)

        follow_up_markers = {
            "it", "its", "this", "that", "they", "them", "their",
            "more", "details", "example", "examples", "why", "how", "also", "continue"
        }
        is_follow_up = any(w in follow_up_markers for w in words) and len(words) <= 8

        last_topic = session.get("last_topic")
        last_docs = session.get("last_documents", [])[-3:]

        resolved_query = (current_query or "").strip()
        if is_follow_up and last_topic and last_topic.lower() not in low:
            resolved_query = f"{resolved_query} (context topic: {last_topic})"

        return {
            "is_follow_up": is_follow_up,
            "last_topic": last_topic,
            "last_documents": last_docs,
            "resolved_query": resolved_query,
            "recent_turns": recent_turns,
        }

    def record_turn(
        self,
        session_id: str,
        user_query: str,
        response_payload: dict,
        query_info: dict | None = None,
    ) -> None:
        session = self._get_session(session_id)
        topic = self._extract_topic_hint(user_query) or session.get("last_topic")
        if topic:
            session["last_topic"] = topic

        sources = (response_payload or {}).get("sources", [])
        docs = [s.get("document_name") for s in sources if s.get("document_name")]
        if docs:
            session["last_documents"] = list(dict.fromkeys(session.get("last_documents", []) + docs))[-5:]

        session["turns"].append({
            "query": user_query,
            "query_type": (query_info or {}).get("query_type") or (response_payload or {}).get("query_type"),
            "answer_preview": ((response_payload or {}).get("answer") or "")[:240],
            "topic": topic,
            "documents": docs,
        })
        if len(session["turns"]) > self.max_turns:
            session["turns"] = session["turns"][-self.max_turns:]
        self._save_sessions()

    def get_history(self, session_id: str) -> dict:
        session = self._get_session(session_id)
        return {
            "session_id": session_id or "default_session",
            "turns": session["turns"],
            "last_topic": session.get("last_topic"),
            "last_documents": session.get("last_documents", []),
            "has_pending_clarification": session.get("pending_clarification") is not None,
        }

    def reset_session(self, session_id: str) -> None:
        sid = session_id or "default_session"
        self.sessions[sid] = {
            "turns": [],
            "pending_clarification": None,
            "last_topic": None,
            "last_documents": [],
        }
        self._save_sessions()
