"""Multi-turn conversation management with an Azure AI Foundry agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from agent.config import AgentConfig
from agent.client import create_project_client


@dataclass
class Source:
    """A single citation source extracted from the agent response."""

    title: str
    url: str | None = None


@dataclass
class Turn:
    """One user→assistant exchange."""

    user_message: str
    assistant_response: str
    context: str | None = None  # grounding context from tool/search results
    tools_used: list[str] = field(default_factory=list)  # which tools were invoked
    sources: list[Source] = field(default_factory=list)  # structured citation sources
    scores: dict | None = None  # populated by ResponseScorer


class AgentConversation:
    """Manages a multi-turn conversation with a Foundry agent.

    Usage::

        conv = AgentConversation(config)
        response_text = conv.send("Hello!")
        response_text = conv.send("Follow-up question")
        conv.close()
    """

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or AgentConfig()
        self._project_client = create_project_client(self.config)
        self._openai_client = self._project_client.get_openai_client()

        # Validate the agent exists in Foundry (does NOT create a new one)
        agent = self._project_client.agents.get(agent_name=self.config.agent_name)
        self._agent_name: str = agent.name
        print(f"Connected to existing agent: {agent.name}")

        # Create a persistent conversation for multi-turn context
        self._conversation = self._openai_client.conversations.create()
        self.conversation_id: str = self._conversation.id

        self.turns: list[Turn] = []

    # ── public API ─────────────────────────────────────────────────────

    def send(self, user_message: str) -> str:
        """Send a message and return the assistant's response text.

        Also extracts grounding context from any tool/search outputs
        (e.g. Bing search results) so it can be used by the
        groundedness evaluator.
        """
        response = self._openai_client.responses.create(
            conversation=self.conversation_id,
            extra_body={
                "agent": {
                    "name": self._agent_name,
                    "type": "agent_reference",
                }
            },
            input=user_message,
            include=["file_search_call.results"],
        )

        assistant_text: str = response.output_text
        context, tools_used, sources = self._extract_context(response)

        self.turns.append(
            Turn(
                user_message=user_message,
                assistant_response=assistant_text,
                context=context,
                tools_used=tools_used,
                sources=sources,
            )
        )
        return assistant_text

    @staticmethod
    def _extract_context(response) -> tuple[str | None, list[str], list[Source]]:
        """Extract grounding context from any tool the agent invoked.

        Works generically with:
        - **Bing grounding** — citations come as url_citation annotations
        - **Azure AI Search** — results appear in function_call_output or
          as file_citation / url_citation annotations
        - **Custom RAG functions** — content returned in function_call_output
        - **File search** — file_citation annotations
        - Any other tool — any ``*_output`` item is captured

        Returns:
            (context_string | None, list_of_tool_names_used, list_of_sources)
        """
        context_parts: list[str] = []
        tools_used: list[str] = []
        sources: list[Source] = []

        for item in getattr(response, "output", []):
            item_type = getattr(item, "type", "")

            # ── Tool invocations (call items): track which tools fired ──
            if item_type.endswith("_call") and not item_type.endswith("_call_output"):
                # e.g. bing_grounding_call, azure_search_call, function_call
                tool_label = item_type.removesuffix("_call")
                # For generic function calls, try to grab the function name
                name = getattr(item, "name", None) or tool_label
                if name not in tools_used:
                    tools_used.append(name)

                # file_search_call contains results when include=["file_search_call.results"]
                results = getattr(item, "results", None) or []
                for result in results:
                    fname = getattr(result, "filename", "") or getattr(
                        result, "file_id", ""
                    )
                    # Azure Foundry: text is directly on the result object
                    text = getattr(result, "text", "") or ""
                    if not text:
                        # OpenAI format: content is a list of text blocks
                        content_blocks = getattr(result, "content", []) or []
                        parts = []
                        for block in content_blocks:
                            t = getattr(block, "text", "") or ""
                            if t.strip():
                                parts.append(t.strip())
                        text = "\n".join(parts)
                    if text.strip():
                        header = f"Source: {fname}\n" if fname else ""
                        context_parts.append(header + text.strip())
                    elif fname:
                        context_parts.append(f"Source: {fname}")
                continue

            # ── Tool outputs: capture any non-empty content ─────────────
            if item_type.endswith("_output"):
                # file_search_call_output has results with nested content
                results = getattr(item, "results", None)
                if results:
                    for result in results:
                        fname = getattr(result, "filename", "") or getattr(
                            result, "file_id", ""
                        )
                        # Content is a list of text blocks
                        content_blocks = getattr(result, "content", []) or []
                        texts = []
                        for block in content_blocks:
                            t = getattr(block, "text", "") or ""
                            if t.strip():
                                texts.append(t.strip())
                        if texts:
                            header = f"Source: {fname}\n" if fname else ""
                            context_parts.append(header + "\n".join(texts))
                        elif fname:
                            context_parts.append(f"Source: {fname}")
                else:
                    # Generic tool output (Bing, custom functions, etc.)
                    output = getattr(item, "output", "")
                    if output and str(output).strip():
                        context_parts.append(str(output))
                continue

            # ── Assistant message: mine annotations for citations ─────
            if item_type == "message":
                content_items = getattr(item, "content", []) or []
                for content_block in content_items:
                    annotations = getattr(content_block, "annotations", []) or []
                    for ann in annotations:
                        ann_type = getattr(ann, "type", "")
                        if ann_type == "url_citation":
                            title = getattr(ann, "title", "")
                            url = getattr(ann, "url", "")
                            if title:
                                context_parts.append(
                                    f"Source: {title}\nURL: {url}" if url else title
                                )
                            if title or url:
                                sources.append(
                                    Source(title=title or url, url=url or None)
                                )
                        elif ann_type == "file_citation":
                            # Azure AI Search / file search citations
                            # Try nested structure first (ann.file_citation.*)
                            nested = getattr(ann, "file_citation", None)
                            if nested:
                                filename = (
                                    getattr(nested, "filename", "")
                                    or getattr(nested, "file_id", "")
                                    or getattr(ann, "filename", "")
                                    or getattr(ann, "file_id", "")
                                )
                                quote = (
                                    getattr(nested, "quote", "")
                                    or getattr(nested, "text", "")
                                    or getattr(ann, "quote", "")
                                    or getattr(ann, "text", "")
                                )
                            else:
                                filename = getattr(ann, "filename", "") or getattr(
                                    ann, "file_id", ""
                                )
                                quote = getattr(ann, "quote", "") or getattr(
                                    ann, "text", ""
                                )
                            if quote:
                                context_parts.append(
                                    f"Source: {filename}\n{quote}"
                                    if filename
                                    else quote
                                )
                            elif filename:
                                context_parts.append(f"Source: {filename}")

        # Deduplicate (same source can be cited multiple times)
        seen: set[str] = set()
        unique: list[str] = []
        for part in context_parts:
            if part not in seen:
                seen.add(part)
                unique.append(part)

        # Deduplicate sources by url
        seen_urls: set[str] = set()
        unique_sources: list[Source] = []
        for src in sources:
            key = src.url or src.title
            if key not in seen_urls:
                seen_urls.add(key)
                unique_sources.append(src)

        return ("\n\n".join(unique) if unique else None, tools_used, unique_sources)

    def get_last_turn(self) -> Turn | None:
        """Return the most recent turn, or None if no turns yet."""
        return self.turns[-1] if self.turns else None

    def get_history(self) -> list[dict]:
        """Return the conversation history as a list of dicts (useful for UIs)."""
        history = []
        for turn in self.turns:
            history.append({"role": "user", "content": turn.user_message})
            history.append(
                {
                    "role": "assistant",
                    "content": turn.assistant_response,
                    "context": turn.context,
                    "tools_used": turn.tools_used,
                    "scores": turn.scores,
                }
            )
        return history

    def close(self) -> None:
        """Release underlying clients."""
        try:
            self._openai_client.close()
        except Exception:
            pass

    # ── context-manager support ────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
