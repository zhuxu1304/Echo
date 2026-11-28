# echo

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

In **Immersive Mode**, take the history and select **Give diagnosis** after a patient reply. Submitting your working diagnosis ends the attempt and opens feedback. Returning to **Consultations** during the interview keeps the current attempt available to resume.

**Coaching Mode** shows live feedback, the score, and the case overview. The case overview and manual case/persona selection use the existing backend setting `DEV_MODE_ALLOWED=true` (the default). Set it to `false` on a shared server to disable those tools.

### Adding a case (admin)

With `DEV_MODE_ALLOWED=true`, **⚙ Settings → Admin → Add case…** opens an upload dialog.
Download the template (a built-in case with instructions), edit it, and upload the `.yaml`.
The server checks it against the case schema and the persona library and shows a summary.
**Add case** puts it in the case list and the random draw until the server restarts;
nothing is written to `backend/data/cases/`. To keep a case, copy the file there.

`patient.avatar` (`peter`, `sophie` or `angela`) is optional. Without it, the patient
gets a stock avatar from `patient.sex` and `patient.age`.

## Voice practice

Set `OPENAI_API_KEY` in `backend/.env` to enable voice, independently of `LLM_MODE`.
Start voice conversation, allow microphone access, then hold the microphone
button while speaking and release it to send (up to 60 seconds). The question is
transcribed, passed through the existing conversation engine, and the patient's
answer plays automatically. Use **Conversation** in the right-hand workspace
to read the transcript or type instead. Microphone access requires a supported browser
and localhost or HTTPS. This is turn-based, not a full-duplex realtime call.

Voice output reads the accepted reply using that turn's persona, trust and rapport.
The Realtime output transcript is compared with the stored reply before audio is
returned; a mismatch is rejected. Until the response has played completely, its
facts are not counted as heard and another question cannot be sent. If playback
is interrupted or fails, use **Listen again**, or open **Conversation** and
choose **Read patient response**. Reading it counts as full playback. Voice
requests use OpenAI separately from the text provider and incur additional costs;
they are not included in the existing text-model usage monitor. Audio is not saved
by this application. Configure `VOICE_TRANSCRIPTION_MODEL` and `VOICE_OUTPUT_MODEL`
to override the default OpenAI models.

The internal price table includes the default voice models' published standard
rates: the estimated per-minute transcription rate and separate Realtime text
and audio token rates. Adding these prices does not collect voice usage; check the
OpenAI usage dashboard for voice costs. Prices may change and account billing can
differ from list-price estimates.

### Animated patient

The consultation screen uses TalkingHead and a local GLB avatar selected by
case in `frontend/src/components/PatientAvatar.tsx`. Trust, rapport and persona
drive simple facial-expression rules; the listening state directs the patient's
gaze. HeadAudio analyzes the actual patient playback in the browser to estimate
visemes, including during transcript replay. This is approximate audio-driven
lip sync, with an English-trained model; it does not infer the student's tone.
WebGL and AudioWorklet support are needed for the full effect. Audio processing
stays in the browser and does not add another API call or database storage.

The bundled avatars are examples, not patient-specific likenesses. To replace
them, supply appropriately licensed GLBs with a Mixamo-compatible skeleton and
ARKit/Oculus viseme blend shapes, then update the case mapping. See
`frontend/public/avatars/NOTICE.md` for their sources and licensing caveats.
