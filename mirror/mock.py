"""A fake Sarvam for tests and offline UI work. Everything it returns is labelled MOCK
by the API and must never be shown as a real result."""
import io
import json
import math
import struct
import wave


def tone_wav(seconds=1.0, sr=16000, f=220.0):
    n = int(seconds * sr)
    frames = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * f * i / sr))) for i in range(n))
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(frames)
    return b.getvalue()


class MockSarvam:
    name, is_mock = "mock", True

    def __init__(self):
        self.calls, self.voices = [], set()

    def create_voice(self, wav, name, language):
        self.calls.append("create"); vid = f"mock-voice-{len(self.voices) + 1}"; self.voices.add(vid); return vid

    def delete_voice(self, voice_id):
        self.calls.append("delete"); self.voices.discard(voice_id)

    def speak(self, voice_id, text, language):
        self.calls.append("speak")
        if voice_id not in self.voices: raise RuntimeError("unknown voice")
        return tone_wav(min(10.0, 0.06 * len(text)))

    def transcribe(self, wav, language, mode="transcribe"):
        self.calls.append("stt"); return "MOCK: यह mock transcript है, असली नहीं।"

    def chat(self, messages, max_tokens=600, temperature=0.7, judge=False, as_json=False):
        self.calls.append("chat")
        if "said it again" in messages[0]["content"]:
            return json.dumps(dict(before=4, after=6, feedback="MOCK feedback."))
        if messages[0]["content"].startswith("Write the two sides"):
            return json.dumps({"for": "MOCK yes.", "against": "MOCK no."})
        if messages[-1]["content"].startswith("My line: "): return "MOCK better line."
        if "debate coach" in messages[0]["content"]:
            return json.dumps(dict(scores=dict(clarity=5, evidence=5, rebuttal=5, logic=5), winner="draw",
                                   verdict="MOCK verdict.", moments=[dict(turn=1, quote="यह mock transcript है", tag="unclear", why="MOCK reason.")],
                                   practise=["MOCK tip 1", "MOCK tip 2", "MOCK tip 3"]), ensure_ascii=False)
        return "MOCK: यह mock जवाब है। Real Sarvam से नहीं आया।"
