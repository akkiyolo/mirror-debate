# Mirror Debate

Practise debating against an AI opponent that speaks in **your own cloned voice**.
Built for the Sarvam Year-End Hackathon (track: Learn a New Skill).

Pipeline: your 5-15 s WAV sample -> Sarvam voice cloning -> each turn: Saaras (speech-to-text)
-> Sarvam 105B (the opponent's argument) -> your cloned voice speaks it. After the debate,
Sarvam 105B acts as a coach and scores your arguments.

Status: works end to end in mock mode; the real cloned-voice run is being tested. Desktop browser only.

## Run it

Needs Python 3.10+ and Node 20.

```
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
echo SARVAM_API_KEY=your-key > .env
python -m uvicorn mirror.server:app --port 8010
```

Open http://127.0.0.1:8010. To try it without a key or credits, set `MIRROR_MOCK=1`
(nothing is sent to Sarvam; every transcript, reply and score is fake and labelled MOCK).

Spending caps: `MIRROR_DEBATE_CAP_INR` (default 20 per debate). Tests: `python -m pytest`.

Rules the app keeps: it clones only a voice the user confirms is their own, the API key stays
on the server, every debate has a spending cap, and anything from the mock is labelled MOCK.
