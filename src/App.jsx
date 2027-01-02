import { useCallback, useEffect, useRef, useState } from "react";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const STORAGE_KEYS = {
  SESSION_ID: "knowflow_session_id",
  MESSAGES: "knowflow_chat_messages",
  QUESTIONS_COUNT: "knowflow_questions_count",
};

const SAMPLE_QUESTIONS = [
  "What is RAG?",
  "Differentiate between network database and relational database",
  "How does normalization reduce data redundancy in relational databases?",
];

const INITIAL_WELCOME_MESSAGE = {
  id: "welcome",
  role: "assistant",
  text: "Hello! I'm your AI knowledge assistant. Upload your documents and ask me anything about them.",
  confidenceLevel: null,
  confidenceScore: null,
  queryType: null,
  status: null,
  grounded: null,
  followUpQuestion: null,
  subQueries: [],
  sources: [],
  retrievedChunks: [],
  memoryContext: null,
};

function createSessionId() {
  return `sess-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
}

function getOrCreateSavedSessionId() {
  try {
    const saved = localStorage.getItem(STORAGE_KEYS.SESSION_ID);
    if (saved) return saved;
    const created = createSessionId();
    localStorage.setItem(STORAGE_KEYS.SESSION_ID, created);
    return created;
  } catch {
    return createSessionId();
  }
}

function loadSavedMessages() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.MESSAGES);
    if (!raw) return [INITIAL_WELCOME_MESSAGE];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) && parsed.length > 0 ? parsed : [INITIAL_WELCOME_MESSAGE];
  } catch {
    return [INITIAL_WELCOME_MESSAGE];
  }
}

function isTestDocName(name) {
  return /^test_document\./i.test(String(name || "").trim());
}

function renderFormattedAnswer(text) {
  if (!text) return null;

  const normalizedText = String(text).replace(/\\n/g, "\n");
  const lines = normalizedText.split("\n");
  const expandedLines = [];

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;

    if (trimmed.includes("| --- |") && !trimmed.startsWith("| --- |")) {
      const parts = trimmed
        .split(/(?=\|\s*(?:Aspect|Summary Item|Comparison Aspect|---|Point #\d+|Key Point #\d+|[-:]+)\s*\|)/g)
        .map((p) => p.trim())
        .filter(Boolean);
      if (parts.length > 1) {
        expandedLines.push(...parts);
        continue;
      }
    }
    expandedLines.push(trimmed);
  }

  const blocks = [];
  let tableRows = [];
  let introLines = [];

  const flushTable = (keyPrefix) => {
    if (tableRows.length === 0) return;
    const parsedRows = tableRows
      .map((row) =>
        row
          .split("|")
          .slice(1, -1)
          .map((cell) => cell.trim())
      )
      .filter((cells) => cells.length > 0 && !cells.every((c) => /^[-:\s]+$/.test(c)));

    if (parsedRows.length > 0) {
      const [headers, ...bodyRows] = parsedRows;
      blocks.push(
        <div
          key={`tbl-wrap-${blocks.length}`}
          style={{
            overflowX: "auto",
            marginTop: "10px",
            marginBottom: "12px",
            borderRadius: "10px",
            border: "1px solid rgba(148, 163, 184, 0.35)",
            boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
          }}
        >
          <table
            key={`tbl-${blocks.length}`}
            className="md-table"
            style={{
              width: "100%",
              borderCollapse: "collapse",
              fontSize: "13px",
              lineHeight: "1.45",
            }}
          >
            <thead>
              <tr style={{ background: "rgba(99, 102, 241, 0.1)" }}>
                {headers.map((h, i) => (
                  <th
                    key={i}
                    style={{
                      textAlign: "left",
                      padding: "10px 14px",
                      fontWeight: 700,
                      minWidth: i === 0 ? "135px" : "180px",
                      borderBottom: "1px solid rgba(148, 163, 184, 0.35)",
                    }}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((r, rIdx) => (
                <tr
                  key={rIdx}
                  style={{
                    background: rIdx % 2 === 1 ? "rgba(148, 163, 184, 0.06)" : "transparent",
                  }}
                >
                  {r.map((cell, cIdx) => {
                    const raw = String(cell ?? "");
                    const citeMatch = raw.match(/\(([^()]*Chunk #[^()]*)\)\s*$/);
                    const mainText = citeMatch ? raw.slice(0, citeMatch.index).trim() : raw;
                    const citeText = citeMatch ? citeMatch[1].trim() : "";

                    return (
                      <td
                        key={cIdx}
                        style={{
                          padding: "10px 14px",
                          verticalAlign: "top",
                          fontWeight: cIdx === 0 ? 600 : 400,
                          minWidth: cIdx === 0 ? "135px" : "180px",
                          borderBottom:
                            rIdx < bodyRows.length - 1
                              ? "1px solid rgba(148, 163, 184, 0.22)"
                              : "none",
                        }}
                      >
                        <div>{mainText}</div>
                        {citeText && (
                          <span
                            style={{
                              display: "inline-block",
                              marginTop: "6px",
                              padding: "2px 8px",
                              fontSize: "11px",
                              borderRadius: "999px",
                              background: "rgba(99, 102, 241, 0.12)",
                              opacity: 0.9,
                            }}
                          >
                            {citeText}
                          </span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    tableRows = [];
  };

  const flushIntro = () => {
    if (introLines.length === 0) return;
    const joined = introLines.join(" ").replace(/\s+/g, " ").trim();
    introLines = [];

    const prefixMatch = joined.match(/^(Based on your documents\s*\([^)]*\)\s*:\s*)(.+)$/i);
    const leadPrefix = prefixMatch ? prefixMatch[1].trim() : "";
    const bodyText = prefixMatch ? prefixMatch[2].trim() : joined;

    // Detect explicit numbered/step sequences like "1. ... 2. ..." or "Step 1: ... Step 2: ..."
    const hasExplicitSteps = /(?:^|\s)(?:step\s*\d+[:.)-]|\d+[.)])\s+/i.test(bodyText);

    // For procedural responses or multi-item sequences, break into clean numbered steps (1, 2, 3...)
    const isProceduralLead = /\(procedural[^)]*\)/i.test(leadPrefix);
    let rawSteps = [];

    if (hasExplicitSteps) {
      rawSteps = bodyText
        .split(/(?=(?:^|\s)(?:step\s*\d+[:.)-]|\d+[.)])\s+)/i)
        .map((s) => s.replace(/^(?:step\s*\d+[:.)-]|\d+[.)])\s+/i, "").trim())
        .filter(Boolean);
    } else if (isProceduralLead) {
      rawSteps = bodyText
        .split(/(?:\s+[–—-]\s+|\s*;\s*|\.\s+(?=[A-Z]))/)
        .map((s) => s.replace(/^[•·▪►]+\s*/, "").replace(/^[–—-]+\s*/, "").trim())
        .filter((s) => s.length > 8 && !/^(mrcet|instructor\s*:)/i.test(s));
    }

    if (rawSteps.length >= 2) {
      if (leadPrefix) {
        blocks.push(
          <p key={`lead-${blocks.length}`} style={{ marginBottom: "8px", fontWeight: 500 }}>
            {leadPrefix}
          </p>
        );
      }
      blocks.push(
        <ol
          key={`ol-${blocks.length}`}
          style={{
            margin: "6px 0 12px 0",
            paddingLeft: "20px",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          {rawSteps.map((step, idx) => {
            const cleanStep = /[.!?]$/.test(step) ? step : `${step}.`;
            return (
              <li
                key={idx}
                style={{
                  padding: "8px 12px",
                  borderRadius: "8px",
                  background: "rgba(99, 102, 241, 0.06)",
                  borderLeft: "3px solid rgba(99, 102, 241, 0.55)",
                  lineHeight: "1.5",
                }}
              >
                {cleanStep}
              </li>
            );
          })}
        </ol>
      );
      return;
    }

    blocks.push(<p key={`p-${blocks.length}`}>{joined}</p>);
  };

  for (const line of expandedLines) {
    if (line.startsWith("|") && line.endsWith("|")) {
      flushIntro();
      tableRows.push(line);
    } else {
      flushTable("tbl");
      introLines.push(line);
    }
  }
  flushTable("tbl");
  flushIntro();

  return blocks.length > 0 ? blocks : <p>{text}</p>;
}

function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [sessionId, setSessionId] = useState(() => getOrCreateSavedSessionId());
  const [messages, setMessages] = useState(() => loadSavedMessages());
  const [questionsAskedCount, setQuestionsAskedCount] = useState(() => {
    const savedMsgs = loadSavedMessages();
    return savedMsgs.filter((m) => m.role === "user").length;
  });

  const [indexedDocs, setIndexedDocs] = useState([]);
  const [selectedDocNames, setSelectedDocNames] = useState([]);
  const [topK, setTopK] = useState(5);
  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [expandedEvidenceIds, setExpandedEvidenceIds] = useState({});
  const [historySearch, setHistorySearch] = useState("");
  const [historyCategory, setHistoryCategory] = useState("all");
  const [historyUniqueOnly, setHistoryUniqueOnly] = useState(false);
  const [historyTimeFilter, setHistoryTimeFilter] = useState("all");

  const [analyticsFilters, setAnalyticsFilters] = useState({
    domain: "all",
    query_type: "all",
    confidence_level: "all",
    status: "all",
  });
  const [analyticsSummary, setAnalyticsSummary] = useState(null);
  const [knowledgeGaps, setKnowledgeGaps] = useState(null);

  const [speechLang, setSpeechLang] = useState("en-US");
  const [isListening, setIsListening] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("");
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const [isPaused, setIsPaused] = useState(false);

  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);
  const chatThreadRef = useRef(null);

  const speechSynthesisSupported =
    typeof window !== "undefined" && "speechSynthesis" in window;

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEYS.SESSION_ID, sessionId);
      localStorage.setItem(STORAGE_KEYS.MESSAGES, JSON.stringify(messages));
      localStorage.setItem(STORAGE_KEYS.QUESTIONS_COUNT, String(questionsAskedCount));
    } catch {
      // Ignore storage quota errors
    }
  }, [sessionId, messages, questionsAskedCount]);

  useEffect(() => {
    if (activeTab === "dashboard" && chatThreadRef.current) {
      chatThreadRef.current.scrollTop = chatThreadRef.current.scrollHeight;
    }
  }, [activeTab, messages]);

  const refreshDocuments = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/documents`);
      if (!res.ok) return;
      const data = await res.json();
      const docs = (data.documents || []).filter((d) => !isTestDocName(d.document_name));
      setIndexedDocs(docs);
      setSelectedDocNames((prev) => {
        const names = docs.map((d) => d.document_name);
        if (prev.length === 0) return names;
        const kept = prev.filter((n) => names.includes(n));
        return kept.length > 0 ? kept : names;
      });
    } catch {
      // Backend might be restarting
    }
  }, []);

  const refreshAnalytics = useCallback(async (filters = analyticsFilters) => {
    try {
      const params = new URLSearchParams();
      if (filters.domain && filters.domain !== "all") params.set("domain", filters.domain);
      if (filters.query_type && filters.query_type !== "all") params.set("query_type", filters.query_type);
      if (filters.confidence_level && filters.confidence_level !== "all") {
        params.set("confidence_level", filters.confidence_level);
      }
      if (filters.status && filters.status !== "all") params.set("status", filters.status);

      const qs = params.toString() ? `?${params.toString()}` : "";
      const [sumRes, gapRes] = await Promise.all([
        fetch(`${API_BASE}/analytics/summary${qs}`),
        fetch(`${API_BASE}/analytics/gaps${qs}`),
      ]);
      if (sumRes.ok) setAnalyticsSummary(await sumRes.json());
      if (gapRes.ok) setKnowledgeGaps(await gapRes.json());
    } catch {
      // Ignore transient analytics fetch error
    }
  }, [analyticsFilters]);

  useEffect(() => {
    refreshDocuments();
  }, [refreshDocuments]);

  useEffect(() => {
    if (activeTab !== "documents") return;
    const id = setInterval(() => {
      refreshDocuments();
    }, 5000);
    return () => clearInterval(id);
  }, [activeTab, refreshDocuments]);

  useEffect(() => {
    if (activeTab === "analytics") {
      refreshAnalytics(analyticsFilters);
    }
  }, [activeTab, analyticsFilters, refreshAnalytics]);

  const uploadSingleFile = async (file) => {
    if (!file) return;
    setIsUploading(true);
    setUploadStatus(`Uploading & indexing ${file.name}...`);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(`${API_BASE}/ingest`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Upload failed");
      }
      const indexedStatus = `Indexed ${file.name} (${data.total_chunks ?? data.chunks_stored ?? data.vector_store_total_chunks ?? 0} chunks)`;
      setUploadStatus(data.metadata_warning ? `${indexedStatus}. Warning: ${data.metadata_warning}` : indexedStatus);
      await refreshDocuments();
      if (file.name && !isTestDocName(file.name)) {
        setSelectedDocNames((prev) =>
          prev.includes(file.name) ? prev : [...prev, file.name]
        );
      }
    } catch (err) {
      setUploadStatus(`Error: ${err.message}`);
    } finally {
      setIsUploading(false);
    }
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file) uploadSingleFile(file);
    e.target.value = "";
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) uploadSingleFile(file);
  };

  const toggleDocSelection = (docName) => {
    setSelectedDocNames((prev) =>
      prev.includes(docName) ? prev.filter((d) => d !== docName) : [...prev, docName]
    );
  };

  const handleDeleteDocument = async (docName) => {
    try {
      const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(docName)}`, {
        method: "DELETE",
      });
      if (res.ok) {
        setSelectedDocNames((prev) => prev.filter((d) => d !== docName));
        await refreshDocuments();
      }
    } catch {
      // Ignore
    }
  };

  const askQuestion = async (rawQ) => {
    const trimmed = String(rawQ || "").trim();
    if (!trimmed || isAsking) return;

    const userMsg = {
      id: `user-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setIsAsking(true);
    setQuestionsAskedCount((c) => c + 1);

    try {
      const res = await fetch(`${API_BASE}/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: trimmed,
          session_id: sessionId,
          top_k: topK,
          allowed_documents: selectedDocNames,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Query failed");
      }

      const botMsg = {
        id: `bot-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role: "assistant",
        text: data.answer || "No answer returned.",
        confidenceLevel: data.confidence_level || null,
        confidenceScore: data.confidence_score ?? null,
        queryType: data.query_type || null,
        status: data.status || null,
        grounded: data.grounded ?? null,
        followUpQuestion: data.follow_up_question || null,
        subQueries: data.sub_queries || [],
        sources: data.sources || [],
        retrievedChunks: data.retrieved_chunks || [],
        memoryContext: data.memory_context || null,
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          text: `Error querying knowledge base: ${err.message}`,
          confidenceLevel: "Low",
          confidenceScore: 0,
          queryType: "error",
          status: "error",
          grounded: false,
          subQueries: [],
          sources: [],
          retrievedChunks: [],
          memoryContext: null,
        },
      ]);
    } finally {
      setIsAsking(false);
    }
  };

  const handleFormSubmit = (e) => {
    e.preventDefault();
    askQuestion(question);
  };

  const handleNewChat = () => {
    const newId = createSessionId();
    setSessionId(newId);
    setMessages([INITIAL_WELCOME_MESSAGE]);
    setQuestionsAskedCount(0);
    localStorage.setItem(STORAGE_KEYS.QUESTIONS_COUNT, "0");
    setExpandedEvidenceIds({});
  };

  const toggleEvidence = (msgId) => {
    setExpandedEvidenceIds((prev) => ({
      ...prev,
      [msgId]: !prev[msgId],
    }));
  };

  const stopSpeech = () => {
    if (speechSynthesisSupported) {
      window.speechSynthesis.cancel();
    }
    setSpeakingMsgId(null);
    setIsPaused(false);
  };

  const handleSpeakMessage = (msg) => {
    if (!speechSynthesisSupported) return;
    if (speakingMsgId === msg.id) {
      if (isPaused) {
        window.speechSynthesis.resume();
        setIsPaused(false);
      } else {
        window.speechSynthesis.pause();
        setIsPaused(true);
      }
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(msg.text || "");
    utter.lang = speechLang;
    utter.onend = () => {
      setSpeakingMsgId(null);
      setIsPaused(false);
    };
    utter.onerror = () => {
      setSpeakingMsgId(null);
      setIsPaused(false);
    };
    setSpeakingMsgId(msg.id);
    setIsPaused(false);
    window.speechSynthesis.speak(utter);
  };

  const startVoiceInput = ({ restart = false } = {}) => {
    const SpeechRecognition =
      typeof window !== "undefined" &&
      (window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!SpeechRecognition) {
      setVoiceStatus("Speech recognition is not supported in this browser.");
      return;
    }

    if (isListening && !restart) {
      recognitionRef.current?.stop();
      setIsListening(false);
      setVoiceStatus("Voice input stopped.");
      return;
    }

    try {
      recognitionRef.current?.abort();
    } catch {
      // Ignore
    }

    const recognition = new SpeechRecognition();
    recognition.lang = speechLang;
    recognition.interimResults = true;
    recognition.continuous = false;

    recognition.onstart = () => {
      setIsListening(true);
      setVoiceStatus("Listening... Speak your question.");
    };
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .map((r) => r[0].transcript)
        .join("");
      setQuestion(transcript);
    };
    recognition.onerror = (event) => {
      setIsListening(false);
      setVoiceStatus(`Voice error: ${event.error}`);
    };
    recognition.onend = () => {
      setIsListening(false);
      setVoiceStatus("");
    };

    recognitionRef.current = recognition;
    recognition.start();
  };

  const dynamicDomains = Array.from(
    new Set(
      [
        ...(Array.isArray(analyticsSummary?.domains) ? analyticsSummary.domains : []),
        ...(Array.isArray(analyticsSummary?.by_domain)
          ? analyticsSummary.by_domain.map((item) => item?.domain || item?.name)
          : []),
        ...indexedDocs
          .map((d) => {
            const raw = String(d?.domain || d?.document_name || d?.name || "").replace(/\.[^.]+$/, "");
            const cleaned = raw.replace(/[_-]+/g, " ").trim();
            return cleaned ? cleaned.replace(/\b\w/g, (ch) => ch.toUpperCase()) : "";
          })
          .filter(Boolean),
      ].filter((val) => typeof val === "string" && val.trim() && val.trim().toLowerCase() !== "all")
    )
  );

  const userMessages = messages.filter((m) => m.role === "user");
  const totalChunks = indexedDocs.reduce((acc, d) => acc + (Number(d.chunks) || 0), 0);
  const stats = {
    docsUploaded: indexedDocs.length,
    questionsAsked: userMessages.length,
    knowledgeSources: totalChunks,
  };

  return (
    <div className="app-container">
      {/* Left Sidebar (clean, without My Workspace personal account block) */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">K</div>
          <h2>KnowFlow AI</h2>
        </div>

        <button type="button" className="new-chat" onClick={handleNewChat}>
          + New Conversation
        </button>

        <nav className="sidebar-section">
          <div className="sidebar-heading">WORKSPACE</div>
          <button
            type="button"
            className={`sidebar-link ${activeTab === "dashboard" ? "active" : ""}`}
            onClick={() => setActiveTab("dashboard")}
          >
            Dashboard
          </button>
          <button
            type="button"
            className={`sidebar-link ${activeTab === "documents" ? "active" : ""}`}
            onClick={() => setActiveTab("documents")}
          >
            My Documents ({indexedDocs.length})
          </button>
          <button
            type="button"
            className={`sidebar-link ${activeTab === "history" ? "active" : ""}`}
            onClick={() => setActiveTab("history")}
          >
            Chat History ({userMessages.length})
          </button>
          <button
            type="button"
            className={`sidebar-link ${activeTab === "analytics" ? "active" : ""}`}
            onClick={() => setActiveTab("analytics")}
          >
            Analytics & Gaps
          </button>
        </nav>

        <nav className="sidebar-section">
          <div className="sidebar-heading">SETTINGS</div>
          <button
            type="button"
            className={`sidebar-link ${activeTab === "settings" ? "active" : ""}`}
            onClick={() => setActiveTab("settings")}
          >
            Settings
          </button>
        </nav>
      </aside>

      {/* Main Content */}
      <main className="main-content">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Workspace / {activeTab.toUpperCase()}</span>
            <h3>Knowledge Dashboard</h3>
          </div>
          <div className="status">
            <span className="status-dot"></span>
            Active Docs: {selectedDocNames.length}/{indexedDocs.length} · top_k={topK}
          </div>
        </header>

        <section className="welcome-section">
          <span className="eyebrow">YOUR AI KNOWLEDGE ASSISTANT</span>
          <h1>Welcome to KnowFlow AI</h1>
          <p>
            Upload your documents, ask questions, and discover
            information with intelligent AI-powered retrieval.
          </p>
        </section>

        <section className="stats-grid">
          <div className="stat-card">
            <span>Documents Indexed</span>
            <h2>{stats.docsUploaded}</h2>
            <p>{selectedDocNames.length} active for retrieval</p>
          </div>

          <div className="stat-card">
            <span>Questions Asked</span>
            <h2>{stats.questionsAsked}</h2>
            <p>Saved across page refreshes</p>
          </div>

          <div className="stat-card">
            <span>Knowledge Sources</span>
            <h2>{stats.knowledgeSources}</h2>
            <p>Total indexed chunks in ChromaDB</p>
          </div>
        </section>

        {activeTab === "dashboard" && (
          <section className="workspace-grid">
            <div className="panel upload-panel">
              <div className="panel-heading">
                <div>
                  <h2>Upload Documents</h2>
                  <p>Add files or toggle which indexed files are active.</p>
                </div>
                <span className="panel-icon">+</span>
              </div>

              <div
                className={`upload-area ${isDragging ? "dragging" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt,.csv"
                  onChange={handleFileChange}
                  style={{ display: "none" }}
                />
                <div className="upload-symbol">^</div>
                <h3>Upload your files</h3>
                <p>PDF, DOCX, TXT and CSV files</p>
                <button
                  type="button"
                  className="primary-button active-btn"
                  disabled={isUploading}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {isUploading ? "Uploading..." : "Upload Documents"}
                </button>
                <small>{uploadStatus}</small>
              </div>
            </div>

            <div className="panel query-panel">
              <div className="panel-heading">
                <div>
                  <h2>Ask Your Knowledge Base</h2>
                  <p>Get answers strictly from your active uploaded documents.</p>
                </div>
                <span className="panel-icon">*</span>
              </div>

              <div className="sample-chips">
                {SAMPLE_QUESTIONS.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    className="chip-btn"
                    disabled={isAsking}
                    onClick={() => askQuestion(sample)}
                  >
                    {sample}
                  </button>
                ))}
              </div>

              <div className="query-content">
                <div className="chat-thread" ref={chatThreadRef}>
                  {messages.map((msg) => {
                    const isEvidenceOpen = Boolean(expandedEvidenceIds[msg.id]);
                    const isCurrentlySpeaking = speakingMsgId === msg.id;

                    return (
                      <div
                        key={msg.id}
                        className={msg.role === "user" ? "user-bubble" : "assistant-message"}
                      >
                        {msg.role === "assistant" && <div className="assistant-avatar">K</div>}
                        <div className="message-body">
                          {msg.role === "assistant" ? renderFormattedAnswer(msg.text) : <p>{msg.text}</p>}

                          {msg.role === "assistant" && msg.subQueries && msg.subQueries.length > 0 && (
                            <div className="subquery-chips">
                              {msg.subQueries.map((sq, i) => (
                                <button
                                  key={i}
                                  type="button"
                                  className="chip-btn"
                                  onClick={() => askQuestion(sq)}
                                >
                                  Ask part: "{sq}"
                                </button>
                              ))}
                            </div>
                          )}

                          {msg.confidenceLevel && (
                            <div className="meta-line">
                              <span className={`conf-badge conf-${msg.confidenceLevel.toLowerCase()}`}>
                                Confidence: {msg.confidenceLevel}
                                {msg.confidenceScore !== null ? ` (${msg.confidenceScore})` : ""}
                              </span>
                              {msg.queryType && <span className="type-tag">Type: {msg.queryType}</span>}
                            </div>
                          )}

                          {msg.sources && msg.sources.length > 0 && (
                            <div className="sources-wrap">
                              {msg.sources.map((src, i) => (
                                <span key={i} className="source-chip">
                                  {src.document_name} · Chunk #{src.chunk_number} · p.{src.page}
                                </span>
                              ))}
                            </div>
                          )}

                          {msg.role === "assistant" && msg.id !== "welcome" && !msg.id.startsWith("welcome-") && (
                            <div className="action-bar-row">
                              {speechSynthesisSupported && (
                                <div className="tts-controls">
                                  <button
                                    type="button"
                                    className="mini-action-btn"
                                    onClick={() => handleSpeakMessage(msg)}
                                  >
                                    {!isCurrentlySpeaking
                                      ? "Listen"
                                      : isPaused
                                      ? "Resume"
                                      : "Pause"}
                                  </button>
                                  {isCurrentlySpeaking && (
                                    <button
                                      type="button"
                                      className="mini-action-btn"
                                      onClick={stopSpeech}
                                    >
                                      Stop
                                    </button>
                                  )}
                                </div>
                              )}

                              <button
                                type="button"
                                className="mini-action-btn evidence-toggle-btn"
                                onClick={() => toggleEvidence(msg.id)}
                              >
                                {isEvidenceOpen ? "Hide Evidence" : "Response Transparency"}
                              </button>
                            </div>
                          )}

                          {msg.role === "assistant" && isEvidenceOpen && (
                            <div className="transparency-panel">
                              <div className="transparency-header">
                                <strong>Response Transparency & Supporting Evidence</strong>
                                <span>
                                  Confidence: {msg.confidenceLevel || "N/A"}
                                  {msg.confidenceScore !== null ? ` (${msg.confidenceScore})` : ""}
                                </span>
                              </div>

                              {(msg.status === "clarification_needed" ||
                                msg.grounded === false ||
                                msg.confidenceLevel === "Low") && (
                                <p className="transparency-warning">
                                  Transparency Note:{" "}
                                  {msg.status === "clarification_needed"
                                    ? "Clarification requested before running retrieval so the answer stays accurate."
                                    : "Low confidence or limited supporting evidence found in active documents."}
                                </p>
                              )}

                              {msg.memoryContext?.last_topic && (
                                <div className="transparency-meta">
                                  Memory Topic: <strong>{msg.memoryContext.last_topic}</strong>
                                  {msg.memoryContext.is_follow_up ? " (Follow-up resolved)" : ""}
                                </div>
                              )}

                              {msg.retrievedChunks && msg.retrievedChunks.length > 0 ? (
                                <div className="chunk-evidence-list">
                                  {msg.retrievedChunks.map((ch, idx) => {
                                    const meta = ch.metadata || {};
                                    return (
                                      <div key={ch.id || idx} className="chunk-card">
                                        <div className="chunk-card-top">
                                          <span>
                                            Citation #{idx + 1}:{" "}
                                            <strong>{meta.document_name || "Document"}</strong> · Chunk #
                                            {meta.chunk_number ?? idx + 1} · Page {meta.page ?? 1}
                                          </span>
                                          <span className="score-pill">
                                            Score: {ch.relevance_score ?? "N/A"}
                                          </span>
                                        </div>
                                        <p className="chunk-card-text">{ch.text}</p>
                                      </div>
                                    );
                                  })}
                                </div>
                              ) : (
                                <p className="transparency-empty">
                                  No retrieved source chunks attached to this response.
                                </p>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}

                  {isAsking && (
                    <div className="assistant-message">
                      <div className="assistant-avatar">K</div>
                      <div className="message-body">
                        <p>Searching active documents...</p>
                      </div>
                    </div>
                  )}
                </div>

                <form className="question-input" onSubmit={handleFormSubmit}>
                  <textarea
                    placeholder="Ask a question or use Voice Input..."
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        askQuestion(question);
                      }
                    }}
                  />
                  <div className="input-actions">
                    <button
                      type="button"
                      className={`mic-btn ${isListening ? "listening" : ""}`}
                      onClick={() => startVoiceInput({ restart: false })}
                      title={isListening ? "Stop voice input" : "Start voice input"}
                    >
                      {isListening ? "Stop Mic" : "Mic"}
                    </button>
                    {isListening && (
                      <button
                        type="button"
                        className="restart-mic-btn"
                        onClick={() => startVoiceInput({ restart: true })}
                        title="Restart voice input"
                      >
                        Restart
                      </button>
                    )}
                    <button type="submit" disabled={!question.trim() || isAsking}>
                      {isAsking ? "..." : ">"}
                    </button>
                  </div>
                </form>
                <div className="input-helper-row">
                  <small>Press Enter to ask · Shift+Enter for new line</small>
                  {voiceStatus && <small className="voice-status-text">{voiceStatus}</small>}
                </div>
              </div>
            </div>
          </section>
        )}

        {activeTab === "documents" && (
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>My Documents (Indexed in Vector Store)</h2>
                <p>Select which documents to include in citations or delete test files permanently.</p>
              </div>
              <button
                type="button"
                className="primary-button active-btn inline-btn"
                onClick={() => {
                  setActiveTab("dashboard");
                  setTimeout(() => fileInputRef.current?.click(), 50);
                }}
              >
                + Upload File
              </button>
            </div>
            {indexedDocs.length === 0 ? (
              <p className="empty-state">No documents indexed in ChromaDB yet.</p>
            ) : (
              <ul className="doc-list">
                {indexedDocs.map((doc) => {
                  const isSelected = selectedDocNames.includes(doc.document_name);
                  return (
                    <li key={doc.document_name} className="doc-item">
                      <label className="doc-scope-item">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleDocSelection(doc.document_name)}
                        />
                        <strong>{doc.document_name}</strong>
                        <span>({doc.chunks} chunks)</span>
                      </label>
                      <button
                        type="button"
                        className="delete-doc-btn"
                        onClick={() => handleDeleteDocument(doc.document_name)}
                      >
                        Remove
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        )}

        {activeTab === "history" && (() => {
          const seenTexts = new Set();
          const filteredHistory = userMessages.filter((item) => {
            const rawText = String(item?.text || "").trim();
            const lower = rawText.toLowerCase();

            if (historySearch.trim() && !lower.includes(historySearch.trim().toLowerCase())) {
              return false;
            }

            const isComparative = /\b(differentiate|compare|comparison|versus|vs\.?|difference between)\b/i.test(rawText);
            const isProcedural = /\b(how|steps?|process|procedure|guide|workflow|algorithm)\b/i.test(rawText);

            if (historyCategory === "comparative") {
              if (!isComparative) return false;
            } else if (historyCategory === "procedural") {
              if (!isProcedural) return false;
            } else if (historyCategory === "factual") {
              if (isComparative || isProcedural) return false;
            }

            if (historyTimeFilter !== "all") {
              const rawTs =
                item?.timestamp ||
                item?.created_at ||
                item?.createdAt ||
                item?.time ||
                (typeof item?.id === "number" && item.id > 1e12 ? item.id : null);
              const ts = rawTs ? new Date(rawTs).getTime() : NaN;
              if (!Number.isNaN(ts)) {
                const now = Date.now();
                const ageMs = now - ts;
                const oneHour = 60 * 60 * 1000;
                const oneDay = 24 * oneHour;
                const sevenDays = 7 * oneDay;

                if (historyTimeFilter === "1h" && ageMs > oneHour) return false;
                if (historyTimeFilter === "today" && ageMs > oneDay) return false;
                if (historyTimeFilter === "7d" && ageMs > sevenDays) return false;
                if (historyTimeFilter === "older" && ageMs <= sevenDays) return false;
              }
            }

            if (historyUniqueOnly) {
              if (seenTexts.has(lower)) return false;
              seenTexts.add(lower);
            }

            return true;
          });

          const hasActiveFilter =
            Boolean(historySearch.trim()) ||
            historyCategory !== "all" ||
            historyTimeFilter !== "all" ||
            historyUniqueOnly;

          return (
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Chat History</h2>
                  <p>Saved across refreshes. Click any previous question to run it again.</p>
                </div>
                {userMessages.length > 0 && (
                  <button
                    type="button"
                    className="delete-doc-btn"
                    onClick={handleNewChat}
                  >
                    Clear History
                  </button>
                )}
              </div>

              {userMessages.length > 0 && (
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    gap: "10px",
                    alignItems: "center",
                    marginBottom: "14px",
                  }}
                >
                  <input
                    type="text"
                    value={historySearch}
                    onChange={(e) => setHistorySearch(e.target.value)}
                    placeholder="Search previous questions..."
                    style={{
                      flex: "1 1 220px",
                      padding: "8px 12px",
                      borderRadius: "8px",
                      border: "1px solid rgba(148, 163, 184, 0.45)",
                      fontSize: "13px",
                    }}
                  />

                  <select
                    value={historyCategory}
                    onChange={(e) => setHistoryCategory(e.target.value)}
                    style={{
                      padding: "8px 12px",
                      borderRadius: "8px",
                      border: "1px solid rgba(148, 163, 184, 0.45)",
                      fontSize: "13px",
                    }}
                  >
                    <option value="all">All Questions</option>
                    <option value="comparative">Comparative</option>
                    <option value="procedural">Procedural</option>
                    <option value="factual">Factual</option>
                  </select>

                  <select
                    value={historyTimeFilter}
                    onChange={(e) => setHistoryTimeFilter(e.target.value)}
                    style={{
                      padding: "8px 12px",
                      borderRadius: "8px",
                      border: "1px solid rgba(148, 163, 184, 0.45)",
                      fontSize: "13px",
                    }}
                  >
                    <option value="all">All Time</option>
                    <option value="1h">Last 1 Hour</option>
                    <option value="today">Today (24h)</option>
                    <option value="7d">Last 7 Days</option>
                    <option value="older">Older than 7 Days</option>
                  </select>

                  <label
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "6px",
                      fontSize: "13px",
                      cursor: "pointer",
                      userSelect: "none",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={historyUniqueOnly}
                      onChange={(e) => setHistoryUniqueOnly(e.target.checked)}
                    />
                    Hide duplicates
                  </label>

                  {hasActiveFilter && (
                    <button
                      type="button"
                      className="mini-action-btn"
                      onClick={() => {
                        setHistorySearch("");
                        setHistoryCategory("all");
                        setHistoryTimeFilter("all");
                        setHistoryUniqueOnly(false);
                      }}
                    >
                      Reset Filters
                    </button>
                  )}
                </div>
              )}

              {userMessages.length === 0 ? (
                <p className="empty-state">No questions asked yet.</p>
              ) : filteredHistory.length === 0 ? (
                <p className="empty-state">No matching questions found for the selected filter.</p>
              ) : (
                <ul className="doc-list">
                  {filteredHistory.map((item) => (
                    <li key={item.id} className="doc-item">
                      <span>{item.text}</span>
                      <button
                        type="button"
                        className="chip-btn"
                        onClick={() => {
                          setActiveTab("dashboard");
                          askQuestion(item.text);
                        }}
                      >
                        Ask Again
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })()}

        {activeTab === "analytics" && (
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Query Analytics & Knowledge Gap Detection</h2>
                <p>Monitor query performance, confidence trends, clarification frequency, and missing topics.</p>
              </div>
              <button
                type="button"
                className="mini-action-btn"
                onClick={() => refreshAnalytics(analyticsFilters)}
              >
                Refresh Analytics
              </button>
            </div>

            <div className="analytics-filters">
              <select
                value={analyticsFilters.domain}
                onChange={(e) => setAnalyticsFilters((p) => ({ ...p, domain: e.target.value }))}
              >
                <option value="all">All Domains</option>
                {dynamicDomains.map((dom) => (
                  <option key={dom} value={dom}>
                    {dom}
                  </option>
                ))}
              </select>

              <select
                value={analyticsFilters.query_type}
                onChange={(e) => setAnalyticsFilters((p) => ({ ...p, query_type: e.target.value }))}
              >
                <option value="all">All Query Types</option>
                <option value="factual">Factual</option>
                <option value="comparative">Comparative</option>
                <option value="procedural">Procedural</option>
                <option value="ambiguous">Ambiguous</option>
              </select>

              <select
                value={analyticsFilters.confidence_level}
                onChange={(e) =>
                  setAnalyticsFilters((p) => ({ ...p, confidence_level: e.target.value }))
                }
              >
                <option value="all">All Confidence Levels</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>

              <select
                value={analyticsFilters.status}
                onChange={(e) => setAnalyticsFilters((p) => ({ ...p, status: e.target.value }))}
              >
                <option value="all">All Statuses</option>
                <option value="success">Success</option>
                <option value="clarification_needed">Clarification Needed</option>
              </select>
            </div>

            {analyticsSummary ? (
              <div className="analytics-body">
                <div className="stats-grid">
                  <div className="stat-card">
                    <span>Total Tracked Queries</span>
                    <h2>{analyticsSummary.total_queries}</h2>
                    <p>Avg Confidence: {analyticsSummary.average_confidence_score}</p>
                  </div>
                  <div className="stat-card">
                    <span>Clarifications Triggered</span>
                    <h2>{analyticsSummary.clarification_count}</h2>
                    <p>Ambiguous / multi-part prompts</p>
                  </div>
                  <div className="stat-card">
                    <span>Low-Confidence / Gaps</span>
                    <h2>{analyticsSummary.unanswered_or_low_confidence_count}</h2>
                    <p>{knowledgeGaps?.unique_gap_topics ?? 0} unique gap themes</p>
                  </div>
                </div>

                {(() => {
                  const totalQ = Math.max(0, Number(analyticsSummary.total_queries) || 0);
                  const clarifQ = Math.max(0, Number(analyticsSummary.clarification_count) || 0);
                  const gapQ = Math.max(0, Number(analyticsSummary.unanswered_or_low_confidence_count) || 0);
                  const successQ = Math.max(0, totalQ - Math.max(clarifQ, gapQ));

                  const rawAvg = Number(analyticsSummary.average_confidence_score) || 0;
                  const confPct = Math.max(0, Math.min(100, Math.round(rawAvg <= 1 ? rawAvg * 100 : rawAvg)));

                  const bars = [
                    { label: "Answered / Grounded", value: successQ, color: "#2563eb" },
                    { label: "Clarifications", value: clarifQ, color: "#d97706" },
                    { label: "Low-Conf / Gaps", value: gapQ, color: "#dc2626" },
                  ];
                  const maxVal = Math.max(1, totalQ, ...bars.map((b) => b.value));

                  const radius = 34;
                  const circumference = 2 * Math.PI * radius;
                  const successRatio = totalQ > 0 ? Math.min(1, Math.max(0, successQ / totalQ)) : 0;
                  const dashOffset = circumference * (1 - successRatio);

                  return (
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
                        gap: "16px",
                        marginTop: "18px",
                        marginBottom: "8px",
                      }}
                    >
                      <div className="stat-card" style={{ padding: "16px" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
                          <strong>Query Distribution</strong>
                          <span style={{ fontSize: "12px", opacity: 0.75 }}>{totalQ} total</span>
                        </div>
                        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                          {bars.map((b) => {
                            const widthPct = Math.round((b.value / maxVal) * 100);
                            return (
                              <div key={b.label}>
                                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", marginBottom: "4px" }}>
                                  <span>{b.label}</span>
                                  <strong>{b.value}</strong>
                                </div>
                                <svg width="100%" height="10" style={{ display: "block", borderRadius: "999px", background: "rgba(148, 163, 184, 0.2)" }}>
                                  <rect
                                    x="0"
                                    y="0"
                                    width={`${widthPct}%`}
                                    height="10"
                                    rx="5"
                                    fill={b.color}
                                  />
                                </svg>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      <div className="stat-card" style={{ padding: "16px", display: "flex", alignItems: "center", gap: "16px" }}>
                        <svg width="88" height="88" viewBox="0 0 88 88" style={{ flexShrink: 0 }}>
                          <circle
                            cx="44"
                            cy="44"
                            r={radius}
                            fill="none"
                            stroke="rgba(148, 163, 184, 0.25)"
                            strokeWidth="9"
                          />
                          <circle
                            cx="44"
                            cy="44"
                            r={radius}
                            fill="none"
                            stroke="#16a34a"
                            strokeWidth="9"
                            strokeDasharray={circumference}
                            strokeDashoffset={dashOffset}
                            strokeLinecap="round"
                            transform="rotate(-90 44 44)"
                          />
                          <text
                            x="44"
                            y="48"
                            textAnchor="middle"
                            fontSize="14"
                            fontWeight="700"
                            fill="currentColor"
                          >
                            {confPct}%
                          </text>
                        </svg>
                        <div style={{ flex: 1 }}>
                          <strong>Confidence &amp; Resolution</strong>
                          <p style={{ fontSize: "12px", opacity: 0.8, marginTop: "4px", marginBottom: "8px" }}>
                            Avg Confidence Score: {analyticsSummary.average_confidence_score ?? 0}
                          </p>
                          <p style={{ fontSize: "12px", opacity: 0.8, margin: 0 }}>
                            Gap Topics Tracked: {knowledgeGaps?.unique_gap_topics ?? 0}
                          </p>
                        </div>
                      </div>
                    </div>
                  );
                })()}

                <h3>Detected Knowledge Gaps</h3>
                {knowledgeGaps?.gaps && knowledgeGaps.gaps.length > 0 ? (
                  <ul className="doc-list">
                    {knowledgeGaps.gaps.map((g, i) => (
                      <li key={i} className="doc-item">
                        <div>
                          <strong>{g.topic_or_theme}</strong>{" "}
                          {g.is_repeated_gap && <span className="gap-badge">Repeated Gap</span>}
                          <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                            Sample queries: {g.sample_queries.join(" | ")}
                          </p>
                        </div>
                        <span>
                          {g.occurrences}x · Avg Conf: {g.avg_confidence_score}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="empty-state">No knowledge gaps detected yet. Ask queries to populate analytics.</p>
                )}
              </div>
            ) : (
              <p className="empty-state">Loading analytics...</p>
            )}
          </section>
        )}

        {activeTab === "settings" && (
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Retrieval & Voice Settings</h2>
                <p>Adjust retrieval depth and speech recognition / playback language.</p>
              </div>
            </div>
            <div className="settings-row">
              <label htmlFor="topk-select">Top-K Chunks:</label>
              <select
                id="topk-select"
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
              >
                <option value={1}>1 chunk</option>
                <option value={3}>3 chunks</option>
                <option value={5}>5 chunks (Recommended)</option>
              </select>
            </div>
            <div className="settings-row">
              <label htmlFor="speech-lang-select">Voice Language:</label>
              <select
                id="speech-lang-select"
                value={speechLang}
                onChange={(e) => setSpeechLang(e.target.value)}
              >
                <option value="en-US">English (US)</option>
                <option value="en-IN">English (India)</option>
                <option value="hi-IN">Hindi (India)</option>
              </select>
            </div>
          </section>
        )}

        <footer>
          KnowFlow AI · AI-Based Knowledge Retrieval Platform
        </footer>
      </main>
    </div>
  );
}

export default App;


