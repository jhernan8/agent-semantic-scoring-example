"""Semantic Scoring — custom prompt-based evaluator for RAG trustworthiness.

This module implements the SemanticScoringEvaluator, a prompt-based custom
evaluator that measures how faithfully an LLM response reflects the retrieved
knowledge-base context (RAG grounding).

It produces:
  - semantic_score (1-5):  confidence score aligned with other Azure AI evaluators
  - confidence (0.0-1.0):  normalised trust metric for end-user display
  - evidence:              list of source excerpts supporting the response
  - coverage:              how much of the response is backed by sources
  - hallucination_flags:   claims NOT supported by the context
  - reason:                short human-readable explanation

Design notes
------------
* Uses the Prompty pattern recommended by Azure AI Foundry for custom
  prompt-based evaluators (see: Custom evaluators → Prompt-based evaluators).
* The evaluator is domain-agnostic — works across clinical, financial, HR,
  or any enterprise knowledge base.
* It only *reads* the knowledge-base context; it never modifies it.
* Intended to run at runtime for every agent conversation turn.
"""

from __future__ import annotations

import json
import os
from typing import Any

from promptflow.client import load_flow


class SemanticScoringEvaluator:
    """Prompt-based evaluator that scores RAG response faithfulness.

    Loads a Prompty template and uses a judge LLM to compare the response
    against retrieved knowledge-base context, producing a single confidence
    score plus evidence lineage.

    Usage::

        evaluator = SemanticScoringEvaluator(model_config=model_config)
        result = evaluator(
            query="What is the sepsis protocol?",
            response="Administer antibiotics within 3 hours...",
            context="Sepsis bundle guidelines state..."
        )
        print(result["semantic_score"])   # 1-5
        print(result["confidence"])       # 0.0-1.0

    Parameters
    ----------
    model_config : dict
        Azure OpenAI model configuration dict with keys like
        ``azure_endpoint``, ``azure_deployment``, etc.
    """

    # Keys this evaluator writes into the result dict
    SCORE_KEY = "semantic_score"

    def __init__(self, model_config: dict[str, Any]) -> None:
        self._model_config = model_config
        prompty_path = os.path.join(
            os.path.dirname(__file__), "prompts", "semantic_scoring.prompty"
        )
        self._flow = load_flow(
            source=prompty_path,
            model={"configuration": model_config},
        )

    # ── callable interface (matches Azure AI Evaluation convention) ──

    def __call__(
        self,
        *,
        query: str,
        response: str,
        context: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Run the semantic scoring evaluation.

        Parameters
        ----------
        query : str
            The user's question.
        response : str
            The LLM-generated answer.
        context : str
            Retrieved knowledge-base content (RAG context).

        Returns
        -------
        dict
            Keys: ``semantic_score``, ``confidence``, ``evidence``,
            ``coverage``, ``hallucination_flags``, ``reason``.
        """
        llm_output = self._flow(query=query, response=response, context=context)

        parsed = self._parse_output(llm_output)

        # Guarantee required keys exist with safe defaults
        parsed.setdefault("semantic_score", None)
        parsed.setdefault("confidence", None)
        parsed.setdefault("evidence", [])
        parsed.setdefault("coverage", "unknown")
        parsed.setdefault("hallucination_flags", [])
        parsed.setdefault("reason", "")

        # Normalise confidence from score if LLM didn't compute it correctly
        if parsed["semantic_score"] is not None and parsed["confidence"] is None:
            parsed["confidence"] = round((parsed["semantic_score"] - 1) / 4, 2)

        return parsed

    # ── internals ────────────────────────────────────────────────────

    @staticmethod
    def _parse_output(llm_output: str | dict) -> dict[str, Any]:
        """Parse LLM output into a dict, handling edge cases gracefully."""
        if isinstance(llm_output, dict):
            return llm_output

        text = str(llm_output).strip()

        # Strip markdown code-fence wrappers if present
        if text.startswith("```"):
            # Remove opening ```json or ``` line
            first_newline = text.index("\n")
            text = text[first_newline + 1 :]
            # Remove closing ```
            if text.rstrip().endswith("```"):
                text = text.rstrip()[:-3].rstrip()

        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return {
                "semantic_score": None,
                "confidence": None,
                "evidence": [],
                "coverage": "unknown",
                "hallucination_flags": [],
                "reason": f"Failed to parse evaluator output: {text[:200]}",
            }
