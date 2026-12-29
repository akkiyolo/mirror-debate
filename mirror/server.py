"""Mirror Debate API.

Privacy: the uploaded voice sample is sent to Sarvam to create the voice and is not kept on disk.
Clips spoken in the cloned voice are stored per debate so they can be replayed; deleting the voice
removes it at Sarvam and deletes those clips here. Everyone has an account, and voices, debates and
clips are visible only to the account that made them.
"""
import hashlib
import os
import re
import secrets
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import auth, debate as D
from .audio import BadAudio, check_turn, check_voice, split_wav, wav_info
from .store import NameTaken, Store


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
AUDIO = DATA / "audio"                                  # clips made before they moved into the database
VERCEL = bool(os.environ.get("VERCEL"))                 # many short-lived copies of this server, no disk of their own
DB_URL = os.environ.get("DATABASE_URL", "").strip().strip("\"'")
if VERCEL and not DB_URL: raise RuntimeError("DATABASE_URL is not set. Add it in the project settings, then redeploy.")
if DB_URL and not DB_URL.startswith(("postgres://", "postgresql://")): raise RuntimeError("DATABASE_URL must start with postgresql://")
if VERCEL and "." not in (urlsplit(DB_URL).hostname or ""):
    raise RuntimeError("DATABASE_URL is Render's internal address. Use the external one, then redeploy.")
st = Store(str(DATA / "mirror.sqlite"), DB_URL, int(os.environ.get("MIRROR_DB_POOL", 4)))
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


PUBLIC = VERCEL or os.environ.get("MIRROR_PUBLIC") == "1"        # set on a deployed server
MAX_VOICES = 3                                         # live voices per account


COOKIE = "mirror_login"


def user_of(request: Request):
    token = request.cookies.get(COOKIE, "")
    return st.session_user(auth.token_hash(token)) if token else None


def session(request: Request):
    """The id of the logged-in account; everything below is stored and looked up under it."""
    u = user_of(request)
    if not u: raise HTTPException(401, "Please log in.")
    return u["id"]


class Login(BaseModel):
    name: str
    password: str


def let_in(request, response, uid, name):
    token = secrets.token_hex(32)
    st.add_session(auth.token_hash(token), uid, time.time() + auth.DAYS * 86400)
    response.set_cookie(COOKIE, token, max_age=auth.DAYS * 86400, httponly=True, samesite="lax", secure=PUBLIC)
    old = request.cookies.get("mirror_sid", "")         # this browser was used before accounts existed
    if re.fullmatch(r"[0-9a-f]{32}", old): st.claim(old, uid); response.delete_cookie("mirror_sid")
    return dict(name=name)


def tag(kind, *parts, request=None):
    """A key for counting tries. Hashed, so no addresses are stored."""
    if request:         # Vercel overwrites this header itself, so a visitor cannot fake it there
        parts += (request.headers.get("x-forwarded-for", "") if VERCEL else request.client.host if request.client else "",)
    return kind + hashlib.sha256("\n".join(parts).encode()).hexdigest()


@app.post("/api/auth/signup")
def signup(q: Login, request: Request, response: Response):
    name = auth.clean_name(q.name)
    if not 2 <= len(name) <= 40: raise HTTPException(400, f"Username must be 2 to 40 characters. Yours has {len(name)}.")
    if not 8 <= len(q.password) <= 200: raise HTTPException(400, f"Password must be at least 8 characters. Yours has {len(q.password)}.")
    if st.user(name): raise HTTPException(409, "That username is taken.")
    if st.tried_too_often(tag("signup", request=request), 30, 3600): raise HTTPException(429, "Too many new accounts from here. Try again later.")
    try:
        uid = st.add_user(name, auth.hash_password(q.password))
    except NameTaken:
        raise HTTPException(409, "That username is taken.")
    return let_in(request, response, uid, name)


