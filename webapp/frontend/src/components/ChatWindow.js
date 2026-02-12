import React, { useRef, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";

export default function ChatWindow({
  messages,
  input,
  loading,
  onInputChange,
  onSend,
  onKeyDown,
  onReset,
}) {
  const bottomRef = useRef(null);
  const [contextModal, setContextModal] = useState(null); // holds context string when open

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  return (
    <div className="chat-pane">
      {/* Header */}
      <div className="chat-header">
        <h1>Agent Chat</h1>
        <button className="reset-btn" onClick={onReset}>
          New Chat
        </button>
      </div>

      {/* Messages */}
      <div className="messages-container">
        {messages.length === 0 && (
          <div className="score-empty" style={{ marginTop: "30vh" }}>
            Send a message to start chatting with the agent.
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            <div className="message-label">
              {msg.role === "user" ? "You" : "Agent"}
            </div>
            <div className="message-bubble">
              {msg.role === "assistant" ? (
                <ReactMarkdown
                  components={{
                    a: ({ href, children }) => (
                      <a href={href} target="_blank" rel="noopener noreferrer">
                        {children}
                      </a>
                    ),
                  }}
                >
                  {msg.content}
                </ReactMarkdown>
              ) : (
                msg.content
              )}
            </div>
            {msg.sources && msg.sources.length > 0 && (
              <div className="message-sources">
                <span className="sources-label">Sources:</span>
                {msg.sources.map((src, j) =>
                  src.url ? (
                    <a
                      key={j}
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="source-link"
                    >
                      {src.title}
                    </a>
                  ) : (
                    <span key={j} className="source-link no-url">
                      {src.title}
                    </span>
                  ),
                )}
              </div>
            )}
            <div className="message-actions">
              {msg.context && (
                <button
                  className="context-btn"
                  title="View context"
                  onClick={() => setContextModal(msg.context)}
                >
                  🔍 Context
                </button>
              )}
              {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                <span className="tools-badge">
                  🔧 {msg.toolsUsed.join(", ")}
                </span>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="message assistant">
            <div className="message-label">Agent</div>
            <div className="thinking-indicator">
              <span />
              <span />
              <span />
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Context Modal */}
      {contextModal && (
        <div className="modal-overlay" onClick={() => setContextModal(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>🔍 Agent Context</h3>
              <button
                className="modal-close"
                onClick={() => setContextModal(null)}
              >
                ✕
              </button>
            </div>
            <div className="modal-body">
              <pre>{contextModal}</pre>
            </div>
          </div>
        </div>
      )}

      {/* Input */}
      <div className="input-area">
        <form
          className="input-form"
          onSubmit={(e) => {
            e.preventDefault();
            onSend();
          }}
        >
          <input
            className="input-field"
            type="text"
            placeholder="Type your message…"
            value={input}
            onChange={(e) => onInputChange(e.target.value)}
            onKeyDown={onKeyDown}
            disabled={loading}
            autoFocus
          />
          <button
            className="send-btn"
            type="submit"
            disabled={loading || !input.trim()}
          >
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
