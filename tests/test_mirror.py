import importlib
import os

import pytest
from fastapi.testclient import TestClient

from mirror.audio import BadAudio, check_voice, check_turn
from mirror.mock import tone_wav, MockSarvam
from mirror import debate as D


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MIRROR_DATA", str(tmp_path))
    monkeypatch.setenv("MIRROR_MOCK", "1")
    monkeypatch.setenv("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", ""))      # never the real one from .env
    import mirror.server as S
    S = importlib.reload(S)
    mock = MockSarvam(); S.set_api(mock)
    yield join(S, "asha"), mock, S
    if hasattr(S.st.db, "pool"): S.st.db.pool.close()


def join(S, name, password="correct horse"):
    c = TestClient(S.app)
    assert c.post("/api/auth/signup", json=dict(name=name, password=password)).json() == dict(name=name)
    return c


def voice(c, secs=10.0, consent="true"):
    return c.post("/api/voice", files={"file": ("v.wav", tone_wav(secs), "audio/wav")},
                  data={"consent": consent, "language": "hinglish"})


def test_voice_rules():
    check_voice(tone_wav(10))
    with pytest.raises(BadAudio, match="Too long"): check_voice(tone_wav(16))
    with pytest.raises(BadAudio, match="Too short"): check_voice(tone_wav(3))
    with pytest.raises(BadAudio, match="Not a WAV"): check_voice(b"ID3 not a wav at all")
    with pytest.raises(BadAudio, match="Too big"): check_voice(b"0" * (2 * 1024 * 1024 + 1))
    with pytest.raises(BadAudio, match="under 60"): check_turn(tone_wav(61))


def test_long_turn_is_split_for_saaras():
    from mirror.audio import split_wav, wav_info
    parts = split_wav(tone_wav(45))
    assert [round(wav_info(p)["seconds"]) for p in parts] == [29, 16]


def test_consent_required_and_no_call_without_it(client):
    c, mock, _ = client
    r = voice(c, consent="false")
    assert r.status_code == 400 and "own voice" in r.json()["detail"]
    assert mock.calls == []
    r = voice(c, secs=20)
    assert r.status_code == 400 and "Too long" in r.json()["detail"] and mock.calls == []


def test_full_debate_in_mock(client):
    c, mock, _ = client
    v = voice(c).json(); assert v["is_mock"]
    d = c.post("/api/debates", json=dict(voice_id=v["id"], topic="क्या homework बंद होना चाहिए?", rounds=3)).json()
    assert d["status"] == "live" and d["is_mock"]
    for i in range(3):
        d = c.post(f"/api/debates/{d['id']}/turn", files={"file": ("t.wav", tone_wav(2), "audio/wav")}).json()
        assert d["round"] == i + 1 and d["turns"][-1]["who"] == "opponent" and d["turns"][-1]["audio"]
    assert d["status"] == "done" and len(d["turns"]) == 6
    assert c.get(d["turns"][-1]["audio"]).headers["content-type"] == "audio/wav"
    r = c.post(f"/api/debates/{d['id']}/turn", files={"file": ("t.wav", tone_wav(2), "audio/wav")})
    assert r.status_code == 400
    d = c.post(f"/api/debates/{d['id']}/coach").json()
    assert d["coach"]["judged_by"] == "MOCK" and set(d["coach"]["scores"]) == set(D.COACH_KEYS)
    assert d["spent_inr"] == 0                     # mock calls are never counted as spending
    assert d["pace_wpm"] is not None               # 3 turns x 2 s of audio


def test_delete_voice_blocks_new_debates(client):
    c, mock, _ = client
    v = voice(c).json()
    assert c.delete(f"/api/voice/{v['id']}").json()["deleted"]
    assert "delete" in mock.calls and not mock.voices
    r = c.post("/api/debates", json=dict(voice_id=v["id"], topic="anything goes"))
    assert r.status_code == 400


