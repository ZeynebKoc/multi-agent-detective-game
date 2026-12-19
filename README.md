# Alice Quill: Gece Postası

A detective game in Turkish where every suspect is a separate LLM agent.

November 1894. A watchmaker is found dead in a locked compartment on the night mail from London to Edinburgh. You question three passengers and the conductor in your own words, compare what they tell you and name the killer before the time runs out.

[![Interrogation screen](docs/screenshots/interrogation.jpg)](docs/gameplay.mp4)

[Watch a full playthrough](docs/gameplay.mp4) (2:48, no sound, shows the solution)

| Start screen | Case file |
| --- | --- |
| ![Start screen](docs/screenshots/start.jpg) | ![Case file](docs/screenshots/case-file.jpg) |

![Hints](docs/screenshots/hint.jpg)

<details>
<summary>Accusation and result screens (spoilers)</summary>

![Wrong accusation](docs/screenshots/wrong-accusation.jpg)

![Result screen](docs/screenshots/result.jpg)

</details>

## How it works

- Each character is an agent with its own system prompt and conversation history. It gets only its own part of the scenario and never talks to the other agents.
- The killer lies. You find the contradictions by comparing statements from different characters.
- The backend counts how often you press a character on the same topic and changes that character's instructions as their stress rises.
- Code decides whether an accusation is correct. The Game Master agent only writes the feedback.
- You have 10 minutes and three hints. A wrong accusation costs two minutes, and the second one ends the game.

## Requirements

- Python 3.14
- Node 20.19 or newer
- An Anthropic API key, only for playing against the real model

## Setup

Commands are for Git Bash on Windows.

```bash
python -m venv .venv
source .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp .env.example .env

cd frontend
npm install
```

## Running

Start the backend and the frontend in two terminals:

```bash
# terminal 1
source .venv/Scripts/activate
cd backend
uvicorn app.main:app --reload --port 8000
```

```bash
# terminal 2
cd frontend
npm run dev
```

Open http://localhost:5173. API docs are at http://localhost:8000/docs.

With the default `LLM_PROVIDER=fake` no API calls are made and the characters return a placeholder reply. To play against Claude, set the following in `.env` and restart the backend:

```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-key
ANTHROPIC_MODEL=claude-sonnet-5-5
```

The key is read only by the backend. Time limit, penalty and the number of allowed wrong accusations can also be changed in `.env`.

## Tests

```bash
cd backend
python -m pytest
```

The tests use the fake client, so they need no key or network access. For the frontend:

```bash
cd frontend
npm run lint
npm run build
```

## Project layout

```
backend/app/agents/    character agents, Game Master, prompts, stress
backend/app/api/       HTTP endpoints
backend/app/game/      sessions, game rules, conversation log
backend/app/llm/       Claude client and fake client
backend/app/scenario/  scenario parser
backend/scripts/       question sets for evaluating the agents
backend/tests/         pytest suite
frontend/              React app (TypeScript, Vite, Tailwind CSS, Zustand)
scenarios/             scenario files in Markdown
data/logs/             JSONL conversation logs (git-ignored)
```
