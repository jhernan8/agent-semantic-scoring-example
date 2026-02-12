"""In-memory conversation store.

Single-user demo — one conversation at a time is fine.
Data lives only for the lifetime of the server process.
"""

from __future__ import annotations

import threading
from typing import Any

_store: dict = {}
_lock = threading.Lock()


# ── Public API ──────────────────────────────────────────────────────────


def ensure_conversation(conversation_id: str) -> dict:
    """Create the conversation entry if it doesn't exist. Return it."""
    with _lock:
        if conversation_id not in _store:
            _store[conversation_id] = {"turns": {}}
        return _store[conversation_id]


def save_turn(
    conversation_id: str,
    turn_id: str,
    user_message: str,
    assistant_response: str,
    context: str | None = None,
    tools_used: list[str] | None = None,
) -> None:
    """Save a completed turn (before scoring)."""
    with _lock:
        conv = _store.setdefault(conversation_id, {"turns": {}})
        conv["turns"][turn_id] = {
            "user_message": user_message,
            "assistant_response": assistant_response,
            "context": context,
            "tools_used": tools_used or [],
            "scoring_status": "pending",
            "scores": None,
            "score_details": None,
        }


def save_scores(
    conversation_id: str,
    turn_id: str,
    scores: dict[str, Any],
    details: dict[str, dict],
) -> None:
    """Attach evaluation scores to an existing turn."""
    with _lock:
        turn = _store[conversation_id]["turns"][turn_id]
        turn["scoring_status"] = "complete"
        turn["scores"] = scores
        turn["score_details"] = details


def save_score_error(conversation_id: str, turn_id: str, error: str) -> None:
    """Mark scoring as failed."""
    with _lock:
        turn = _store[conversation_id]["turns"][turn_id]
        turn["scoring_status"] = "error"
        turn["scores"] = None
        turn["score_details"] = {"error": error}


def get_turn(conversation_id: str, turn_id: str) -> dict | None:
    """Return a single turn dict, or None."""
    conv = _store.get(conversation_id)
    if not conv:
        return None
    return conv["turns"].get(turn_id)


def get_conversation(conversation_id: str) -> dict | None:
    """Return the full conversation dict."""
    return _store.get(conversation_id)


def get_all_turns(conversation_id: str) -> list[dict]:
    """Return turns as an ordered list."""
    conv = _store.get(conversation_id)
    if not conv:
        return []
    return [{"turn_id": tid, **tdata} for tid, tdata in conv.get("turns", {}).items()]
