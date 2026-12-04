# multi-agent-detective-game
An Interactive Detective Game Powered by LLM-Based Multi-Agent Systems

## Status

Backend skeleton with an LLM client
interface and a deterministic fake client is in place. Scenarios, agents,
mechanics and the React frontend are added step by step.

## Requirements

- Python 3.14
- Node 20.19 or newer (frontend)
- Git Bash on Windows (commands below are bash)

## Setup (backend)

```bash
python -m venv .venv
source .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp .env.example .env                 # defaults to LLM_PROVIDER=fake, no API key needed
```

## Run

```bash
cd backend
uvicorn app.main:app --reload --port 8000
# http://localhost:8000/api/health  and  http://localhost:8000/docs
```

## Frontend

```bash
cd frontend
npm install
```

Run the backend and the frontend in two terminals:

```bash
# terminal 1
cd backend
uvicorn app.main:app --reload --port 8000

# terminal 2
cd frontend
npm run dev
# http://localhost:5173  (/api requests are proxied to the backend on port 8000)
```

## Test

```bash
cd backend
python -m pytest
```

## Layout

```
backend/    FastAPI app (app/), tests (tests/)
frontend/   React app (Vite, Tailwind CSS, Zustand)
scenarios/  Scenario files in Markdown
data/logs/  Runtime JSONL conversation logs (git-ignored)
```

The real Anthropic API is called only from the backend and only when
`LLM_PROVIDER=anthropic`. Keep `ANTHROPIC_API_KEY` in `.env`; never commit it.