def test_spending_cap_blocks_real_calls(client, monkeypatch):
    c, mock, S = client
    v = voice(c).json()
    d = c.post("/api/debates", json=dict(voice_id=v["id"], topic="cap test topic")).json()
    mock.is_mock = False                            # pretend real, so the guard applies
    S.st.log_call(d["id"], "clone", 1, D.DEBATE_CAP_INR, False)
    n = len(mock.calls)
    r = c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="मेरा पहला point"))
    assert r.status_code == 403 and "cap" in r.json()["detail"] and len(mock.calls) == n


def test_trim_and_coach_parse():
    long = "यह पहला वाक्य है। " * 60
    t = D.trim(long); assert len(t) <= D.REPLY_CHARS and t.endswith("।")
    turns = [dict(n=1, who="user", text="a q, b"), dict(n=2, who="opponent", text="only the opponent")]
    j = D.parse_coach('noise {"scores":{"clarity":12,"evidence":"7","rebuttal":3,"logic":-1},"winner":"x","moments":[{"turn":9,"quote":"Q b"},{"turn":1,"quote":"only the opponent"},{"quote":"never said"},"{\\"turn\\":1,\\"quote\\":\\"a q\\"}"],"practise":["a","b","c","d"]} tail', turns)
    assert [(m["turn"], m["quote"]) for m in j["moments"]] == [(1, "Q b"), (1, "a q")]      # invented quotes are dropped
    assert j["scores"] == dict(clarity=10, evidence=7, rebuttal=3, logic=0) and j["winner"] == "draw" and len(j["practise"]) == 3


def test_voices_api_wrapper_is_unwrapped():
    from mirror.sarvam import unwrap
    assert unwrap({"status": "success", "data": {"voice_id": "svc-1"}}) == {"voice_id": "svc-1"}
    assert unwrap({"transcript": "x"}) == {"transcript": "x"}


def debate(c, **kw):
    return c.post("/api/debates", json=dict(voice_id=voice(c).json()["id"], topic="school uniform", **kw)).json()


def test_failed_reply_does_not_use_up_the_round(client):
    from mirror.sarvam import ApiError
    c, mock, _ = client
    d = debate(c); ok = mock.speak
    def broken(*a): raise ApiError("down")
    mock.speak = broken
    assert c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point")).status_code == 502
    d = c.get(f"/api/debates/{d['id']}").json(); assert d["round"] == 0 and d["turns"] == []
    mock.speak = ok
    d = c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point")).json()
    assert d["round"] == 1 and len(d["turns"]) == 2 and d["turns"][1]["wait_ms"] is not None


def test_another_user_sees_nothing(client):
    c, _, S = client
    d = debate(c); d = c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point")).json()
    other = join(S, "ravi"); vid = c.get("/api/voice").json()["id"]
    assert other.get("/api/debates").json() == [] and other.get("/api/voice").json() is None
    for r in (other.get(f"/api/debates/{d['id']}"), other.get(d["turns"][1]["audio"]), other.delete(f"/api/voice/{vid}"),
              other.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="hi there"))):
        assert r.status_code == 404
    assert c.get(d["turns"][1]["audio"]).status_code == 200
    nobody = TestClient(S.app)
    for path in ("/api/debates", "/api/voice", f"/api/debates/{d['id']}", d["turns"][1]["audio"]): assert nobody.get(path).status_code == 401
    assert nobody.post("/api/debates", json=dict(topic="school uniform")).status_code == 401


