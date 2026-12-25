# Mirror Debate

Practise debating against an AI opponent that speaks in **your own cloned voice**.
Built for the Sarvam Year-End Hackathon (track: Learn a New Skill).

Pipeline: your 5-15 s WAV sample -> Sarvam voice cloning -> each turn: Saaras (speech-to-text)
-> Sarvam 105B (the opponent's argument) -> your cloned voice speaks it. After the debate,
Sarvam 105B acts as a coach and scores your arguments.

Status: backend in progress. Setup steps and a demo link come with the first release.

Rules the app keeps: it clones only a voice the user confirms is their own, the API key stays
on the server, every debate has a spending cap, and anything from the mock is labelled MOCK.
