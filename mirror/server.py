"""Mirror Debate API.

Privacy: the uploaded voice sample is sent to Sarvam to create the voice and is not kept on disk.
Clips spoken in the cloned voice are stored per debate so they can be replayed; deleting the voice
removes it at Sarvam and deletes those clips here. Each browser gets a random session cookie, and
voices, debates and clips are visible only to the session that made them.
"""
import os
import re
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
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


PUBLIC = os.environ.get("MIRROR_PUBLIC") == "1"        # set on a deployed server
MAX_VOICES = 3                                         # live voices per session
_busy, _busy_lock = set(), threading.Lock()


def session(request: Request, response: Response):
    sid = request.cookies.get("mirror_sid", "")
    if not re.fullmatch(r"[0-9a-f]{32}", sid):
        sid = secrets.token_hex(16)
        response.set_cookie("mirror_sid", sid, max_age=30 * 86400, httponly=True, samesite="lax", secure=PUBLIC)
    return sid


def is_mine(row, sid):
    # rows without an owner were made on this machine before sessions existed; never shown on a public server
    return row["owner"] == sid or (row["owner"] is None and not PUBLIC)


def need(x, what, sid):
    if not x or not is_mine(x, sid): raise HTTPException(404, f"no such {what}")
    return x


class one_at_a_time:
    """A second click while a paid step is running is refused instead of paid for twice."""
    def __init__(self, key): self.key = key

    def __enter__(self):
        with _busy_lock:
            if self.key in _busy: raise HTTPException(409, "Still working on your last request.")
            _busy.add(self.key)

    def __exit__(self, *a):
        with _busy_lock: _busy.discard(self.key)


def guard(did, extra_inr, sid):
    """Refuse a paid step that would pass the per-debate, per-session or total cap."""
    if api().is_mock: return
    for spent, cap, what in ((st.spent(did) if did else 0, D.DEBATE_CAP_INR, "This debate"),
                             (st.spent(owner=sid), D.SESSION_CAP_INR, "Your session"),
                             (st.spent(), D.TOTAL_CAP_INR, "The app")):
        if spent + extra_inr > cap: raise HTTPException(403, f"{what} reached its spending cap (₹{cap:.0f}).")


def ask(did, sid, msgs, **kw):
    t = time.time(); text = errors(lambda: api().chat(msgs, **kw))
    st.log_call(did, "chat", len(text), D.chat_cost(msgs, text, kw["max_tokens"] if kw.get("judge") else 0), api().is_mock, sid, int((time.time() - t) * 1000))
    return text


def ask_json(did, sid, msgs, parse, **kw):
    """Ask for JSON; if it cannot be read, ask once more, with the fast model."""
    for again in (False, True):
        if again: kw["judge"] = False
        try:
            return parse(ask(did, sid, msgs, **kw))
        except (ValueError, TypeError, KeyError):
            continue
    raise HTTPException(502, "Sarvam's answer could not be read. Try again.")


def say(did, sid, voice, text, language, path):
    """Speak text in the cloned voice into path; returns its length in seconds."""
    t = time.time(); wav = errors(lambda: api().speak(voice["sarvam_id"], text, D.LANGS[language]))
    st.log_call(did, "clone", len(text), len(text) / 1000 * D.INR_PER_1000_CLONE_CHARS, api().is_mock, sid,
                int((time.time() - t) * 1000))
    path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(wav)
    return wav_info(wav)["seconds"] if wav[:4] == b"RIFF" else None


def hear(did, sid, data, seconds, language):
    mode, t = "codemix" if language == "hinglish" else "transcribe", time.time()
    with ThreadPoolExecutor(3) as pool:                  # a long turn is cut in pieces; they are heard side by side
        text = " ".join(x.strip() for x in errors(lambda: list(pool.map(
            lambda p: api().transcribe(p, D.LANGS[language], mode), split_wav(data))))).strip()
    st.log_call(did, "stt", seconds, seconds / 60 * D.INR_PER_STT_MIN, api().is_mock, sid, int((time.time() - t) * 1000))
    if not text: raise HTTPException(400, "We could not hear any words. Try again, closer to the mic.")
    return text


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
def voice_out(v):
    return dict(id=v["id"], name=v["name"], language=v["language"], seconds=v["seconds"],
                deleted=bool(v["deleted"]), is_mock=bool(v["is_mock"]))


