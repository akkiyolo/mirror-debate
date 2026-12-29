# Mirror Debate

**Practise debating against yourself.** Just start talking: it learns your voice
during your first point. An AI takes the other side of any
motion and argues back **in your own cloned voice**, in Hindi, Hinglish, English,
Bengali, Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Punjabi or Odia. Then a coach shows you
your weak lines, lets you *hear yourself* say them better, and scores you when you say them again.

Built for the Sarvam Year-End Hackathon. Track: **Learn a New Skill**.

## How you learn

1. **Debate.** 3, 5 or 7 rounds. Your voice is cloned while you make your first point, so there is
   nothing to upload (you still can). After that you can speak or type. The opponent answers your last point first.
2. **Coach.** Scores for clarity, evidence, rebuttal and logic, with exact quotes from what you said.
3. **Hear it better.** Each weak line is rewritten for your side and played in your own voice.
4. **Say it again.** Record a new version and see the score before and after.
5. **Next debate.** The opponent presses on the skill you scored lowest in.

## What runs it: all Sarvam

| Step | Sarvam product |
|---|---|
| Your speech to text (12 language choices, with code-mixed Hinglish) | Saaras `saaras:v4` |
| The opponent, the rewritten lines, the drill score | `sarvam-105b-conversations` |
| The scorecard | `sarvam-105b` (slower; its scores repeated between runs when we compared the two) |
| Your voice | Voice cloning, `/voices/create` and `/voices/clone` |

## Run it

Needs Python 3.10+, Node 20 and a Sarvam API key. Desktop browser.

```
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
```

Create a file `.env` with one line, `SARVAM_API_KEY=your-key`, then:

```
python -m uvicorn mirror.server:app --port 8010
```

Open http://127.0.0.1:8010. With `MIRROR_MOCK=1` nothing is sent to Sarvam, and every transcript, reply and
score is fake and labelled MOCK. Tests: `pip install pytest httpx`, then `python -m pytest`.

### Put it online

**Vercel:** import this repository and set two secrets, `SARVAM_API_KEY` and `DATABASE_URL` (any Postgres address
that is reachable from outside). `vercel.json` does the rest: the page comes from the CDN and `/api` runs as one Python function in
Oregon. Change `regions` if your database is elsewhere.

**Any Docker host:** use the `Dockerfile` with the same two secrets. Browsers allow the microphone only over HTTPS.

With `DATABASE_URL`, accounts, debates and clips live in Postgres. Without it everything goes to one SQLite file in `data/`.

## Voice, privacy and cost

- It clones a voice only after you confirm it is your own. The sample goes to Sarvam and is not saved here.
- Everyone logs in with a username and password. Voices, debates and clips are visible only to the account that
  made them. Passwords are stored as salted scrypt hashes; there is no password reset.
- **Delete my voice** removes the clone at Sarvam and every clip spoken in it.
- The API key stays on the server. Estimated spending is capped per debate (₹20), per account (₹40)
  and for the whole app (₹300): `MIRROR_DEBATE_CAP_INR`, `MIRROR_SESSION_CAP_INR`, `MIRROR_TOTAL_CAP_INR`.

## Limits

Scores are one AI's opinion, useful for practice and not a measurement. Speech recognition can mishear a name
or a word, and the coach only sees what was transcribed.

## Credits

The face is drawn by our own code from MediaPipe's canonical face model (Google, Apache License 2.0, copy in
`web/src/faceMesh.LICENSE.txt`), a generic face and not a real person. Font: Anek Devanagari (SIL Open Font License).
