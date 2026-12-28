# testpilot-ai

Multi-agent AI tool that analyzes Python functions, generates pytest tests, runs them, checks for security issues and reviews test quality. It uses a local model through Ollama, so your code stays on your computer.

## Setup

You need Python 3.12 and [Ollama](https://ollama.com).

```bash
ollama pull llama3.2:3b      # and `ollama serve`, if Ollama is not running
cd backend
python3.12 -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app
```

Open http://localhost:8000. To use another installed model, set `OLLAMA_MODEL`, for example `OLLAMA_MODEL=llama3.1:8b uvicorn main:app`.

Run the project's own tests from `backend` with `python -m pytest tests`. They do not need Ollama.

## How it works

```
planner ──┐
analysis ─┼─> test generator ─> run tests ─> reviewer
security ─┘
```

Five AI agents do the thinking. The test generator must answer in a JSON format built from your functions' real names and parameters. Ordinary code builds and runs the tests, so pass and fail results are facts, not AI guesses.

| Endpoint | Purpose |
|---|---|
| `GET /` | Web page |
| `GET /health` | Health check |
| `POST /analyze` `{"code": "..."}` | Full report as JSON |
| `POST /generate-tests` `{"code": "..."}` | Passing tests as a `.py` file |

## Limits

- Only top-level, non-async Python functions are tested. Classes and web APIs are not.
- A failed test means either a bug in the code or a wrong guess by the AI. Check it yourself. A passing test only confirms what the code does now.
- **Do not host this publicly.** It runs the submitted code. On macOS that code runs in a sandbox without network, home folder access or outside writes. On Windows and Linux it has only a timeout, so use it only with code you trust.