def test_drill_better_line_focus_and_delete_removes_clips(client):
    c, mock, S = client
    d = debate(c); assert d["focus"] is None
    url = f"/api/debates/{d['id']}"
    c.post(url + "/turn", files={"file": ("t.wav", tone_wav(2), "audio/wav")})
    assert len(c.post(url + "/coach").json()["coach"]["moments"]) == 1
    a = c.post(url + "/moments/0/say").json()["audio"]; n = mock.calls.count("speak")
    c.post(url + "/moments/0/say"); assert mock.calls.count("speak") == n        # made once
    assert c.get(a).status_code == 200
    r = c.post(url + "/moments/0/drill", files={"file": ("t.wav", tone_wav(2), "audio/wav")}).json()
    assert (r["drills"][0]["before"], r["drills"][0]["after"]) == (4, 6)
    chat = mock.chat; mock.chat = lambda *a, **k: '{"before": 9, "after": 7, "feedback": "x"}'
    r = c.post(url + "/moments/0/drill", data={"text": "a second try"}).json()["drills"]; mock.chat = chat
    assert [(x["before"], x["after"]) for x in r] == [(4, 6), (4, 7)]            # the first attempt's score is fixed
    assert c.post(url + "/moments/5/say").status_code == 404
    nd = c.post("/api/debates", json=dict(voice_id=c.get("/api/voice").json()["id"], topic="next one")).json()
    assert nd["focus"] == "clarity"                                             # lowest score, first on a tie
    clips = lambda: S.st.db.rows("SELECT id FROM clips WHERE debate_id=?", (d["id"],)); assert len(clips()) == 2
    c.delete(f"/api/voice/{c.get('/api/voice').json()['id']}")
    assert not clips() and c.get(a).status_code == 404 and not c.get(url).json()["voice_live"]


def test_session_cap(client):
    c, mock, S = client
    d = debate(c); mock.is_mock = False
    S.st.log_call("elsewhere", "clone", 1, D.SESSION_CAP_INR, False, S.st.user("asha")["id"])
    r = c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point"))
    assert r.status_code == 403 and "account" in r.json()["detail"]


def test_hung_connection_is_retried_but_a_lost_answer_is_not(monkeypatch):
    import requests
    from mirror.sarvam import ApiError, Sarvam
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    s = Sarvam(); seen = []
    class Ok: status_code, content = 200, b"{}"; json = staticmethod(lambda: {"transcript": "ok"})
    def flaky(*a, **k):
        seen.append(k["timeout"])
        if len(seen) == 1: raise requests.ConnectTimeout()
        return Ok()
    s.s.request = flaky
    assert s.transcribe(b"", "hi-IN") == "ok" and len(seen) == 2 and seen[0][0] < 5
    def lost(*a, **k): seen.append(1); raise requests.ReadTimeout()
    s.s.request = lost; n = len(seen)
    with pytest.raises(ApiError): s.speak("v", "x", "hi-IN")
    assert len(seen) == n + 1                       # it may have been charged already


def test_delete_accepts_204_and_already_gone(monkeypatch):
    from mirror.sarvam import ApiError, Sarvam
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    s = Sarvam()
    class R: content, text, headers = b"", "", {}
    for code, fine in ((204, True), (404, True), (403, False)):
        r = R(); r.status_code = code; s.s.request = lambda *a, **k: r
        if fine: s.delete_voice("svc-1")
        else:
            with pytest.raises(ApiError): s.delete_voice("svc-1")


def test_opponent_is_told_its_side_plainly():
    d = dict(topic="Should homework be banned?", side="against", difficulty="sharp", language="english",
             stances={"for": "Ban it.", "against": "Keep it."})
    said = [dict(who="user", text="It helps.")]
    m = D.opponent_messages(d, said)
    assert "YOU BELIEVE: Ban it." in m[0]["content"] and "you believe: Ban it." in m[-1]["content"]
    assert said[0]["text"] == "It helps."                    # the reminder never reaches the transcript
    assert "YOU BELIEVE: Keep it." in D.rewrite_messages(d, dict(quote="q", tag="t", why="w"))[0]["content"]


