## Inspiration

Taking a history is one of the first skills a doctor learns, and one of the hardest to practise. Textbook cases answer every question honestly. Real patients don't: some are anxious, some play things down, and some only open up once they trust you. Practising with trained actors costs a lot and slots are few, and practising in English adds a language barrier for many students. We wanted a patient you can talk to at any hour, as often as you like, who reacts to *how* you ask as well as *what* you ask.

## What it does

Echo is a virtual patient for practising history-taking in English.

- **Each consultation is different:** the case and the patient's personality are drawn at random.
- **The patient reacts to you:** trust and rapport go up or down with your communication. Earn trust and the patient tells you more.
- **You can talk to it out loud:** hold the mic to ask, and an animated 3D patient answers with lip-synced audio and facial expressions.
- **You get feedback at the end:** submit a working diagnosis and a debrief shows what you found, what you missed and how you communicated. Coaching Mode gives live feedback while you learn.

## How we built it

- **Frontend:** React and TypeScript, with TalkingHead avatars. Lip sync is driven in the browser from the patient's actual audio.
- **Backend:** FastAPI. Each turn goes through a three-step LLM pipeline: a classifier works out what you asked, a generator writes the reply in character, and a verifier checks it against the case facts.
- **Voice:** OpenAI speech-to-text and Realtime audio.

## Challenges we ran into

- **Keeping the patient honest.** An LLM likes to be helpful and will happily invent symptoms or give everything away at once. We had to make the patient hold back what it should and never contradict its case. The voice output is also checked against the approved text reply before it plays.
- **Latency.** A voice conversation feels broken if you wait too long for the reply, so we generate the audio in parallel to keep turns short.

## Accomplishments that we're proud of

The patient feels like a person, not a chatbot. If you rush, it gets guarded. If you're empathetic, it opens up. And you get all of that through a face and a voice, not just a text box.

## What we learned

What makes a virtual patient good isn't how much it knows. It's how *realistically* it decides what to share.

## What's next for Echo

More cases and specialties, scoring that maps to real OSCE rubrics, and multilingual consultations.
