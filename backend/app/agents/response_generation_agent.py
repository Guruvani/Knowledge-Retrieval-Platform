import re


class ResponseGenerationAgent:
    def __init__(self, min_grounded_score: float = 0.50):
        self.min_grounded_score = min_grounded_score

    def _clean_text(self, text: str) -> str:
        s = (text or "").replace("\r", "\n")
        s = re.sub(r"\s+", " ", s)
        s = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", s, flags=re.IGNORECASE)
        return s.replace("|", "/").strip()

    def _score_sentence(self, sent: str, focus_kw: set[str], doc_rank: int) -> float:
        s = sent.strip()
        low = s.lower()
        score = float(max(0, 10 - doc_rank))

        # Strong boost if sentence explicitly contains focus keyword (e.g. normalization)
        kw_hits = sum(1 for kw in focus_kw if re.search(rf"\b{re.escape(kw)}\b", low))
        score += kw_hits * 5.0

        # Boost definitional / explanatory phrasing
        if re.search(
            r"\b(is a process|is the process|refers to|defined as|used to|eliminates|reduces|prevents|organizes|normal form|1nf|2nf|3nf|bcnf|redundancy|anomal|functional dependency)\b",
            low,
        ):
            score += 3.0

        # Penalize generic/unrelated filler sentences when focus keyword is not present
        if focus_kw and kw_hits == 0:
            score -= 4.0

        if re.search(r"\bnot presen\b", low):
            score -= 6.0

        if re.search(r"\b(from the query|in the query|absent from|cosine similarity)\b", low):
            score -= 5.0

        return score

    def _extract_points(self, text: str, focus_kw: set[str], doc_rank: int) -> list[tuple[float, str]]:
        cleaned = self._clean_text(text)
        if not cleaned:
            return []

        raw_parts = re.split(r"(?<=[.!?])\s+", cleaned)
        scored: list[tuple[float, str]] = []
        seen = set()

        for part in raw_parts:
            p = re.sub(r"^[A-Z]\.\s+", "", part.strip())
            p = re.sub(r"^\d+\)\s*", "", p).strip(" -•;:")
            if len(p) < 20 or re.search(r"\bnot presen\b", p.lower()):
                continue
            key = re.sub(r"\W+", "", p.lower())[:90]
            if key and key not in seen:
                seen.add(key)
                if not p.endswith((".", "!", "?")):
                    p = p + "."
                sc = self._score_sentence(p, focus_kw, doc_rank)
                scored.append((sc, p))

        return scored

    def _extract_focus_keywords(self, query: str, focus_topic: str | None = None) -> set[str]:
        stop = {
            "tell", "about", "what", "is", "are", "the", "a", "an", "of", "in",
            "on", "to", "for", "and", "or", "explain", "define", "describe", "how", "more"
        }
        source_text = focus_topic if focus_topic else (query or "")
        words = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", source_text)]
        kw = {w for w in words if len(w) > 2 and w not in stop}
        if not kw and focus_topic:
            kw = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", focus_topic) if len(w) > 2}
        return kw

    def _extract_compared_topics(self, query: str) -> tuple[str | None, str | None, bool]:
        q = (query or "").strip()
        if not q:
            return None, None, False

        patterns = [
            r"(?:differentiate|compare|contrast|distinguish)\s+(?:between\s+)?(.+?)\s+(?:and|vs\.?|versus)\s+(.+)",
            r"(?:difference|differences)\s+between\s+(.+?)\s+and\s+(.+)",
            r"(.+?)\s+(?:vs\.?|versus)\s+(.+)",
        ]
        for pat in patterns:
            m = re.search(pat, q, flags=re.IGNORECASE)
            if m:
                t1 = re.sub(r"[?.!]+$", "", m.group(1)).strip(" :,-")
                t2 = re.sub(r"[?.!]+$", "", m.group(2)).strip(" :,-")
                if t1 and t2:
                    same_topic = t1.lower() == t2.lower()
                    return t1.title(), t2.title(), same_topic
        return None, None, False

    def _topic_keywords(self, topic: str) -> set[str]:
        stop = {"the", "a", "an", "model", "models", "database", "databases", "system", "of", "in", "to", "for", "and", "or"}
        words = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", topic or "")]
        meaningful = {w for w in words if len(w) > 2 and w not in stop}
        return meaningful or {w for w in words if len(w) > 1}

    def generate(self, query: str, retrieval_output: dict, query_info: dict | None = None) -> dict:
        query_type = (query_info or {}).get("query_type") or (retrieval_output or {}).get("query_type", "general")
        route = (query_info or {}).get("route", "retrieval")
        focus_topic = (query_info or {}).get("focus_topic")

        if query_type == "ambiguous" or route == "clarification":
            return {
                "query": query,
                "query_type": "ambiguous",
                "format": "text",
                "answer": (
                    "Your query seems ambiguous or lacks specific context. "
                    "Please specify the exact topic or concept from your uploaded documents (for example, 'What is RAG?' or 'Differentiate between network database and relational database')."
                ),
                "confidence_level": "Low",
                "confidence_score": 0.0,
                "sources": [],
                "grounded": False,
            }

        results = (retrieval_output or {}).get("results", [])
        has_context = bool((retrieval_output or {}).get("has_relevant_context", False)) and len(results) > 0

        if not has_context:
            return {
                "query": query,
                "query_type": query_type,
                "format": "text",
                "answer": "I could not find sufficiently relevant information in the knowledge base to answer this question accurately.",
                "confidence_level": "Low",
                "confidence_score": 0.0,
                "sources": [],
                "grounded": False,
            }

        top_score = max(item.get("relevance_score", 0.0) for item in results)
        if top_score >= 0.75:
            conf_level = "High"
        elif top_score >= 0.50:
            conf_level = "Medium"
        else:
            conf_level = "Low"

        focus_kw = self._extract_focus_keywords(query, focus_topic=focus_topic)

        all_scored: list[tuple[float, str]] = []
        seen_points = set()
        sources = []
        seen_sources = set()
        topic_a_entries = []
        topic_b_entries = []
        detail_rows = []

        topic_a, topic_b, same_topic = self._extract_compared_topics(query)
        kw_a = self._topic_keywords(topic_a or "")
        kw_b = self._topic_keywords(topic_b or "")

        for idx, item in enumerate(results[:6]):
            raw_text = item.get("text", "")
            pts = self._extract_points(raw_text, focus_kw, idx)

            meta = item.get("metadata", {})
            doc_name = meta.get("document_name", "unknown")
            chunk_num = meta.get("chunk_number")
            page = meta.get("page", 1)
            src_label = f"{doc_name}, Chunk #{chunk_num}, p.{page}"

            for sc, pt in pts:
                pkey = re.sub(r"\W+", "", pt.lower())[:90]
                if pkey and pkey not in seen_points:
                    seen_points.add(pkey)
                    all_scored.append((sc, pt))

                    if len(detail_rows) < 4:
                        detail_rows.append(f"| Key Point #{len(detail_rows) + 1} | {pt} | {src_label} |")

                lower_pt = pt.lower()
                hit_a = any(k in lower_pt for k in kw_a) if kw_a else False
                hit_b = any(k in lower_pt for k in kw_b) if kw_b else False

                entry = f"{pt} ({src_label})"
                if hit_a and not hit_b:
                    if entry not in topic_a_entries:
                        topic_a_entries.append(entry)
                elif hit_b and not hit_a:
                    if entry not in topic_b_entries:
                        topic_b_entries.append(entry)
                elif hit_a and hit_b:
                    if entry not in topic_a_entries:
                        topic_a_entries.append(entry)
                    if entry not in topic_b_entries:
                        topic_b_entries.append(entry)

            src_key = (doc_name, chunk_num, page)
            if src_key not in seen_sources:
                seen_sources.add(src_key)
                sources.append({
                    "document_name": doc_name,
                    "chunk_number": chunk_num,
                    "page": page,
                    "relevance_score": item.get("relevance_score", 0.0),
                })

        if top_score < self.min_grounded_score:
            return {
                "query": query,
                "query_type": "ambiguous",
                "format": "text",
                "answer": (
                    f"I could not find strong, direct information for '{query}' in your uploaded documents. "
                    "Please clarify what specific topic or concept you would like to ask about."
                ),
                "confidence_level": "Low",
                "confidence_score": round(float(top_score), 4),
                "sources": [],
                "grounded": False,
            }

        if query_type == "comparative" and topic_a and topic_b and not same_topic:
            row_labels = ["Overview", "Key Structure & Features", "Additional Details"]
            rows = []
            max_rows = max(len(topic_a_entries), len(topic_b_entries), 1)
            for i in range(min(max_rows, 3)):
                label = row_labels[i] if i < len(row_labels) else f"Point #{i + 1}"
                val_a = topic_a_entries[i] if i < len(topic_a_entries) else "Not found in retrieved chunks."
                val_b = topic_b_entries[i] if i < len(topic_b_entries) else "Not found in retrieved chunks."
                rows.append(f"| {label} | {val_a} | {val_b} |")

            table_header = f"| Aspect | {topic_a} | {topic_b} |\n| --- | --- | --- |"
            answer = f"Based on your documents (comparative comparison):\n\n{table_header}\n" + "\n".join(rows)
            out_format = "table"
        elif query_type == "comparative":
            note = "Both sides of your query refer to the same topic; showing clean extracted points:\n\n" if same_topic else "Based on your documents (comparative summary):\n\n"
            table_header = "| Summary Item | Details | Source |\n| --- | --- | --- |"
            rows = detail_rows if detail_rows else [f"| Key Point #1 | Clean details not available in top retrieved chunks. | {sources[0]['document_name']} |"]
            answer = note + table_header + "\n" + "\n".join(rows)
            out_format = "table"
        else:
            all_scored.sort(key=lambda x: x[0], reverse=True)
            best_pts = [pt for sc, pt in all_scored if sc > 0][:3]
            if not best_pts and all_scored:
                best_pts = [all_scored[0][1]]
            body = " ".join(best_pts) if best_pts else self._clean_text(results[0].get("text", ""))[:350]
            answer = f"Based on your documents ({query_type} query): {body}"
            out_format = "text"

        return {
            "query": query,
            "query_type": query_type,
            "format": out_format,
            "answer": answer,
            "confidence_level": conf_level,
            "confidence_score": round(float(top_score), 4),
            "sources": sources,
            "grounded": True,
        }
