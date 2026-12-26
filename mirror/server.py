"""Mirror Debate API.

Privacy: the uploaded voice sample is sent to Sarvam to create the voice and is not kept on disk.
The opponent's replies (in the user's cloned voice) are stored per debate so the coach can replay them;
deleting the voice removes it at Sarvam.
"""
import os
import re
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import debate as D
from .audio import BadAudio, check_turn, check_voice, split_wav, wav_info
from .store import Store


def load_dotenv(path=".env"):
    p = Path(path)
    if not p.exists(): return
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_dotenv()
DATA = Path(os.environ.get("MIRROR_DATA", "data"))
AUDIO = DATA / "audio"
st = Store(str(DATA / "mirror.sqlite"))
_api = None


def api():
    """The Sarvam client, or the mock when MIRROR_MOCK=1 (tests, offline UI work)."""
    global _api
    if _api is None:
        if os.environ.get("MIRROR_MOCK") == "1":
            from .mock import MockSarvam; _api = MockSarvam()
        else:
            from .sarvam import Sarvam; _api = Sarvam()
    return _api


def set_api(x):
    global _api
    _api = x


app = FastAPI(title="Mirror Debate")
ID = re.compile(r"^[0-9a-f]{12}$")


def need(x, what):
    if not x: raise HTTPException(404, f"no such {what}")
    return x


def guard(did, extra_inr):
    """Refuse a paid step that would pass the per-debate or the total cap."""
    if api().is_mock: return
    if st.spent(did) + extra_inr > D.DEBATE_CAP_INR:
        raise HTTPException(403, f"This debate reached its spending cap (₹{D.DEBATE_CAP_INR:.0f}).")
    if st.spent() + extra_inr > D.TOTAL_CAP_INR:
        raise HTTPException(403, f"The app reached its total spending cap (₹{D.TOTAL_CAP_INR:.0f}).")


def errors(fn):
    from .sarvam import ApiError, OutOfCredits
    try:
        return fn()
    except OutOfCredits:
        raise HTTPException(402, "Sarvam credits are used up.")
    except ApiError as e:
        raise HTTPException(502, f"Sarvam error: {str(e)[:200]}")


@app.get("/api/health")
def health():
    return dict(ok=True, mock=os.environ.get("MIRROR_MOCK") == "1")


# ------------------------------------------------------------------ voice
@app.post("/api/voice")
async def create_voice(file: UploadFile = File(...), consent: bool = Form(False),
                       language: str = Form("hinglish"), name: str = Form("my voice")):
    if not consent: raise HTTPException(400, "Please confirm this is your own voice and you agree to it being cloned.")
    if language not in D.LANGS: raise HTTPException(400, "language must be hinglish, hindi or english")
    data = await file.read(2 * 1024 * 1024 + 1)          # one byte past the limit is enough to refuse
    try:
        info = check_voice(data)
    except BadAudio as e:
        raise HTTPException(400, str(e))
    guard(None, 0)
    sid = errors(lambda: api().create_voice(data, name[:40] or "my voice", D.LANGS[language]))
    if not sid: raise HTTPException(502, "Sarvam did not return a voice id")
    vid = st.add_voice(sid, name[:40], language, info["seconds"], api().is_mock)
    return dict(id=vid, seconds=info["seconds"], is_mock=api().is_mock)


@app.delete("/api/voice/{vid}")
def delete_voice(vid: str):
    v = need(st.voice(vid), "voice")
    if v["sarvam_id"]: errors(lambda: api().delete_voice(v["sarvam_id"]))
    st.mark_deleted(vid)
    return dict(deleted=True)


@app.get("/api/voice/{vid}")
def get_voice(vid: str):
    v = need(st.voice(vid), "voice")
    return dict(id=v["id"], name=v["name"], language=v["language"], seconds=v["seconds"],
                deleted=bool(v["deleted"]), is_mock=bool(v["is_mock"]))


# ------------------------------------------------------------------ debate
class NewDebate(BaseModel):
    voice_id: str
    topic: str
    side: str = "for"
    language: str = "hinglish"
    rounds: int = 3
    difficulty: str = "sharp"


@app.post("/api/debates")
def new_debate(q: NewDebate):
    v = need(st.voice(q.voice_id), "voice")
    if v["deleted"]: raise HTTPException(400, "That voice was deleted. Create a new one.")
    topic = q.topic.strip()
    if not 3 <= len(topic) <= 200: raise HTTPException(400, "Topic must be 3-200 characters.")
    if q.side not in ("for", "against") or q.language not in D.LANGS or q.difficulty not in D.STYLE \
            or q.rounds not in (3, 5, 7):
        raise HTTPException(400, "bad side, language, difficulty or rounds")
    did = st.add_debate(q.voice_id, topic, q.side, q.language, q.rounds, q.difficulty, api().is_mock)
    return state(did)


def state(did):
    d = need(st.debate(did), "debate")
    turns = st.turns(did)
    user_turns = sum(t["who"] == "user" for t in turns)
    spoken = [t for t in turns if t["who"] == "user" and t["seconds"]]
    secs = sum(t["seconds"] for t in spoken)
    wpm = round(sum(len(t["text"].split()) for t in spoken) / secs * 60) if secs >= 5 else None
    return dict(id=did, topic=d["topic"], side=d["side"], language=d["language"], rounds=d["rounds"],
                difficulty=d["difficulty"], status=d["status"], is_mock=bool(d["is_mock"]),
                round=user_turns, coach=d["coach"], spent_inr=round(st.spent(did), 2),
                pace_wpm=wpm,              # measured: your words / your recorded seconds
                turns=[dict(id=t["id"], n=t["n"], who=t["who"], text=t["text"], seconds=t["seconds"],
                            audio=f"/api/debates/{did}/audio/{t['id']}.wav" if t["audio_file"] else None)
                       for t in turns])


