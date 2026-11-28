# Echo — a virtual patient for history-taking practice

Echo lets medical students practise taking a patient history in English. The patient has a personality, reacts to *how* you ask, and only opens up once you have earned its trust. Built at HackaTUM for the Avelios VIP challenge.

![Echo cover](docs/cover/echo-cover.png)

## Highlights

- **A different patient every time.** Each consultation randomly combines one of 3 guideline-based cases (stable angina, migraine, new type 2 diabetes) with one of 5 personalities (downplaying, anxious, suspicious, embarrassed, impatient).
- **Trust decides what you hear.** Trust and rapport (0–100) change with your communication. Sensitive facts stay hidden until trust is high enough; rush and the patient becomes guarded.
- **The patient stays honest.** The LLM only sees the facts it is allowed to reveal this turn, and a verifier rejects replies that leak, contradict or invent facts.
- **Talk out loud.** Hold the mic to ask; an animated 3D patient answers with its own voice, lip sync and facial expressions.
- **Feedback that teaches.** Submit a working diagnosis to get a debrief: what you found, what you missed, how you communicated. Fork a conversation at an earlier turn and compare the two branches side by side.

![Trust and personality](docs/gif_and_pic/01-patient-personality-and-trust.gif)

## How it works

Each student question goes through one pipeline:

```
question → ① classify (LLM)       what was asked, communication signals
         → ② update trust (Python) signals × personality weights
         → ③ disclosure (Python)   which case facts may be revealed now
         → ④ generate (LLM)        in-character reply using only those facts
         → ⑤ verify (LLM + code)   no leak / contradiction / invention, else regenerate
```

Facts are tiered L0–L3: broad questions unlock general facts, specific questions unlock details, and L3 facts also need enough trust. The reply generator never sees the full case; only the verifier does. Details: [docs/design.md](docs/design.md) (Chinese).

**Stack:** FastAPI + SQLite (backend), React + TypeScript + Vite (frontend), TalkingHead avatars, OpenAI for text, speech-to-text and Realtime audio.

## Quick start

```bash
cp backend/.env.example backend/.env
```

Add `OPENAI_API_KEY` (or `DEEPSEEK_API_KEY`) to `backend/.env`. With no key, Echo runs in offline mock mode.

```bash
cd backend && uv sync && uv run uvicorn app.main:create_app --factory --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. To check that your key works, run `uv run python -m app.check_llm` in `backend/`.

## Using it

- **Immersive Mode:** take the history, then click **Give diagnosis** to end the attempt and see feedback.
- **Coaching Mode:** live feedback, score and case overview while you practise.
- **Voice:** needs `OPENAI_API_KEY`, microphone access and localhost or HTTPS. Turn-based: hold to speak (up to 60 s), release to send.
- **Developer tools** (⚙ Settings, enabled by `DEV_MODE_ALLOWED=true`): god view, manual case/persona choice, and **Admin → Add case…** to upload a new case YAML (kept in memory until restart; copy it to `backend/data/cases/` to keep it).

## Configuration

| Variable | Purpose |
|---|---|
| `LLM_MODE` | `openai`, `deepseek` or `mock`. Unset = picked automatically from the available key |
| `MODEL_CLASSIFIER` / `MODEL_GENERATOR` / `MODEL_VERIFIER` | OpenAI model per pipeline step (`DEEPSEEK_MODEL*` for DeepSeek) |
| `VOICE_TRANSCRIPTION_MODEL` / `VOICE_OUTPUT_MODEL` | Voice models (always OpenAI) |
| `DEV_MODE_ALLOWED` | Set to `false` on a shared server to hide developer tools |

Voice calls are billed separately and are not shown in the in-app usage monitor. Audio is not stored.

## Project layout

```
backend/app/engine/     turn pipeline, disclosure rules, trust/rapport
backend/app/llm/        OpenAI / DeepSeek / mock components and prompts
backend/app/analysis/   scoring, coverage, debrief, branch comparison
backend/data/           cases (YAML) and personas
frontend/src/           React UI, avatar, voice, feedback
```

## Tests

```bash
cd backend && uv run pytest --cov=app
```

```bash
cd frontend && npm run typecheck
```

## Notes

The cases are fictional, assembled from clinical guidelines, and not yet reviewed by a medical expert. The bundled avatars are generic examples; see [frontend/public/avatars/NOTICE.md](frontend/public/avatars/NOTICE.md) for their licensing.
