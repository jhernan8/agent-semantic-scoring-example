const API_BASE = process.env.REACT_APP_API_URL || "";

/**
 * Send a chat message. Returns { conversation_id, turn_id, assistant_response, tools_used, context }
 */
export async function sendMessage(message) {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Chat failed: ${err}`);
  }
  return res.json();
}

/**
 * Poll scoring status for a turn.
 * Returns { turn_id, scoring_status, scores, score_details }
 */
export async function getScore(conversationId, turnId) {
  const res = await fetch(`${API_BASE}/api/score/${conversationId}/${turnId}`);
  if (!res.ok) {
    throw new Error("Score fetch failed");
  }
  return res.json();
}

/**
 * Get full conversation history.
 */
export async function getHistory(conversationId) {
  const res = await fetch(`${API_BASE}/api/history/${conversationId}`);
  if (!res.ok) {
    throw new Error("History fetch failed");
  }
  return res.json();
}

/**
 * Reset the conversation.
 */
export async function resetConversation() {
  const res = await fetch(`${API_BASE}/api/reset`, { method: "POST" });
  return res.json();
}