@app.get("/api/debates/{did}")
def get_debate(did: str):
    return state(did)


@app.get("/api/debates")
def list_debates():
    return st.debates()


def opponent_reply(did, d):
    """Sarvam 105B writes the reply; the user's cloned voice speaks it."""
    v = st.voice(d["voice_id"])
    if not v or not v["sarvam_id"]: raise HTTPException(400, "The voice for this debate was deleted.")
    turns = st.turns(did)
    msgs = D.opponent_messages(d, turns)
    guard(did, D.REPLY_CHARS / 1000 * D.INR_PER_1000_CLONE_CHARS + 0.05)
    text = D.trim(errors(lambda: api().chat(msgs)))
    if not text: raise HTTPException(502, "The opponent had nothing to say. Try again.")
    st.log_call(did, "chat", len(text), D.chat_cost(msgs, text), api().is_mock)
    wav = errors(lambda: api().speak(v["sarvam_id"], text, D.LANGS[d["language"]]))
    st.log_call(did, "clone", len(text), len(text) / 1000 * D.INR_PER_1000_CLONE_CHARS, api().is_mock)
    n = len(turns) + 1
    f = AUDIO / did / f"{n}.wav"; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(wav)
    secs = wav_info(wav)["seconds"] if wav[:4] == b"RIFF" else None
    st.add_turn(did, n, "opponent", text, str(f), secs)


def after_user_turn(did, d, text, seconds=None):
    if d["status"] != "live": raise HTTPException(400, "This debate is over.")
    turns = st.turns(did)
    st.add_turn(did, len(turns) + 1, "user", text, None, seconds)
    if sum(t["who"] == "user" for t in st.turns(did)) >= d["rounds"]:
        opponent_reply(did, d)            # the opponent gets the last word, then it ends
        st.set_debate(did, status="done")
    else:
        opponent_reply(did, d)
    return state(did)


@app.post("/api/debates/{did}/turn")
async def voice_turn(did: str, file: UploadFile = File(...)):
    d = need(st.debate(did), "debate")
    if d["status"] != "live": raise HTTPException(400, "This debate is over.")
    data = await file.read(8 * 1024 * 1024)
    try:
        info = check_turn(data)
    except BadAudio as e:
        raise HTTPException(400, str(e))
    guard(did, info["seconds"] / 60 * D.INR_PER_STT_MIN + D.REPLY_CHARS / 1000 * D.INR_PER_1000_CLONE_CHARS)
    lang = D.LANGS[d["language"]]
    mode = "codemix" if d["language"] == "hinglish" else "transcribe"
    text = " ".join(errors(lambda: api().transcribe(piece, lang, mode)).strip() for piece in split_wav(data)).strip()
    st.log_call(did, "stt", info["seconds"], info["seconds"] / 60 * D.INR_PER_STT_MIN, api().is_mock)
    if not text: raise HTTPException(400, "We could not hear any words. Try again, closer to the mic.")
    return after_user_turn(did, d, text, info["seconds"])


class TextTurn(BaseModel):
    text: str


@app.post("/api/debates/{did}/text-turn")
def text_turn(did: str, q: TextTurn):
    """Typed turn: for when the mic is not available."""
    d = need(st.debate(did), "debate")
    t = q.text.strip()
    if not 2 <= len(t) <= 1000: raise HTTPException(400, "Say something (up to 1000 characters).")
    return after_user_turn(did, d, t)


@app.post("/api/debates/{did}/end")
def end(did: str):
    need(st.debate(did), "debate"); st.set_debate(did, status="done"); return state(did)


@app.post("/api/debates/{did}/coach")
def coach(did: str):
    d = need(st.debate(did), "debate")
    if d["coach"]: return state(did)
    turns = st.turns(did)
    if not any(t["who"] == "user" for t in turns): raise HTTPException(400, "Say at least one thing first.")
    msgs = D.coach_messages(d, turns)
    guard(did, 0.05)
    raw = errors(lambda: api().chat(msgs, max_tokens=1500, temperature=0.2))
    st.log_call(did, "chat", len(raw), D.chat_cost(msgs, raw), api().is_mock)
    try:
        c = D.parse_coach(raw)
    except (ValueError, TypeError):
        raise HTTPException(502, "The coach's answer could not be read. Try again.")
    c["judged_by"] = "Sarvam 105B (AI judge)" if not api().is_mock else "MOCK"
    st.set_debate(did, coach=c, status="done")
    return state(did)


@app.get("/api/debates/{did}/audio/{tid}.wav")
def audio(did: str, tid: int):
    t = next((x for x in st.turns(did) if x["id"] == tid and x["audio_file"]), None)
    if not t or not Path(t["audio_file"]).exists(): raise HTTPException(404, "no audio")
    return FileResponse(t["audio_file"], media_type="audio/wav")


# ------------------------------------------------------------------ the built UI
WEB = Path(__file__).resolve().parent.parent / "web" / "dist"
if WEB.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = WEB / path
        return FileResponse(f if path and f.is_file() and WEB in f.resolve().parents else WEB / "index.html")