@app.post("/api/auth/login")
def login(q: Login, request: Request, response: Response):
    name = auth.clean_name(q.name); here, anywhere = tag("login", name, request=request), tag("name", name)
    if st.tried_too_often(here, 10, 900) or st.tried_too_often(anywhere, 60, 900): raise HTTPException(429, "Too many tries. Wait 15 minutes.")
    u = st.user(name)
    if not auth.password_ok(q.password[:200], u and u["password"]): raise HTTPException(401, "Wrong username or password.")
    st.forget_tries(here, anywhere)
    return let_in(request, response, u["id"], name)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    st.end_session(auth.token_hash(request.cookies.get(COOKIE, ""))); response.delete_cookie(COOKIE)
    return dict(ok=True)


@app.get("/api/auth/me")
def me(request: Request):
    u = user_of(request)
    return dict(name=u["name"]) if u else None


def need(x, what, sid):
    if not x or x["owner"] != sid: raise HTTPException(404, f"no such {what}")
    return x


class one_at_a_time:
    """A second click while a paid step is running is refused instead of paid for twice."""
    def __init__(self, key): self.key = key

    def __enter__(self):
        self.ticket = st.start(self.key)
        if not self.ticket: raise HTTPException(409, "Still working on your last request.")

    def __exit__(self, *a):
        st.finish(self.key, self.ticket)


def guard(did, extra_inr, sid):
    """Refuse a paid step that would pass the per-debate, per-account or total cap."""
    if api().is_mock: return
    for spent, cap, what in ((st.spent(did) if did else 0, D.DEBATE_CAP_INR, "This debate"),
                             (st.spent(owner=sid), D.SESSION_CAP_INR, "Your account"),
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
            return parse(ask(did, sid, msgs, as_json=True, **kw))
        except (ValueError, TypeError, KeyError):
            continue
    raise HTTPException(502, "Sarvam's answer could not be read. Try again.")


def say(did, sid, voice, text, language, cid):
    """Speak text in the cloned voice and save it as clip cid; returns its length in seconds."""
    t = time.time(); wav = errors(lambda: api().speak(voice["sarvam_id"], text, D.LANGS[language]))
    st.log_call(did, "clone", len(text), len(text) / 1000 * D.INR_PER_1000_CLONE_CHARS, api().is_mock, sid,
                int((time.time() - t) * 1000))
    st.save_clip(cid, did, wav)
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
    return st.voices(api().is_mock, sid)


@app.post("/api/voice")
def create_voice(file: UploadFile = File(...), consent: bool = Form(False), language: str = Form("hinglish"),
                 name: str = Form("my voice"), debate_id: str = Form(""), sid: str = Depends(session)):
    """Clone a voice. With debate_id, the sample is the start of the user's first turn and the voice joins that debate."""
    if not consent: raise HTTPException(400, "Please confirm this is your own voice and you agree to it being cloned.")
    if language not in D.LANGS: raise HTTPException(400, "language must be one of: " + ", ".join(D.LANGS))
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
    """The newest live voice of this account, or null."""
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
    return st.debates(api().is_mock, sid)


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


def better_clip(did, i): return f"{did}/better_{i}"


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
    return my_debates(sid)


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
    f = f"{did}/{n + 1}"
    secs = say(did, sid, v, reply, d["language"], f)
    done = sum(t["who"] == "user" for t in turns) + 1 >= d["rounds"]      # the opponent gets the last word
    st.add_exchange(did, text, seconds, reply, f, secs, int((time.time() - started) * 1000), done)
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


def wav_response(wav):
    if not wav: raise HTTPException(404, "no audio")
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "private, no-store"})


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
        f = better_clip(did, i)
        if not st.has_clip(f):
            v = live_voice(d)
            guard(did, len(m["better"]) / 1000 * D.INR_PER_1000_CLONE_CHARS, sid)
            say(did, sid, v, m["better"], d["language"], f)
        return dict(audio=f"/api/debates/{did}/moments/{i}.wav")


@app.get("/api/debates/{did}/moments/{i}.wav")
def better_audio(did: str, i: int, sid: str = Depends(session)):
    moment_of(did, i, sid)
    return wav_response(st.clip(better_clip(did, i)))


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
    if not t: raise HTTPException(404, "no audio")
    old = Path(t["audio_file"])
    return wav_response(st.clip(t["audio_file"]) or (old.read_bytes() if old.suffix == ".wav" and old.is_file() else None))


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