def test_invented_percentages_are_never_spoken(client):
    c, mock, _ = client
    d = debate(c); chat = mock.chat
    mock.chat = lambda m, *a, **k: chat(m) if "two sides" in m[0]["content"] else "Cricket बड़ा है। दुनिया की 80% viewership इसकी है। 5.5 crore लोग देखते हैं।"
    d = c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point")).json()
    assert d["turns"][1]["text"] == "Cricket बड़ा है। 5.5 crore लोग देखते हैं।"
    assert D.invented_stats("Your 40% is wrong.", [dict(text="40% agree")]) == []


def test_every_language_has_a_code_a_script_and_a_percent_filter(client):
    c, mock, _ = client
    assert set(D.LANGS) == set(D.SCRIPT) and len(D.LANGS) == 12 and D.LANGS["odia"] == "od-IN"
    vid, codes, speak = voice(c).json()["id"], [], mock.speak
    mock.speak = lambda v, text, code: codes.append(code) or speak(v, text, code)
    for lang in D.LANGS:
        d = c.post("/api/debates", json=dict(voice_id=vid, topic="school uniform", language=lang)).json()
        assert c.post(f"/api/debates/{d['id']}/text-turn", json=dict(text="my point")).json()["round"] == 1
    assert codes == list(D.LANGS.values())
    assert c.post("/api/debates", json=dict(voice_id=vid, topic="school uniform", language="klingon")).status_code == 400
    for stat in ("৮০ শতাংশ", "শতকরা 80", "80 சதவீதம்", "80 శాతం", "ಶೇ. 80", "ಶೇಕಡಾ 80", "80 ശതമാനം", "80 टक्के", "80 ટકા",
                 "80 ਫ਼ੀਸਦੀ", "80 ਪ੍ਰਤੀਸ਼ਤ", "୮୦ ପ୍ରତିଶତ", "80 फ़ीसदी"):
        assert D.drop_stats(f"First. So {stat} agree. Last.", []) == "First. Last.", stat


def test_json_is_asked_for_only_where_it_is_read(client, monkeypatch):
    from mirror.sarvam import Sarvam
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    s, sent = Sarvam(), []
    s._req = lambda *a, **k: sent.append(k["json"]) or {"choices": [{"message": {"content": "{}"}}]}
    s.chat([], as_json=True); s.chat([])
    assert sent[0]["response_format"] == {"type": "json_object"} and "response_format" not in sent[1]
    c, mock, _ = client; seen, chat = [], mock.chat
    mock.chat = lambda *a, **k: seen.append(k.get("as_json", False)) or chat(*a, **k)
    url = f"/api/debates/{debate(c)['id']}"
    c.post(url + "/text-turn", json=dict(text="my point")); assert seen == [True, False]          # stances, then the reply
    c.post(url + "/coach"); assert seen[2]


def test_voice_learned_from_the_first_turn(client):
    c, mock, _ = client
    d = c.post("/api/debates", json=dict(topic="school uniform")).json(); url = f"/api/debates/{d['id']}"
    assert d["needs_voice"] and c.post(url + "/text-turn", json=dict(text="my point")).status_code == 400
    form = dict(consent="false", debate_id=d["id"]); clip = {"file": ("v.wav", tone_wav(12), "audio/wav")}
    assert c.post("/api/voice", files=clip, data=form).status_code == 400 and mock.calls == []      # consent first
    assert c.post("/api/voice", files=clip, data=dict(form, consent="true")).status_code == 200
    assert not c.get(url).json()["needs_voice"]
    assert c.post(url + "/turn", files=clip).json()["round"] == 1
    assert c.post("/api/voice", files=clip, data=dict(form, consent="true")).status_code == 400     # only once


