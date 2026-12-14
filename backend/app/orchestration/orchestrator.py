from app.agents.clarification_agent import ClarificationAgent
from app.agents.conversation_memory_agent import ConversationMemoryAgent
from app.agents.query_understanding_agent import QueryUnderstandingAgent
from app.agents.response_generation_agent import ResponseGenerationAgent
from app.retrieval.retrieval_agent import RetrievalAgent


class MultiAgentOrchestrator:
    def __init__(
        self,
        query_agent: QueryUnderstandingAgent | None = None,
        retrieval_agent: RetrievalAgent | None = None,
        response_agent: ResponseGenerationAgent | None = None,
        clarification_agent: ClarificationAgent | None = None,
        memory_agent: ConversationMemoryAgent | None = None,
    ):
        self.query_agent = query_agent or QueryUnderstandingAgent()
        self.retrieval_agent = retrieval_agent or RetrievalAgent()
        self.response_agent = response_agent or ResponseGenerationAgent()
        self.clarification_agent = clarification_agent or ClarificationAgent()
        self.memory_agent = memory_agent or ConversationMemoryAgent()

    def run(
        self,
        query: str,
        top_k: int = 3,
        session_id: str = "default",
        allowed_documents: list[str] | None = None,
    ) -> dict:
        try:
            raw_query = (query or "").strip()
            pending = self.memory_agent.get_pending_clarification(session_id)

            refined_from_clarification = False
            effective_query = raw_query

            if pending:
                effective_query = self.clarification_agent.refine_query(
                    original_query=pending.get("original_query", ""),
                    clarification_response=raw_query,
                )
                self.memory_agent.set_pending_clarification(session_id, None)
                refined_from_clarification = True

            memory_ctx = self.memory_agent.get_relevant_context(session_id, effective_query)
            query_for_understanding = (
                memory_ctx.get("resolved_query")
                if (memory_ctx.get("is_follow_up") and not refined_from_clarification)
                else effective_query
            )

            query_info = self.query_agent.analyze(query_for_understanding)

            if not refined_from_clarification:
                clar_check = self.clarification_agent.needs_clarification(
                    query=effective_query,
                    query_info=query_info,
                    memory_context=memory_ctx,
                )
                if clar_check.get("needs_clarification"):
                    self.memory_agent.set_pending_clarification(
                        session_id,
                        {
                            "original_query": effective_query,
                            "reason": clar_check.get("reason"),
                            "sub_queries": clar_check.get("sub_queries", []),
                        },
                    )
                    clar_query_info = dict(query_info)
                    clar_query_info["query_type"] = "ambiguous"
                    clar_query_info["route"] = "clarification"

                    return {
                        "status": "clarification_needed",
                        "session_id": session_id,
                        "query": raw_query,
                        "query_type": "ambiguous",
                        "query_understanding": clar_query_info,
                        "follow_up_question": clar_check.get("follow_up_question"),
                        "sub_queries": clar_check.get("sub_queries", []),
                        "answer": clar_check.get(
                            "follow_up_question",
                            "Could you please clarify what specific topic or detail you mean?",
                        ),
                        "confidence_level": "Low",
                        "confidence_score": 0.0,
                        "sources": [],
                        "retrieved_chunks": [],
                        "grounded": False,
                        "memory_context": {
                            "last_topic": memory_ctx.get("last_topic"),
                            "last_documents": memory_ctx.get("last_documents", []),
                            "is_follow_up": memory_ctx.get("is_follow_up", False),
                        },
                    }

            retrieval_output = self.retrieval_agent.retrieve(
                query=query_for_understanding,
                top_k=top_k,
                query_info=query_info,
                allowed_documents=allowed_documents,
            )

            enriched_query_info = dict(query_info)
            if memory_ctx.get("is_follow_up") and memory_ctx.get("last_topic"):
                enriched_query_info["focus_topic"] = memory_ctx.get("last_topic")

            response_output = self.response_agent.generate(
                query=effective_query,
                retrieval_output=retrieval_output,
                query_info=enriched_query_info,
            )

            final_query_type = response_output.get("query_type") or query_info.get("query_type", "factual")
            final_query_info = dict(query_info)
            final_query_info["query_type"] = final_query_type

            result_payload = {
                "status": "success",
                "session_id": session_id,
                "query": raw_query,
                "effective_query": effective_query,
                "refined_from_clarification": refined_from_clarification,
                "query_type": final_query_type,
                "query_understanding": final_query_info,
                "retrieval_count": len(retrieval_output.get("results", [])),
                "filtered_out_count": retrieval_output.get("filtered_out_count", 0),
                "answer": response_output.get("answer", ""),
                "confidence_level": response_output.get("confidence_level", "Low"),
                "confidence_score": response_output.get("confidence_score", 0.0),
                "sources": response_output.get("sources", []),
                "retrieved_chunks": retrieval_output.get("results", []),
                "grounded": response_output.get("grounded", False),
                "memory_context": {
                    "last_topic": memory_ctx.get("last_topic"),
                    "last_documents": memory_ctx.get("last_documents", []),
                    "is_follow_up": memory_ctx.get("is_follow_up", False),
                },
            }

            self.memory_agent.record_turn(
                session_id=session_id,
                user_query=effective_query,
                response_payload=result_payload,
                query_info=final_query_info,
            )

            return result_payload

        except Exception as exc:
            return {
                "status": "error",
                "session_id": session_id,
                "query": query,
                "query_type": "error",
                "error": str(exc),
                "answer": "An internal error occurred while processing your request.",
                "confidence_level": "Low",
                "confidence_score": 0.0,
                "sources": [],
                "retrieved_chunks": [],
                "grounded": False,
            }
