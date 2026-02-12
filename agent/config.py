"""Configuration for the agent and scoring setup."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class AgentConfig:
    """Holds all configuration needed for the agent and evaluation pipeline.

    Values fall back to environment variables so the same code works in
    notebooks, CLI scripts, and (later) a web app.
    """

    # Azure AI Foundry project endpoint
    project_endpoint: str = field(
        default_factory=lambda: os.environ.get(
            "PROJECT_ENDPOINT",
            "https://score-agent-foundry.services.ai.azure.com/api/projects/score-agent-proj",
        )
    )

    # The name of the deployed agent in Foundry
    agent_name: str = field(
        default_factory=lambda: os.environ.get("AGENT_NAME", "MyAgent")
    )

    # Model deployment used by the evaluator judge (not the agent itself)
    model_deployment: str = field(
        default_factory=lambda: os.environ.get("MODEL_DEPLOYMENT_NAME", "gpt-4.1")
    )

    # Which evaluators to run on every response (keys used by azure-ai-evaluation)
    evaluators: list[str] = field(
        default_factory=lambda: os.environ.get(
            "EVALUATORS",
            "relevance,coherence,fluency,groundedness,task_adherence,semantic_scoring",
        ).split(",")
    )

    # ── derived helpers ────────────────────────────────────────────────

    @property
    def azure_openai_endpoint(self) -> str:
        """Extract the Azure OpenAI base URL from the Foundry project endpoint."""
        return self.project_endpoint.split("/api/projects")[0]

    @property
    def model_config(self) -> dict:
        """Model config dict expected by azure-ai-evaluation quality evaluators."""
        return {
            "azure_endpoint": self.azure_openai_endpoint,
            "azure_deployment": self.model_deployment,
            # DefaultAzureCredential is used when api_key is omitted
        }

    @property
    def azure_ai_project(self) -> str:
        """Project scope string expected by safety evaluators."""
        return self.project_endpoint