def test_accounts(client):
    c, _, S = client
    post = lambda who, what, name, pw: who.post("/api/auth/" + what, json=dict(name=name, password=pw))
    new = TestClient(S.app)
    assert new.get("/api/auth/me").json() is None and c.get("/api/auth/me").json() == dict(name="asha")
    assert post(new, "signup", "Asha", "another password").status_code == 409          # names ignore case
    assert post(new, "signup", " a ", "long enough").status_code == 400 and post(new, "signup", "meena", "short").status_code == 400
    bad, unknown = post(new, "login", "asha", "wrong"), post(new, "login", "nobody", "wrong")
    assert bad.status_code == unknown.status_code == 401 and bad.json() == unknown.json()
    assert post(new, "login", " ASHA ", "correct horse").status_code == 200 and new.get("/api/auth/me").json()["name"] == "asha"
    saved = S.st.db.rows("SELECT password FROM users")[0]["password"] + str(S.st.db.rows("SELECT token FROM sessions"))
    assert "correct horse" not in saved and new.cookies["mirror_login"] not in saved
    token = new.cookies["mirror_login"]; new.post("/api/auth/logout")
    again = TestClient(S.app, cookies={"mirror_login": token}); assert again.get("/api/voice").status_code == 401     # really ended
    assert c.get("/api/voice").status_code == 200                                       # other devices stay in
    S.st.db.write(("UPDATE sessions SET expires=1", ())); assert c.get("/api/voice").status_code == 401


def test_any_ordinary_name_works(client):
    _, _, S = client
    for typed, name in (("Asha Rao 7", "asha rao 7"), ("asha@mail.com", "asha@mail.com"), ("आशा", "आशा"), ("Me\u200b_01 ", "me_01"), ("ab", "ab")):
        assert TestClient(S.app).post("/api/auth/signup", json=dict(name=typed, password="long enough")).json() == dict(name=name)
        assert TestClient(S.app).post("/api/auth/login", json=dict(name=typed, password="long enough")).status_code == 200


def test_password_guessing_is_slowed(client):
    c, _, S = client
    t = lambda pw: TestClient(S.app).post("/api/auth/login", json=dict(name="asha", password=pw)).status_code
    assert [t("guess") for _ in range(10)] == [401] * 10 and t("correct horse") == 429


def test_work_from_before_accounts_is_kept(client):
    _, _, S = client
    old = "ab" * 16; did = S.st.add_debate(None, "old topic", "for", "hindi", 3, "sharp", True, old)
    c = TestClient(S.app, cookies={"mirror_sid": old}); c.post("/api/auth/signup", json=dict(name="meena", password="long enough"))
    assert [d["id"] for d in c.get("/api/debates").json()] == [did]


def test_two_servers_share_work_and_limits(client):
    """Two copies of the server see each other's work in progress, as they must on Vercel."""
    c, mock, S = client
    d = debate(c); url = f"/api/debates/{d['id']}/text-turn"; n = len(mock.calls)
    ticket = S.st.start(d["id"])                                     # another copy is answering this debate
    assert S.st.start(d["id"]) is None and c.post(url, json=dict(text="my point")).status_code == 409 and len(mock.calls) == n
    S.st.finish(d["id"], ticket - 1); assert S.st.start(d["id"]) is None       # only the holder can let go
    S.st.finish(d["id"], ticket); assert c.post(url, json=dict(text="my point")).status_code == 200
    S.st.start("crashed", -1); assert S.st.start("crashed")          # a dead holder does not block for ever


def test_a_server_that_cannot_start_says_why(monkeypatch, tmp_path):
    import sys
    monkeypatch.setenv("VERCEL", "1"); monkeypatch.setenv("MIRROR_DATA", str(tmp_path))
    for url, why in (("", "not set"), ("postgresql://u:hush@dpg-x-a/db", "internal"), ("psql hush", "must start")):
        monkeypatch.setenv("DATABASE_URL", url)
        for m in ("mirror.server", "api.index"): sys.modules.pop(m, None)
        import api.index as I
        r = TestClient(I.app).post("/api/auth/login")
        assert r.status_code == 503 and why in r.json()["detail"] and "hush" not in r.text
    for m in ("mirror.server", "api.index"): sys.modules.pop(m, None)
