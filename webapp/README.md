# Agent Chat Web App

A React + Python web application for chatting with an Azure AI Foundry agent with live per-response quality scoring.

## Architecture

```
┌─────────────────────┐     ┌──────────────────────────────┐
│   React Frontend    │────▶│   FastAPI Backend (:8000)     │
│   (:3000)           │◀────│                              │
│                     │     │  POST /api/chat              │
│  Chat Window        │     │    → sends message to agent  │
│  Score Panel        │     │    → returns response + ID   │
│  (polls /api/score) │     │    → kicks off scoring       │
│                     │     │      in background thread    │
│                     │     │                              │
│                     │     │  GET /api/score/{cid}/{tid}  │
│                     │     │    → returns scoring status  │
│                     │     │                              │
│                     │     │  POST /api/reset             │
└─────────────────────┘     └──────────┬───────────────────┘
                                       │
                                       ▼
                            ┌─────────────────────┐
                            │  agent/ package      │
                            │  AgentConversation   │
                            │  ResponseScorer      │
                            └─────────┬───────────┘
                                      │
                                      ▼
                            ┌─────────────────────┐
                            │  conversations.json  │
                            │  (file-based store)  │
                            └─────────────────────┘
```

## Prerequisites

- Python 3.11+
- Node.js 18+
- Azure credentials configured (`az login` or env vars)
- Environment variable `PROJECT_ENDPOINT` set (or default used from config)

## Quick Start

### 1. Backend

```bash
cd webapp/backend
pip install -r requirements.txt
pip install --pre azure-ai-projects
uvicorn app:app --reload --port 8000
```

### 2. Frontend

```bash
cd webapp/frontend
npm install
npm start
```

The React app runs on http://localhost:3000 and proxies API calls to :8000.

## API Endpoints

| Method | Endpoint                 | Description                          |
| ------ | ------------------------ | ------------------------------------ |
| `POST` | `/api/chat`              | Send message, get response + turn_id |
| `GET`  | `/api/score/{cid}/{tid}` | Poll for scoring results             |
| `GET`  | `/api/history/{cid}`     | Full conversation history            |
| `POST` | `/api/reset`             | Reset conversation                   |
| `GET`  | `/api/health`            | Health check                         |

## How Scoring Works

1. When you send a message, the backend immediately returns the agent's response
2. In the background, it runs Azure AI Evaluation evaluators (relevance, coherence, fluency, groundedness, task adherence)
3. The frontend polls every 2 seconds until scoring is complete
4. Score cards appear in the right panel with expandable reasoning
