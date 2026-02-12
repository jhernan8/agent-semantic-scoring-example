"""Per-response scoring using Azure AI Evaluation evaluators."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from azure.ai.evaluation import (
    RelevanceEvaluator,
    CoherenceEvaluator,
    FluencyEvaluator,
    GroundednessEvaluator,
    TaskAdherenceEvaluator,
)

from agent.config import AgentConfig
from agent.semantic_evaluator import SemanticScoringEvaluator


# ── Evaluator registry ─────────────────────────────────────────────────

# Maps short names (used in config) → (evaluator class, score key in result dict)
_QUALITY_EVALUATORS: dict[str, tuple[type, str]] = {
    "relevance": (RelevanceEvaluator, "relevance"),
    "coherence": (CoherenceEvaluator, "coherence"),
    "fluency": (FluencyEvaluator, "fluency"),
    "groundedness": (GroundednessEvaluator, "groundedness"),
    "task_adherence": (TaskAdherenceEvaluator, "task_adherence"),
}

# Custom prompt-based evaluators (instantiated differently from built-ins)
_CUSTOM_EVALUATORS: dict[str, tuple[type, str]] = {
    "semantic_scoring": (SemanticScoringEvaluator, "semantic_score"),
}


@dataclass
class ScoredResponse:
    """Container for a response together with all its evaluation scores."""

    query: str
    response: str
    context: str | None = None
    scores: dict[str, Any] = field(default_factory=dict)
    details: dict[str, dict] = field(default_factory=dict)

    def summary(self) -> str:
        """Human-readable one-liner of scores."""
        parts = []
        for name, value in self.scores.items():
            if isinstance(value, float):
                parts.append(f"{name}={value:.1f}")
            else:
                parts.append(f"{name}={value}")
        return " | ".join(parts) if parts else "no scores"


class ResponseScorer:
    """Scores a single query/response pair using configured evaluators.

    Usage::

        scorer = ResponseScorer(config)
        scored = scorer.score("What is X?", "X is ...")
        print(scored.summary())
    """

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or AgentConfig()
        self._evaluators: dict[str, Any] = {}
        self._score_keys: dict[str, str] = {}

        for name in self.config.evaluators:
            name = name.strip()
            if name in _QUALITY_EVALUATORS:
                cls, score_key = _QUALITY_EVALUATORS[name]
                self._evaluators[name] = cls(model_config=self.config.model_config)
                self._score_keys[name] = score_key
            elif name in _CUSTOM_EVALUATORS:
                cls, score_key = _CUSTOM_EVALUATORS[name]
                self._evaluators[name] = cls(model_config=self.config.model_config)
                self._score_keys[name] = score_key

    @staticmethod
    def _build_contextual_query(
        query: str, conversation_history: list | None = None
    ) -> str:
        """Prepend prior user messages to the query.

        This gives evaluators (especially task-adherence) the multi-turn
        context so they understand implicit references like
        "what's the weather?" after an earlier turn about Chicago.

        Only prior *user* messages are included — assistant responses are
        omitted to avoid blowing up the evaluator's token window (agent
        replies can be very long, especially with tool-augmented agents).
        """
        if not conversation_history:
            return query

        lines: list[str] = ["[Prior user messages for context]"]
        for past_turn in conversation_history:
            lines.append(f"- {past_turn.user_message}")
        lines.append("")
        lines.append("[Current user message]")
        lines.append(query)
        return "\n".join(lines)

    def score(
        self,
        query: str,
        response: str,
        context: str | None = None,
        tools_used: list[str] | None = None,
        conversation_history: list | None = None,
    ) -> ScoredResponse:
        """Run all configured evaluators and return a ScoredResponse.

        Args:
            query: The user's question.
            response: The agent's response text.
            context: Grounding context from tool/search outputs (used by
                     the groundedness evaluator).
            tools_used: List of tool names invoked for this turn.
            conversation_history: Prior Turn objects from the conversation.
                If provided, they are prepended to the query so evaluators
                can judge the response in its full multi-turn context.
        """
        contextual_query = self._build_contextual_query(query, conversation_history)
        scored = ScoredResponse(query=query, response=response, context=context)

        # Bing grounding does not expose raw search content to developers,
        # so context-dependent evaluators cannot meaningfully score.
        bing_only = tools_used and all(
            t in ("bing_grounding", "web_search") for t in tools_used
        )

        for name, evaluator in self._evaluators.items():
            try:
                # Fluency only needs response
                if name == "fluency":
                    result = evaluator(response=response)
                # Groundedness needs context; skip if none available
                elif name in ("groundedness", "semantic_scoring"):
                    if bing_only:
                        scored.scores[name] = None
                        scored.details[name] = {
                            "score": None,
                            "reason": "Skipped — Bing grounding does not expose source content to developers",
                            "result": "skipped",
                        }
                        continue
                    if context:
                        result = evaluator(
                            query=contextual_query, response=response, context=context
                        )
                    else:
                        scored.scores[name] = None
                        scored.details[name] = {
                            "score": None,
                            "reason": "No grounding context available (no tool/search output)",
                            "result": "skipped",
                        }
                        continue
                # Task adherence benefits from seeing tool context so it
                # can verify whether claims are backed by actual tool data.
                # We embed the context into the response so the evaluator's
                # prompty template can inspect it alongside the answer.
                elif name == "task_adherence":
                    ta_response = response
                    if context:
                        ta_response = (
                            f"[TOOL_RESULTS]\n{context}\n[/TOOL_RESULTS]\n\n"
                            f"[ASSISTANT_RESPONSE]\n{response}\n[/ASSISTANT_RESPONSE]"
                        )
                    elif tools_used:
                        ta_response = (
                            f"[TOOL_RESULTS]\n(no content returned from tools: {', '.join(tools_used)})\n[/TOOL_RESULTS]\n\n"
                            f"[ASSISTANT_RESPONSE]\n{response}\n[/ASSISTANT_RESPONSE]"
                        )
                    result = evaluator(query=contextual_query, response=ta_response)
                else:
                    result = evaluator(query=contextual_query, response=response)

                score_key = self._score_keys[name]
                scored.scores[name] = result.get(score_key)

                # Custom evaluators return richer detail fields
                if name in _CUSTOM_EVALUATORS:
                    scored.details[name] = {
                        "score": result.get(score_key),
                        "confidence": result.get("confidence"),
                        "evidence": result.get("evidence", []),
                        "coverage": result.get("coverage", ""),
                        "hallucination_flags": result.get("hallucination_flags", []),
                        "reason": result.get("reason", ""),
                    }
                else:
                    scored.details[name] = {
                        "score": result.get(score_key),
                        "reason": result.get(f"{score_key}_reason", ""),
                        "result": result.get(f"{score_key}_result", ""),
                    }
            except Exception as exc:
                scored.scores[name] = None
                scored.details[name] = {"error": str(exc)}

        return scored

    def score_turn(
        self, turn, conversation_history: list | None = None
    ) -> ScoredResponse:
        """Score a Turn object (from AgentConversation) and attach scores to it.

        Args:
            turn: The current Turn being scored.
            conversation_history: Prior Turn objects (excluding the current one).
                Passing these lets evaluators judge the response in its full
                multi-turn context.
        """
        scored = self.score(
            turn.user_message,
            turn.assistant_response,
            context=turn.context,
            tools_used=turn.tools_used if hasattr(turn, "tools_used") else None,
            conversation_history=conversation_history,
        )
        turn.scores = scored.scores
        return scored