def my_voices(sid):
    return [v for v in st.voices(api().is_mock) if is_mine(v, sid)]


@app.post("/api/voice")
def create_voice(file: UploadFile = File(...), consent: bool = Form(False), language: str = Form("hinglish"),
                 name: str = Form("my voice"), debate_id: str = Form(""), sid: str = Depends(session)):
    """Clone a voice. With debate_id, the sample is the start of the user's first turn and the voice joins that debate."""
    if not consent: raise HTTPException(400, "Please confirm this is your own voice and you agree to it being cloned.")
    if language not in D.LANGS: raise HTTPException(400, "language must be hinglish, hindi or english")
    data = file.file.read(2 * 1024 * 1024 + 1)          # one byte past the limit is enough to refuse
    try:
        info = check_voice(data)
    except BadAudio as e:
        raise HTTPException(400, str(e))
    if len(my_voices(sid)) >= MAX_VOICES:
        raise HTTPException(400, f"You already have {MAX_VOICES} voices. Delete one from Home first.")
    if debate_id and live_debate(debate_id, sid)["voice_id"]: raise HTTPException(400, "This debate already has a voice.")
    guard(None, 0.01, sid)
    with one_at_a_time("voice" + sid):
        ext = errors(lambda: api().create_voice(data, name[:40] or "my voice", D.LANGS[language]))
    if not ext: raise HTTPException(502, "Sarvam did not return a voice id")
    vid = st.add_voice(ext, name[:40], language, info["seconds"], api().is_mock, sid)
    if debate_id: st.set_debate(debate_id, voice_id=vid)
    return voice_out(st.voice(vid))


@app.get("/api/voice")
def current_voice(sid: str = Depends(session)):
    """The newest live voice of this session, or null."""
    v = my_voices(sid)
    return voice_out(v[0]) if v else None


@app.get("/api/voice/{vid}")
def get_voice(vid: str, sid: str = Depends(session)):
    return voice_out(need(st.voice(vid), "voice", sid))


@app.delete("/api/voice/{vid}")
def delete_voice(vid: str, sid: str = Depends(session)):
    v = need(st.voice(vid), "voice", sid)
    if v["sarvam_id"]: errors(lambda: api().delete_voice(v["sarvam_id"]))
    for did in st.voice_debates(vid): shutil.rmtree(AUDIO / did, ignore_errors=True)
    st.mark_deleted(vid)
    return dict(deleted=True)


# ------------------------------------------------------------------ debate
class NewDebate(BaseModel):
    voice_id: str | None = None          # None: learn the voice from the first spoken turn
    topic: str
    side: str = "for"
    language: str = "hinglish"
    rounds: int = 3
    difficulty: str = "sharp"


def my_debates(sid):
    return [d for d in st.debates() if is_mine(d, sid) and bool(d["is_mock"]) == api().is_mock]


def weakest(sid):
    """The lowest score of the last coached debate: what the next opponent presses on."""
    s = next((d["scores"] for d in my_debates(sid) if d["scores"]), None)
    return min(D.COACH_KEYS, key=lambda k: s[k]) if s else None


@app.post("/api/debates")
def new_debate(q: NewDebate, sid: str = Depends(session)):
    if q.voice_id and need(st.voice(q.voice_id), "voice", sid)["deleted"]: raise HTTPException(400, "That voice was deleted. Create a new one.")
    topic = q.topic.strip()
    if not 3 <= len(topic) <= 200: raise HTTPException(400, "Topic must be 3-200 characters.")
    if q.side not in ("for", "against") or q.language not in D.LANGS or q.difficulty not in D.STYLE \
            or q.rounds not in (3, 5, 7):
        raise HTTPException(400, "bad side, language, difficulty or rounds")
    return state(st.add_debate(q.voice_id, topic, q.side, q.language, q.rounds, q.difficulty, api().is_mock, sid,
                               weakest(sid)), sid)


def better_file(did, i): return AUDIO / did / f"better_{i}.wav"


