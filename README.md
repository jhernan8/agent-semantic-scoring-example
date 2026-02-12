# Agent with Scoring

A Python toolkit for multi-turn conversations with an Azure AI Foundry agent, featuring automatic per-response quality evaluation. Every agent reply is scored in real time using Azure AI Evaluation built-in evaluators and a custom semantic scoring evaluator.

## Features

- **Multi-turn conversation management** — persistent conversation threads via the Azure AI Projects SDK
- **Per-response evaluation** — each agent response is scored on relevance, coherence, fluency, groundedness, and task adherence
- **Custom semantic scoring** — a Prompty-based evaluator that measures RAG faithfulness, produces evidence lineage, coverage analysis, and hallucination detection
- **CLI chat interface** — interactive terminal chat with live score display
- **Web app** — React + FastAPI frontend with a score panel (see `webapp/`)

## Project Structure

```
agent/                  # Core library
  config.py             # AgentConfig dataclass (env vars + defaults)
  client.py             # AIProjectClient / OpenAI client factories
  conversation.py       # AgentConversation — multi-turn session manager
  scoring.py            # ResponseScorer — runs all evaluators per turn
  semantic_evaluator.py # Custom Prompty-based RAG faithfulness evaluator
  prompts/
    semantic_scoring.prompty  # Prompt template for semantic scoring
chat_cli.py             # Interactive terminal chat with scoring
webapp/                 # React + FastAPI web app
```

## Prerequisites

- Python 3.11+
- Azure credentials configured (`az login` or set environment variables)
- An existing agent deployed in Azure AI Foundry with the following tools connected:
  - **Bing Grounding Search** — provides web search context for grounding evaluations
  - **File Search** — allows the agent to retrieve content from uploaded files

  These tools must be configured in the [Azure AI Foundry portal](https://ai.azure.com) UI under your agent's tool settings. The scoring evaluators (especially `groundedness` and `semantic_scoring`) rely on the context returned by these tools to assess response quality.

## Setup

### 1. Create and activate a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Important:** After installing the requirements, you must separately install the pre-release version of `azure-ai-projects`:
>
> ```bash
> pip install --pre azure-ai-projects
> ```
>
> This package is currently in preview and is not included in `requirements.txt` to avoid issues with standard dependency resolution.

### 3. Configure environment variables

| Variable                | Description                           | Default                                                                    |
| ----------------------- | ------------------------------------- | -------------------------------------------------------------------------- |
| `PROJECT_ENDPOINT`      | Azure AI Foundry project endpoint URL | _(built-in default)_                                                       |
| `AGENT_NAME`            | Name of the deployed agent            | `MyAgent`                                                                  |
| `MODEL_DEPLOYMENT_NAME` | Model deployment for evaluator judge  | `gpt-4.1`                                                                  |
| `EVALUATORS`            | Comma-separated evaluator names       | `relevance,coherence,fluency,groundedness,task_adherence,semantic_scoring` |

You can set these in a `.env` file (loaded via `python-dotenv`) or export them directly.

## Usage

### CLI Chat

```bash
python chat_cli.py
```

Options:

```
--agent NAME          Override agent name
--model NAME          Override model deployment name
--endpoint URL        Override project endpoint
--no-scoring          Disable per-response evaluation
--evaluators LIST     Comma-separated evaluator names (e.g. relevance,coherence)
```

Type your message and press Enter. Type `quit` or `exit` to end, or `history` to view past turns.

### Web App

See [webapp/README.md](webapp/README.md) for instructions on running the React + FastAPI frontend.

## Evaluators

| Evaluator          | Source              | Description                                                        |
| ------------------ | ------------------- | ------------------------------------------------------------------ |
| `relevance`        | Azure AI Evaluation | How relevant the response is to the query                          |
| `coherence`        | Azure AI Evaluation | Logical flow and consistency                                       |
| `fluency`          | Azure AI Evaluation | Language quality and readability                                   |
| `groundedness`     | Azure AI Evaluation | Whether claims are supported by context                            |
| `task_adherence`   | Azure AI Evaluation | How well the response follows instructions                         |
| `semantic_scoring` | Custom (Prompty)    | RAG faithfulness with evidence lineage and hallucination detection |
