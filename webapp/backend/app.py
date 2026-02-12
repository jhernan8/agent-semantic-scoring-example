"""FastAPI backend for chatbot with async scoring.

Endpoints
---------
POST /api/chat          — send a message, get response + turn_id immediately
GET  /api/score/{cid}/{tid}  — poll for scoring results
GET  /api/history/{cid}      — get full conversation history
POST /api/reset              — reset conversation (start fresh)
"""

from __future__ import annotations

import sys
import os
import uuid
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Make the agent package importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import AgentConfig
from agent.conversation import AgentConversation
from agent.scoring import ResponseScorer

import store

# ── App setup ──────────────────────────────────────────────────────────

app = FastAPI(title="Agent Chat API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Singleton state (single-user demo) ─────────────────────────────────

_config = AgentConfig()
_conversation: AgentConversation | None = None
_scorer: ResponseScorer | None = None


def _get_conversation() -> AgentConversation:
    global _conversation
    if _conversation is None:
        _conversation = AgentConversation(_config)
        store.ensure_conversation(_conversation.conversation_id)
    return _conversation


def _get_scorer() -> ResponseScorer:
    global _scorer
    if _scorer is None:
        _scorer = ResponseScorer(_config)
    return _scorer


# ── Request / Response models ──────────────────────────────────────────


class ChatRequest(BaseModel):
    message: str


class SourceItem(BaseModel):
    title: str
    url: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    turn_id: str
    assistant_response: str
    tools_used: list[str]
    context: str | None = None
    sources: list[SourceItem] = []


class ScoreResponse(BaseModel):
    turn_id: str
    scoring_status: str  # "pending" | "complete" | "error"
    scores: dict | None = None
    score_details: dict | None = None


class HistoryTurn(BaseModel):
    turn_id: str
    user_message: str
    assistant_response: str
    context: str | None = None
    tools_used: list[str]
    scoring_status: str
    scores: dict | None = None
    score_details: dict | None = None


class HistoryResponse(BaseModel):
    conversation_id: str
    turns: list[HistoryTurn]


# ── Background scoring ─────────────────────────────────────────────────


def _score_in_background(
    conversation_id: str,
    turn_id: str,
    query: str,
    response: str,
    context: str | None,
    tools_used: list[str] | None = None,
    conversation_history: list | None = None,
) -> None:
    """Run evaluators in a background thread so the chat response is instant."""
    try:
        scorer = _get_scorer()
        scored = scorer.score(
            query,
            response,
            context=context,
            tools_used=tools_used,
            conversation_history=conversation_history,
        )
        store.save_scores(conversation_id, turn_id, scored.scores, scored.details)
    except Exception as exc:
        store.save_score_error(conversation_id, turn_id, str(exc))


# ── Endpoints ──────────────────────────────────────────────────────────


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    """Send a user message, get the assistant response immediately.

    Scoring runs asynchronously — poll ``/api/score/{cid}/{tid}`` for results.
    """
    conv = _get_conversation()
    assistant_text = conv.send(req.message)
    turn = conv.get_last_turn()
    turn_id = str(uuid.uuid4())

    # Persist turn
    store.save_turn(
        conversation_id=conv.conversation_id,
        turn_id=turn_id,
        user_message=req.message,
        assistant_response=assistant_text,
        context=turn.context if turn else None,
        tools_used=turn.tools_used if turn else [],
    )

    # Kick off scoring in the background
    # Pass prior turns so evaluators see multi-turn context
    prior_turns = conv.turns[:-1] if len(conv.turns) > 1 else None
    threading.Thread(
        target=_score_in_background,
        args=(
            conv.conversation_id,
            turn_id,
            req.message,
            assistant_text,
            turn.context if turn else None,
            turn.tools_used if turn else [],
            prior_turns,
        ),
        daemon=True,
    ).start()

    return ChatResponse(
        conversation_id=conv.conversation_id,
        turn_id=turn_id,
        assistant_response=assistant_text,
        tools_used=turn.tools_used if turn else [],
        context=turn.context if turn else None,
        sources=[
            {"title": s.title, "url": s.url} for s in (turn.sources if turn else [])
        ],
    )


@app.get("/api/score/{conversation_id}/{turn_id}", response_model=ScoreResponse)
def get_score(conversation_id: str, turn_id: str):
    """Poll this endpoint to check if scoring is done for a turn."""
    turn_data = store.get_turn(conversation_id, turn_id)
    if not turn_data:
        raise HTTPException(status_code=404, detail="Turn not found")
    return ScoreResponse(
        turn_id=turn_id,
        scoring_status=turn_data["scoring_status"],
        scores=turn_data.get("scores"),
        score_details=turn_data.get("score_details"),
    )


@app.get("/api/history/{conversation_id}", response_model=HistoryResponse)
def get_history(conversation_id: str):
    """Get the full conversation history with scores."""
    turns = store.get_all_turns(conversation_id)
    if not turns:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return HistoryResponse(
        conversation_id=conversation_id,
        turns=[HistoryTurn(**t) for t in turns],
    )


@app.post("/api/reset")
def reset():
    """Reset the conversation — start a fresh one."""
    global _conversation
    if _conversation:
        _conversation.close()
        _conversation = None
    return {"status": "ok", "message": "Conversation reset"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
