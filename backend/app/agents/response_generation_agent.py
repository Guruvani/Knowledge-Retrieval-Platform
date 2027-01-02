import re


class ResponseGenerationAgent:
    def __init__(self, min_grounded_score: float = 0.50):
        self.min_grounded_score = min_grounded_score

    def _clean_text(self, text: str) -> str:
        s = (text or "").replace("\r", "\n")
        # Turn pipe-separated structured fields (e.g. CSV rows) into clean sentence boundaries
        s = re.sub(r"\s*\|\s*", ". ", s)
        s = re.sub(r"\s+", " ", s)
        s = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", s, flags=re.IGNORECASE)
        s = re.sub(r"\.\s*\.+", ". ", s)
        return s.strip()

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

        if re.search(r"\b(not presen|presen dbms|stored i form)\b", low):
            score -= 8.0
        if re.search(r"\b(unit\s+[ivx]+|sub queries,\s*views,\s*triggers)\b", low):
            score -= 8.0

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
            # Repair fragments starting with lowercase continuation words like 'leaves, flowers...'
            if p and p[0].islower() and len(p) >= 12 and not re.match(r"^(is|are|was|were|has|have|had|can|could|will|would|may|might|to|of|in|on|for|with|and|or)\b", p.lower()):
                p = p[0].upper() + p[1:]
            if len(p) < 18 or re.search(r"\bnot presen\b", p.lower()):
                continue
            # Drop JSON/metadata snippets, ellipsis-cut strings, and syllabus UNIT headings
            if any(tok in p.lower() for tok in ['"page_number"', '"token_count"', '"section":', '} {', '...",', 'unit i:', 'unit ii:', 'unit iii:', 'unit iv:', 'unit v:']):
                continue
            if re.search(r"\.{2,}", part):
                continue
            # Drop obvious dangling fragments ending with prepositions/articles/conjunctions
            if re.search(r"\b(the|a|an|of|to|in|for|with|and|or|by|on|at|as)$", re.sub(r"[.!?]+$", "", p), flags=re.IGNORECASE):
                continue
            key = re.sub(r"\W+", "", p.lower())[:100]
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

    def _extract_content_words(self, query: str) -> list[str]:
        stop = {
            "what", "is", "are", "was", "were", "the", "a", "an", "of", "in",
            "on", "to", "for", "and", "or", "with", "from", "by", "how", "why",
            "when", "where", "which", "who", "tell", "me", "about", "give",
            "explain", "describe", "define", "list", "show", "differentiate",
            "compare", "between", "versus", "vs",
        }
        return [
            word.lower()
            for word in re.findall(r"[A-Za-z0-9]+", query or "")
            if len(word) > 2 and word.lower() not in stop
        ]

    def _is_direct_definition(
        self,
        text: str,
        content_words: list[str],
        acronym_expansions: list[str],
    ) -> bool:
        definition_pattern = (
            r"\b(?:stands for|refers to|is defined as|means|"
            r"is software|is a (?:type|system|law|process|method|program|platform)|"
            r"is an? (?:system|application|program|platform|process|method|framework))\b"
        )
        sentences = re.split(r"(?<=[.!?])\s+", self._clean_text(text).lower())
        for sentence in sentences:
            query_match = bool(content_words) and all(
                re.search(rf"\b{re.escape(word)}\w*", sentence)
                for word in content_words
            )
            expansion_match = any(
                all(
                    re.search(rf"\b{re.escape(word.lower())}\b", sentence)
                    for word in expansion.split()
                )
                for expansion in acronym_expansions
                if expansion
            )
            if (query_match or expansion_match) and re.search(definition_pattern, sentence):
                return True
        return False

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

        content_words = self._extract_content_words(query)
        focus_kw = self._extract_focus_keywords(query, focus_topic=focus_topic)
        acronym_expansions = [
            str((item.get("metadata") or {}).get("matched_acronym_expansion", ""))
            for item in results[:5]
        ]
        for expansion in acronym_expansions:
            focus_kw.update(self._extract_focus_keywords(expansion))

        top_score = max(item.get("relevance_score", 0.0) for item in results)
        direct_definition = any(
            self._is_direct_definition(
                item.get("text", ""),
                content_words,
                [str((item.get("metadata") or {}).get("matched_acronym_expansion", ""))],
            )
            for item in results[:5]
        )
        if direct_definition:
            top_score = max(top_score, 0.75)

        if top_score >= 0.75:
            conf_level = "High"
        elif top_score >= 0.50:
            conf_level = "Medium"
        else:
            conf_level = "Low"

        # Guard against out-of-KB queries (e.g. 'capital of india', 'planets of solar system')
        # when no meaningful query word appears in retrieved chunks
        if content_words and query_type != "comparative":
            top_chunks_text = [self._clean_text(it.get("text") or "").lower() for it in results[:5]]
            combined_ctx = " ".join(top_chunks_text)
            matched_acronyms = [
                str((item.get("metadata") or {}).get("document_name", "")).rsplit(".", 1)[0]
                for item in results[:5]
                if (item.get("metadata") or {}).get("matched_acronym_expansion")
            ]
            matching_text = (
                combined_ctx
                + " "
                + " ".join(acronym_expansions + matched_acronyms).lower()
            )
            matched_words = [
                w for w in content_words if re.search(rf"\b{re.escape(w)}\w*", matching_text)
            ]
            needed_matches = 2 if len(content_words) >= 2 else 1

            # Also verify that for multi-word queries, at least one sentence in top chunks actually contains >= 2 query words together
            all_sents = [
                s.strip()
                for txt in top_chunks_text
                for s in re.split(r"(?<=[.!?])\s+", txt)
                if s.strip()
            ]
            cooccurring_sent = any(
                sum(1 for w in content_words if re.search(rf"\b{re.escape(w)}\w*", s)) >= needed_matches
                for s in all_sents
            )

            if (len(matched_words) < needed_matches or (len(content_words) >= 2 and not cooccurring_sent)) and top_score < 0.75:
                return {
                    "query": query,
                    "query_type": "ambiguous",
                    "format": "text",
                    "answer": (
                        f"I could not find information about '{query}' in your active uploaded documents. "
                        "Please ask a question related to your uploaded files or clarify your query."
                    ),
                    "confidence_level": "Low",
                    "confidence_score": round(float(top_score), 4),
                    "sources": [],
                    "grounded": False,
                }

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

                # Split raw_text into sentences so combined policy headings/sentences don't duplicate across both columns
                clean_raw = self._clean_text(raw_text)
                parts = [
                    re.sub(r"^[A-Z]\.\s+", "", seg.strip())
                    for seg in re.split(r"(?<=[.!?])\s+", clean_raw)
                    if len(seg.strip()) >= 20
                ]
                for seg in parts:
                    s_clean = re.sub(r"^\d+\)\s*", "", seg).strip(" -•;:")
                    if not s_clean or re.search(r"\bnot presen\b", s_clean.lower()):
                        continue
                    # Trim dangling prepositions/articles from mid-chunk cutoffs
                    s_clean = re.sub(
                        r"\s+\b(the|a|an|of|to|in|for|with|and|or|by|on|at|as|is|are|be|been|being|that|which|who|covering)$",
                        "",
                        s_clean,
                        flags=re.IGNORECASE,
                    ).strip()
                    if len(s_clean) < 20:
                        continue
                    if not s_clean.endswith((".", "!", "?")):
                        s_clean += "."

                    s_low = s_clean.lower()
                    # Use distinctive keywords (excluding generic 'policy') to separate Topic A vs Topic B
                    distinct_a = [k for k in kw_a if k not in {"policy", "policies", "system", "model", "models", "database", "databases"}] or list(kw_a)
                    distinct_b = [k for k in kw_b if k not in {"policy", "policies", "system", "model", "models", "database", "databases"}] or list(kw_b)

                    h_a = any(re.search(rf"\b{re.escape(k)}\w*", s_low) for k in distinct_a) if distinct_a else False
                    h_b = any(re.search(rf"\b{re.escape(k)}\w*", s_low) for k in distinct_b) if distinct_b else False

                    # If a sentence mentions both topics, extract the sub-clause around each topic keyword
                    if h_a and h_b:
                        clauses = [c.strip() for c in re.split(r"\s+(?=[A-Z]{2,}(?:\s+[A-Z]{2,}){1,5}\b)|\s*;\s*", s_clean) if len(c.strip()) >= 18]
                        for cl in clauses:
                            if not cl.endswith((".", "!", "?")):
                                cl += "."
                            cl_low = cl.lower()
                            ca = any(re.search(rf"\b{re.escape(k)}\w*", cl_low) for k in distinct_a)
                            cb = any(re.search(rf"\b{re.escape(k)}\w*", cl_low) for k in distinct_b)
                            cl_entry = f"{cl} ({src_label})"
                            if ca and not cb and cl_entry not in topic_a_entries:
                                topic_a_entries.append(cl_entry)
                            elif cb and not ca and cl_entry not in topic_b_entries:
                                topic_b_entries.append(cl_entry)
                    elif h_a:
                        s_entry = f"{s_clean} ({src_label})"
                        if s_entry not in topic_a_entries:
                            topic_a_entries.append(s_entry)
                    elif h_b:
                        s_entry = f"{s_clean} ({src_label})"
                        if s_entry not in topic_b_entries:
                            topic_b_entries.append(s_entry)

            src_key = (doc_name, chunk_num, page)
            if src_key not in seen_sources:
                seen_sources.add(src_key)
                sources.append({
                    "document_name": doc_name,
                    "chunk_number": chunk_num,
                    "page": page,
                    "relevance_score": item.get("relevance_score", 0.0),
                })

        if content_words or any(acronym_expansions):
            direct_definition_points = [
                    (score, point)
                    for score, point in all_scored
                    if self._is_direct_definition(point, content_words, acronym_expansions)
            ]
            if direct_definition_points:
                    all_scored = direct_definition_points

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
            distinct_a = [k for k in kw_a if k not in {"policy", "policies", "system", "model", "models", "database", "databases"}] or list(kw_a)
            distinct_b = [k for k in kw_b if k not in {"policy", "policies", "system", "model", "models", "database", "databases"}] or list(kw_b)

            # Backfill remaining sentences from chunks/pages that already matched Topic A or Topic B
            matched_pages_a = set()
            matched_pages_b = set()
            for item in results[:8]:
                meta = item.get("metadata") or {}
                key_doc_page = (meta.get("document_name", "unknown"), meta.get("page", 1))
                low_txt = self._clean_text(item.get("text", "")).lower()
                if any(re.search(rf"\b{re.escape(k)}\w*", low_txt) for k in distinct_a):
                    matched_pages_a.add(key_doc_page)
                if any(re.search(rf"\b{re.escape(k)}\w*", low_txt) for k in distinct_b):
                    matched_pages_b.add(key_doc_page)

            for item in results[:8]:
                meta = item.get("metadata") or {}
                doc_name = meta.get("document_name", "unknown")
                chunk_num = meta.get("chunk_number")
                page = meta.get("page", 1)
                src_label = f"{doc_name}, Chunk #{chunk_num}, p.{page}"
                sents = [
                    re.sub(r"^\d+\)\s*", "", seg.strip()).strip(" -•;:")
                    for seg in re.split(r"(?<=[.!?])\s+", self._clean_text(item.get("text", "")))
                    if len(seg.strip()) >= 25
                ]
                for s_item in sents:
                    s_clean = re.sub(
                        r"\s+\b(the|a|an|of|to|in|for|with|and|or|by|on|at|as|is|are|be|been|being|that|which|who|covering|outlining)$",
                        "",
                        s_item,
                        flags=re.IGNORECASE,
                    ).strip()
                    if len(s_clean) < 25 or re.search(r"\bnot presen\b", s_clean.lower()):
                        continue
                    if not s_clean.endswith((".", "!", "?")):
                        s_clean += "."
                    s_low = s_clean.lower()
                    has_a = any(re.search(rf"\b{re.escape(k)}\w*", s_low) for k in distinct_a)
                    has_b = any(re.search(rf"\b{re.escape(k)}\w*", s_low) for k in distinct_b)
                    entry = f"{s_clean} ({src_label})"

                    if len(topic_a_entries) < 3 and (doc_name, page) in matched_pages_a and not has_b and entry not in topic_a_entries:
                        topic_a_entries.append(entry)
                    if len(topic_b_entries) < 3 and (doc_name, page) in matched_pages_b and not has_a and entry not in topic_b_entries:
                        topic_b_entries.append(entry)

            if not topic_a_entries:
                topic_a_entries.append(f"No distinct details found for {topic_a} in top retrieved chunks.")
            if not topic_b_entries:
                topic_b_entries.append(f"No distinct details found for {topic_b} in top retrieved chunks.")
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
            wants_rich = bool(re.search(r"\b(example|examples|explain|describe|detail|details|list|types|kinds|how|why|elaborate)\b", (query or "").lower()))
            limit_pts = 6 if wants_rich else 4
            best_pts = [pt for sc, pt in all_scored if sc > 0][:limit_pts]
            if len(best_pts) < 2 and len(all_scored) >= 2:
                extra = [pt for _, pt in all_scored if pt not in best_pts][: max(0, 3 - len(best_pts))]
                best_pts.extend(extra)
            if not best_pts and all_scored:
                best_pts = [all_scored[0][1]]
            body = " ".join(best_pts) if best_pts else self._clean_text(results[0].get("text", ""))[:600]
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
