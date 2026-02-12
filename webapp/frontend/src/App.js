import React, { useState, useRef, useEffect, useCallback } from "react";
import ChatWindow from "./components/ChatWindow";
import ScorePanel from "./components/ScorePanel";
import { sendMessage, getScore, resetConversation } from "./api";

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  // Each entry: { turnId, conversationId, query, scoringStatus, scores, scoreDetails }
  const [scoreEntries, setScoreEntries] = useState([]);
  const pollingRef = useRef({});

  // Poll for score updates
  const pollScore = useCallback((convId, turnId) => {
    if (pollingRef.current[turnId]) return; // already polling

    const intervalId = setInterval(async () => {
      try {
        const data = await getScore(convId, turnId);
        if (data.scoring_status !== "pending") {
          clearInterval(pollingRef.current[turnId]);
          delete pollingRef.current[turnId];
          setScoreEntries((prev) =>
            prev.map((e) =>
              e.turnId === turnId
                ? {
                    ...e,
                    scoringStatus: data.scoring_status,
                    scores: data.scores,
                    scoreDetails: data.score_details,
                  }
                : e,
            ),
          );
        }
      } catch {
        // silently retry
      }
    }, 2000);

    pollingRef.current[turnId] = intervalId;
  }, []);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      Object.values(pollingRef.current).forEach(clearInterval);
    };
  }, []);

  const handleSend = async () => {
    const text = input.trim();
    if (!text || loading) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    try {
      const data = await sendMessage(text);
      setConversationId(data.conversation_id);

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.assistant_response,
          toolsUsed: data.tools_used,
          turnId: data.turn_id,
          sources: data.sources || [],
          context: data.context || null,
        },
      ]);

      // Add a pending score entry
      const entry = {
        turnId: data.turn_id,
        conversationId: data.conversation_id,
        query: text,
        scoringStatus: "pending",
        scores: null,
        scoreDetails: null,
      };
      setScoreEntries((prev) => [...prev, entry]);

      // Start polling for scores
      pollScore(data.conversation_id, data.turn_id);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${err.message}` },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async () => {
    // Stop all polling
    Object.values(pollingRef.current).forEach(clearInterval);
    pollingRef.current = {};

    await resetConversation();
    setMessages([]);
    setScoreEntries([]);
    setConversationId(null);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="app-container">
      <ChatWindow
        messages={messages}
        input={input}
        loading={loading}
        onInputChange={setInput}
        onSend={handleSend}
        onKeyDown={handleKeyDown}
        onReset={handleReset}
      />
      <ScorePanel entries={scoreEntries} />
    </div>
  );
}
