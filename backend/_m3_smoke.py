from app.orchestration.orchestrator import MultiAgentOrchestrator

orch = MultiAgentOrchestrator()

r1 = orch.run("Explain this", top_k=3, session_id="m3-test")
print("1. Ambiguous:", r1.get("status"), "|", r1.get("query_type"), "|", r1.get("answer"))

r2 = orch.run("What is Normalization?", top_k=3, session_id="m3-test")
print("2. Initial topic:", r2.get("status"), "| chunks:", len(r2.get("retrieved_chunks", [])), "| sources:", len(r2.get("sources", [])))

r3 = orch.run("tell me more", top_k=3, session_id="m3-test")
mem = r3.get("memory_context", {})
print("3. Follow-up:", r3.get("status"), "| follow_up:", mem.get("is_follow_up"), "| topic:", mem.get("last_topic"))
