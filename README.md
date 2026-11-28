# MoodPatient

A virtual interview patient for practising English history-taking (HackaTUM · Avelios VIP challenge). Text version v1:

- 3 cases × 5 personalities, drawn at random for each consultation
- trust and rapport that change with how you communicate
- a score card shown when you finish
- a developer mode with a god view (top right, ⚙ Settings)

Design decisions are in [docs/design.md](docs/design.md) (in Chinese). Cases live in [backend/data/cases/](backend/data/cases/) and personas in [backend/data/personas.yaml](backend/data/personas.yaml).

## Run

```bash
cp backend/.env.example backend/.env   # add DEEPSEEK_API_KEY or OPENAI_API_KEY; with neither, offline mock mode is used
```

```bash
cd backend && uv run python -m app.check_llm   # checks the key and available models, then runs one "Do you smoke?" turn
```

```bash
cd backend && uv sync && uv run uvicorn app.main:create_app --factory --port 8000  # http://localhost:8000
```

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## Test

```bash
cd backend && uv run pytest --cov=app
```

```bash
cd frontend && npm run typecheck
```

## Modes

- `LLM_MODE=openai`: classifier, generator and verifier call OpenAI with strict `json_schema` output. Set the models with `MODEL_*`.
- `LLM_MODE=deepseek`: temporary test provider. Uses DeepSeek's OpenAI-compatible API with `json_object` output: the schema goes into the prompt and the program validates the result. Set the models with `DEEPSEEK_MODEL*`.
- `LLM_MODE=mock`: keyword classification and template replies, with no API cost. Used for tests and as a demo fallback.

To switch from DeepSeek to OpenAI, set `OPENAI_API_KEY` in `backend/.env`, change `LLM_MODE` to `openai`, and restart the backend.

Developer mode needs the backend setting `DEV_MODE_ALLOWED=true` (the default). Set it to `false` on a shared server to disable the god view and manual case/persona selection.
