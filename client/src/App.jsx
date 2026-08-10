import React, { useState, useRef, useEffect, useCallback } from "react";
import "./App.css";
import { createSession, getSession, uploadPDF, removeDocument, askQuestion } from "./api";

const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024; // 25 MB
const MAX_DOCUMENTS = 3;
const SESSION_STORAGE_KEY = "pdfChatSessionId";

function validatePdfFile(file) {
  if (!file) {
    return "No file was selected.";
  }
  const nameIsPdf = file.name && file.name.toLowerCase().endsWith(".pdf");
  const typeIsPdf = file.type === "application/pdf";
  if (!nameIsPdf || !typeIsPdf) {
    return "Only PDF files are supported.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "File is too large. Please upload a PDF under 25 MB.";
  }
  return null;
}

function formatPageRange(source) {
  if (source.page_start == null) return null;
  if (source.page_end != null && source.page_end !== source.page_start) {
    return `Pages ${source.page_start}–${source.page_end}`;
  }
  return `Page ${source.page_start}`;
}

export default function App() {
  const [bootstrapping, setBootstrapping] = useState(true);
  const [bootError, setBootError] = useState("");
  const [sessionId, setSessionId] = useState(null);

  const [documents, setDocuments] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadNotice, setUploadNotice] = useState("");
  const [isDragOver, setIsDragOver] = useState(false);

  const [messages, setMessages] = useState([]); // { role, content, sources }
  const [inputValue, setInputValue] = useState("");
  const [asking, setAsking] = useState(false);
  const [queryError, setQueryError] = useState("");
  const [expandedSources, setExpandedSources] = useState(() => new Set());

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  const hasIndexedDocument = documents.some((doc) => doc.status === "indexed");
  const atDocumentLimit = documents.length >= MAX_DOCUMENTS;

  const loadSessionState = (session) => {
    setSessionId(session.session_id);
    setDocuments(session.documents || []);
    setMessages(
      (session.messages || []).map((m) => ({
        role: m.role,
        content: m.content,
        sources: m.sources || [],
      }))
    );
  };

  const bootstrapSession = useCallback(async () => {
    setBootstrapping(true);
    setBootError("");
    try {
      const storedId = localStorage.getItem(SESSION_STORAGE_KEY);
      let session = storedId ? await getSession(storedId) : null;
      if (!session) {
        session = await createSession();
        localStorage.setItem(SESSION_STORAGE_KEY, session.session_id);
      }
      loadSessionState(session);
    } catch (err) {
      setBootError(err.message || "Could not start a session.");
    } finally {
      setBootstrapping(false);
    }
  }, []);

  const hasBootstrapped = useRef(false);
  useEffect(() => {
    // Guard against StrictMode's double-invoked mount effect in dev, which
    // would otherwise race two bootstrapSession() calls and create two
    // separate sessions before either write to localStorage lands.
    if (hasBootstrapped.current) return;
    hasBootstrapped.current = true;
    bootstrapSession();
  }, [bootstrapSession]);

  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, asking]);

  const handleNewChat = async () => {
    try {
      const session = await createSession();
      localStorage.setItem(SESSION_STORAGE_KEY, session.session_id);
      loadSessionState(session);
      setInputValue("");
      setUploadError("");
      setUploadNotice("");
      setQueryError("");
    } catch (err) {
      setUploadError(err.message || "Could not start a new chat.");
    }
  };

  const handleFile = useCallback(
    async (file) => {
      setUploadError("");
      setUploadNotice("");

      if (atDocumentLimit) {
        setUploadError(`This chat already has ${MAX_DOCUMENTS} documents. Remove one or start a new chat.`);
        return;
      }

      const validationError = validatePdfFile(file);
      if (validationError) {
        setUploadError(validationError);
        return;
      }

      setUploading(true);
      try {
        const result = await uploadPDF(file, sessionId);
        setDocuments(result.documents || []);
        if (result.status === "no_extractable_text") {
          setUploadNotice(result.message);
        }
      } catch (err) {
        setUploadError(err.message || "Something went wrong while uploading the file.");
      } finally {
        setUploading(false);
      }
    },
    [sessionId, atDocumentLimit]
  );

  const handleRemoveDocument = async (documentId) => {
    setUploadError("");
    setUploadNotice("");
    try {
      const result = await removeDocument(documentId, sessionId);
      setDocuments(result.documents || []);
    } catch (err) {
      setUploadError(err.message || "Could not remove that document.");
    }
  };

  const onFileInputChange = (e) => {
    const file = e.target.files && e.target.files[0];
    if (file) {
      handleFile(file);
    }
    e.target.value = "";
  };

  const onDrop = (e) => {
    e.preventDefault();
    setIsDragOver(false);
    if (atDocumentLimit || uploading) return;
    const file = e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) {
      handleFile(file);
    }
  };

  const onDragOver = (e) => {
    e.preventDefault();
    if (atDocumentLimit || uploading) return;
    setIsDragOver(true);
  };

  const onDragLeave = (e) => {
    e.preventDefault();
    setIsDragOver(false);
  };

  const onBrowseClick = () => {
    if (atDocumentLimit || uploading) return;
    fileInputRef.current && fileInputRef.current.click();
  };

  const handleSend = async () => {
    const trimmed = inputValue.trim();
    if (!trimmed || asking || !hasIndexedDocument) return;

    setQueryError("");
    setMessages((prev) => [...prev, { role: "user", content: trimmed, sources: [] }]);
    setInputValue("");
    setAsking(true);

    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }

    try {
      const result = await askQuestion(trimmed, sessionId);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.answer, sources: result.sources || [] },
      ]);
    } catch (err) {
      setQueryError(err.message || "Something went wrong while getting the answer.");
    } finally {
      setAsking(false);
    }
  };

  const toggleSources = (idx) => {
    setExpandedSources((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) {
        next.delete(idx);
      } else {
        next.add(idx);
      }
      return next;
    });
  };

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const onInputChange = (e) => {
    setInputValue(e.target.value);
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
    }
  };

  if (bootstrapping) {
    return (
      <div className="app-shell app-shell-centered">
        <div className="boot-message">Starting your session…</div>
      </div>
    );
  }

  if (bootError) {
    return (
      <div className="app-shell app-shell-centered">
        <div className="boot-message">
          <p>{bootError}</p>
          <button className="send-button" onClick={bootstrapSession}>
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-header">
          <div className="sidebar-logo">PDF Chat</div>
          <p className="sidebar-subtitle">Ask questions about your documents</p>
        </div>

        <div className="sidebar-content">
          <div className="doc-panel">
            <div className="doc-panel-header">
              <span>Documents {documents.length}/{MAX_DOCUMENTS}</span>
              <button className="new-chat-button" onClick={handleNewChat}>
                New Chat
              </button>
            </div>

            {documents.length > 0 && (
              <ul className="doc-list">
                {documents.map((doc) => (
                  <li key={doc.id} className="doc-list-item">
                    <span
                      className={`doc-status-icon ${doc.status !== "indexed" ? "doc-status-icon-warning" : ""}`}
                      title={doc.status}
                    >
                      {doc.status === "indexed" ? "✓" : "⚠"}
                    </span>
                    <span className="doc-filename" title={doc.filename}>
                      {doc.filename}
                    </span>
                    <button
                      className="doc-remove-btn"
                      aria-label={`Remove ${doc.filename}`}
                      onClick={() => handleRemoveDocument(doc.id)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {!atDocumentLimit && (
              <div
                className={`dropzone dropzone-compact ${isDragOver ? "dropzone-active" : ""} ${
                  uploading ? "dropzone-disabled" : ""
                }`}
                onDrop={onDrop}
                onDragOver={onDragOver}
                onDragLeave={onDragLeave}
                onClick={onBrowseClick}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="application/pdf"
                  className="dropzone-input"
                  onChange={onFileInputChange}
                  disabled={uploading}
                />
                <p className="dropzone-text">
                  {uploading ? "Uploading and indexing…" : "+ Add PDF"}
                </p>
                {!uploading && <p className="dropzone-subtext">drag & drop or click</p>}
                {uploading && (
                  <div className="spinner" role="status" aria-label="Uploading">
                    <div className="spinner-circle"></div>
                  </div>
                )}
              </div>
            )}

            {uploadError && (
              <div className="error-message" role="alert">
                {uploadError}
              </div>
            )}
            {uploadNotice && (
              <div className="notice-message" role="status">
                {uploadNotice}
              </div>
            )}
          </div>
        </div>
      </aside>

      <main className="chat-area">
        <div className="chat-messages">
          {messages.length === 0 && (
            <div className="empty-state">
              {hasIndexedDocument
                ? "Your documents are ready. Ask a question to get started."
                : "Upload a PDF to start chatting with it."}
            </div>
          )}

          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`message-row ${
                msg.role === "user" ? "message-row-user" : "message-row-assistant"
              }`}
            >
              <div
                className={`message-bubble ${
                  msg.role === "user" ? "message-bubble-user" : "message-bubble-assistant"
                }`}
              >
                {msg.content}
                {msg.sources && msg.sources.length > 0 && (
                  <div className="sources-block">
                    <button
                      className="sources-toggle"
                      onClick={() => toggleSources(idx)}
                      aria-expanded={expandedSources.has(idx)}
                    >
                      Sources {expandedSources.has(idx) ? "▲" : "▼"}
                    </button>
                    {expandedSources.has(idx) && (
                      <ul className="sources-list">
                        {msg.sources.map((source, sourceIdx) => (
                          <li key={sourceIdx}>
                            {source.filename}
                            {formatPageRange(source) ? ` — ${formatPageRange(source)}` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}

          {asking && (
            <div className="message-row message-row-assistant">
              <div className="message-bubble message-bubble-assistant typing-indicator">
                <span className="typing-dot"></span>
                <span className="typing-dot"></span>
                <span className="typing-dot"></span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {queryError && (
          <div className="error-message error-message-chat" role="alert">
            {queryError}
          </div>
        )}

        <div className="chat-input-bar">
          <textarea
            ref={textareaRef}
            className="chat-input"
            placeholder={
              hasIndexedDocument
                ? "Ask a question about your documents…"
                : "Upload a PDF to start chatting"
            }
            value={inputValue}
            onChange={onInputChange}
            onKeyDown={onKeyDown}
            disabled={!hasIndexedDocument || asking}
            rows={1}
          />
          <button
            className="send-button"
            onClick={handleSend}
            disabled={!hasIndexedDocument || asking || !inputValue.trim()}
          >
            {asking ? "Sending…" : "Send"}
          </button>
        </div>
      </main>
    </div>
  );
}