def state(did, sid):
    d = need(st.debate(did), "debate", sid)
    turns = st.turns(did)
    spoken = [t for t in turns if t["who"] == "user" and t["seconds"]]
    secs = sum(t["seconds"] for t in spoken)
    wpm = round(sum(len(t["text"].split()) for t in spoken) / secs * 60) if secs >= 5 else None
    v = st.voice(d["voice_id"])
    return dict(id=did, topic=d["topic"], side=d["side"], language=d["language"], rounds=d["rounds"],
                difficulty=d["difficulty"], status=d["status"], is_mock=bool(d["is_mock"]), focus=d["focus"], needs_voice=not d["voice_id"],
                round=sum(t["who"] == "user" for t in turns), coach=d["coach"], spent_inr=round(st.spent(did), 2),
                voice_live=bool(v and v["sarvam_id"]), drills=st.drills(did),
                pace_wpm=wpm,              # measured: your words / your recorded seconds
                turns=[dict(id=t["id"], n=t["n"], who=t["who"], text=t["text"], seconds=t["seconds"], wait_ms=t["wait_ms"],
                            audio=f"/api/debates/{did}/audio/{t['id']}.wav" if t["audio_file"] else None)
                       for t in turns])


@app.get("/api/debates/{did}")
def get_debate(did: str, sid: str = Depends(session)):
    return state(did, sid)


@app.get("/api/debates")
def list_debates(sid: str = Depends(session)):
    return [{k: v for k, v in d.items() if k != "owner"} for d in my_debates(sid)]


def live_voice(d):
    if not d["voice_id"]: raise HTTPException(400, "Speak your first turn so Mirror You can learn your voice.")
    v = st.voice(d["voice_id"])
    if not v or not v["sarvam_id"]: raise HTTPException(400, "The voice for this debate was deleted.")
    return v


def exchange(did, sid, d, text, seconds, started):
    """Sarvam 105B answers and the cloned voice speaks it. Nothing is saved unless both work."""
    v, turns = live_voice(d), st.turns(did)
    n = len(turns) + 1
    guard(did, D.REPLY_CHARS / 1000 * D.INR_PER_1000_CLONE_CHARS + 0.05, sid)
    if not d["stances"]:
        d["stances"] = ask_json(did, sid, D.stance_messages(d["topic"]), D.parse_stances, max_tokens=300, temperature=0)
        st.set_debate(did, stances=d["stances"])
    heard = turns + [dict(who="user", text=text)]
    msgs = D.opponent_messages(d, heard)
    reply = D.trim(ask(did, sid, msgs))
    if D.invented_stats(reply, heard):
        reply = D.trim(ask(did, sid, msgs[:-1] + [dict(msgs[-1], content=msgs[-1]["content"] + " (No percentages.)")]))
        reply = D.drop_stats(reply, heard)
    if not reply: raise HTTPException(502, "The opponent had nothing to say. Try again.")
    f = AUDIO / did / f"{n + 1}.wav"
    secs = say(did, sid, v, reply, d["language"], f)
    done = sum(t["who"] == "user" for t in turns) + 1 >= d["rounds"]      # the opponent gets the last word
    st.add_exchange(did, text, seconds, reply, str(f), secs, int((time.time() - started) * 1000), done)
    return state(did, sid)


def live_debate(did, sid):
    d = need(st.debate(did), "debate", sid)
    if d["status"] != "live": raise HTTPException(400, "This debate is over.")
    return d


def read_turn(file):
    data = file.file.read(8 * 1024 * 1024)
    try:
        return data, check_turn(data)["seconds"]
    except BadAudio as e:
        raise HTTPException(400, str(e))


@app.post("/api/debates/{did}/turn")
def voice_turn(did: str, file: UploadFile = File(...), sid: str = Depends(session)):
    with one_at_a_time(did):
        started, d = time.time(), live_debate(did, sid)
        live_voice(d)
        data, secs = read_turn(file)
        guard(did, secs / 60 * D.INR_PER_STT_MIN + D.REPLY_CHARS / 1000 * D.INR_PER_1000_CLONE_CHARS + 0.05, sid)
        return exchange(did, sid, d, hear(did, sid, data, secs, d["language"]), secs, started)


class TextTurn(BaseModel):
    text: str


