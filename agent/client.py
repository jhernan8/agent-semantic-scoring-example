"""Factory helpers for Azure AI / OpenAI clients."""

from __future__ import annotations

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

from agent.config import AgentConfig


def create_project_client(config: AgentConfig | None = None) -> AIProjectClient:
    """Return a configured AIProjectClient."""
    config = config or AgentConfig()
    return AIProjectClient(
        endpoint=config.project_endpoint,
        credential=DefaultAzureCredential(),
    )


def create_openai_client(config: AgentConfig | None = None):
    """Return an OpenAI client obtained from the project client.

    The caller is responsible for closing it (or using it as a context manager).
    """
    project_client = create_project_client(config)
    return project_client.get_openai_client()
