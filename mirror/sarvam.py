"""Sarvam REST API: voice cloning, Saaras speech-to-text and Sarvam 105B chat.
The key is read from SARVAM_API_KEY on the server and is never printed, logged or sent to the browser."""
import base64
import logging
import os
import re
import time

API = "https://api.sarvam.ai"
RETRY = (429, 500, 502, 503, 504)
log = logging.getLogger("uvicorn.error")


class OutOfCredits(Exception):
    """HTTP 402."""


class ApiError(Exception):
    pass


def unwrap(j):
    """The voices API wraps results as {"status": "success", "data": {...}}; the others don't."""
    if isinstance(j, dict) and j.get("status") == "success" and isinstance(j.get("data"), dict):
        return j["data"]
    return j


class Sarvam:
    name, is_mock = "sarvam", False

    def __init__(self, chat_model="sarvam-105b-conversations", stt_model="saaras:v4"):
        import requests
        key = os.environ.get("SARVAM_API_KEY")
        if not key: raise RuntimeError("SARVAM_API_KEY is not set on the server")
        self.s = requests.Session()
        self.s.headers["api-subscription-key"] = key
        self.chat_model, self.stt_model = chat_model, stt_model

    def _req(self, method, path, tries=3, timeout=30, **kw):
        r = None
        for k in range(tries):
            try:
                r = self.s.request(method, API + path, timeout=timeout, **kw)
            except OSError as e:
                if k == tries - 1: raise ApiError(f"{path}: network error {type(e).__name__}") from None
                log.warning("sarvam %s: %s, attempt %d", path, type(e).__name__, k + 1)
                time.sleep(2 ** k); continue
            if r.status_code in (200, 201): return unwrap(r.json() if r.content else {})
            if r.status_code == 402: raise OutOfCredits(f"{path}: out of credits")
            if r.status_code not in RETRY: raise ApiError(f"{path} -> {r.status_code}: {r.text[:300]}")
            log.warning("sarvam %s: HTTP %d, attempt %d", path, r.status_code, k + 1)
            if k == tries - 1: break
            wait = r.headers.get("Retry-After")
            time.sleep(min(10.0, float(wait)) if wait and wait.replace(".", "", 1).isdigit() else 2 ** k)
        raise ApiError(f"{path} still failing: {r.status_code if r is not None else 'no response'}")

    # ---- voice cloning
    def create_voice(self, wav, name, language):
        j = self._req("POST", "/voices/create", files={"file": ("voice.wav", wav, "audio/wav")},
                      data=dict(name=name, language=language))
        return j.get("voice_id") or j.get("id")

    def delete_voice(self, voice_id):
        self._req("DELETE", f"/voices/delete/{voice_id}")

    def speak(self, voice_id, text, language):
        """Text in the cloned voice. Returns WAV bytes."""
        j = self._req("POST", "/voices/clone", files={"voice_id": (None, voice_id), "text": (None, text),
                                                      "language_code": (None, language),
                                                      "output_audio_codec": (None, "wav")})
        return base64.b64decode(j.get("audio_b64") or j.get("audio"))

    # ---- speech-to-text
    def transcribe(self, wav, language, mode="transcribe"):
        # mode "codemix" keeps English words in Latin script (Hinglish); "transcribe" writes all in Devanagari
        j = self._req("POST", "/speech-to-text", files={"file": ("turn.wav", wav, "audio/wav")},
                      data=dict(model=self.stt_model, mode=mode, language_code=language))
        return j["transcript"]

    # ---- chat
    def chat(self, messages, max_tokens=600, temperature=0.7):
        j = self._req("POST", "/v2/chat/completions", json=dict(model=self.chat_model, messages=messages,
                                                               max_tokens=max_tokens, temperature=temperature))
        return clean_reply(j["choices"][0]["message"]["content"] or "")


def clean_reply(t):
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    return t.replace("<think>", "").replace("</think>", "").strip()