@app.post("/api/debates/{did}/text-turn")
def text_turn(did: str, q: TextTurn, sid: str = Depends(session)):
    """Typed turn: for when the mic is not available."""
    with one_at_a_time(did):
        d, t = live_debate(did, sid), q.text.strip()
        if not 2 <= len(t) <= 1000: raise HTTPException(400, "Say something (up to 1000 characters).")
        return exchange(did, sid, d, t, None, time.time())


@app.post("/api/debates/{did}/end")
def end(did: str, sid: str = Depends(session)):
    need(st.debate(did), "debate", sid); st.set_debate(did, status="done"); return state(did, sid)


# ------------------------------------------------------------------ coach
@app.post("/api/debates/{did}/coach")
def coach(did: str, sid: str = Depends(session)):
    with one_at_a_time(did):
        d = need(st.debate(did), "debate", sid)
        if d["coach"]: return state(did, sid)
        turns = st.turns(did)
        if not turns: raise HTTPException(400, "Say at least one thing first.")
        guard(did, 0.4, sid)
        c = ask_json(did, sid, D.coach_messages(d, turns), lambda t: D.parse_coach(t, turns), max_tokens=8000,
                     temperature=0.2, judge=True)
        weak = [m for m in c["moments"] if "strong" not in m["tag"].lower()]
        if weak:
            with ThreadPoolExecutor(len(weak)) as pool:
                for m, line in zip(weak, pool.map(lambda m: ask(did, sid, D.rewrite_messages(d, m), temperature=0.4), weak)):
                    m["better"] = D.trim(line, 280)
        c["judged_by"] = "MOCK" if api().is_mock else "Sarvam 105B (AI judge)"
        st.set_debate(did, coach=c, status="done")
        return state(did, sid)


def moment_of(did, i, sid):
    d = need(st.debate(did), "debate", sid)
    m = (d["coach"] or {}).get("moments", [])
    if not 0 <= i < len(m): raise HTTPException(404, "no such moment")
    return d, m[i]


@app.post("/api/debates/{did}/moments/{i}/say")
def say_better(did: str, i: int, sid: str = Depends(session)):
    """The improved line, spoken in the user's own voice. Made once, then replayed."""
    with one_at_a_time(f"say {did} {i}"):
        d, m = moment_of(did, i, sid)
        if not m["better"]: raise HTTPException(400, "There is no better line for this one.")
        f = better_file(did, i)
        if not f.exists():
            v = live_voice(d)
            guard(did, len(m["better"]) / 1000 * D.INR_PER_1000_CLONE_CHARS, sid)
            say(did, sid, v, m["better"], d["language"], f)
        return dict(audio=f"/api/debates/{did}/moments/{i}.wav")


@app.get("/api/debates/{did}/moments/{i}.wav")
def better_audio(did: str, i: int, sid: str = Depends(session)):
    moment_of(did, i, sid)
    if not better_file(did, i).exists(): raise HTTPException(404, "no audio")
    return FileResponse(better_file(did, i), media_type="audio/wav")


@app.post("/api/debates/{did}/moments/{i}/drill")
def drill(did: str, i: int, file: UploadFile | None = File(None), text: str = Form(""), sid: str = Depends(session)):
    """The user says the weak line again; the coach scores both attempts."""
    with one_at_a_time(f"drill {did} {i}"):
        d, m = moment_of(did, i, sid)
        said = text.strip()[:1000]
        if file:
            data, secs = read_turn(file)
            guard(did, secs / 60 * D.INR_PER_STT_MIN + 0.05, sid)
            said = hear(did, sid, data, secs, d["language"])
        elif len(said) < 2: raise HTTPException(400, "Say or type your new version.")
        guard(did, 0.05, sid)
        first = next((x["before"] for x in st.drills(did) if x["moment"] == i), None)
        r = ask_json(did, sid, D.drill_messages(d, m, said, first), D.parse_drill, max_tokens=500, temperature=0.2)
        if first is not None: r["before"] = first           # the first attempt keeps one score across tries
        st.add_drill(did, i, said, **r)
        return state(did, sid)


@app.get("/api/debates/{did}/audio/{tid}.wav")
def audio(did: str, tid: int, sid: str = Depends(session)):
    need(st.debate(did), "debate", sid)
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
        if path.startswith("api/"): raise HTTPException(404, "no such endpoint")
        f = WEB / path
        return FileResponse(f if path and f.is_file() and WEB in f.resolve().parents else WEB / "index.html")
