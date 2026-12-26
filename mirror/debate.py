"""The opponent, the coach, and the spending cap."""
import json
import os
import re

# Public Sarvam prices (docs, read 25 Dec 2026), INR excluding GST.
INR_PER_1000_CLONE_CHARS = 2.0
INR_PER_STT_MIN = 0.49
INR_PER_M_IN, INR_PER_M_OUT = 10.0, 25.0          # Sarvam 105B, introductory
DEBATE_CAP_INR = float(os.environ.get("MIRROR_DEBATE_CAP_INR", "20"))
TOTAL_CAP_INR = float(os.environ.get("MIRROR_TOTAL_CAP_INR", "300"))
SESSION_CAP_INR = float(os.environ.get("MIRROR_SESSION_CAP_INR", "40"))      # one browser, all its debates
REPLY_CHARS = 380        # about 25 s of speech; also keeps each clone request far under 1000 chars

LANGS = {"hinglish": "hi-IN", "hindi": "hi-IN", "english": "en-IN"}
STYLE = {
    "friendly": "Be warm and encouraging, but still disagree clearly.",
    "sharp": "Be crisp and confident. Point out weak spots directly.",
    "ruthless": "Be relentless: attack the weakest assumption in every point, never concede, stay respectful.",
}
SCRIPT = {
    "hinglish": "Speak natural Hinglish, the way urban Indians talk: Hindi words in Devanagari script, English words in Latin script.",
    "hindi": "Speak simple spoken Hindi in Devanagari script.",
    "english": "Speak clear Indian English.",
}


# What the opponent presses on, chosen from the weakest score in the user's last coached debate.
FOCUS = {
    "clarity": "The user is practising clarity: if their point is vague, ask what exactly they mean.",
    "evidence": "The user is practising evidence: ask for a concrete example or proof whenever a claim has none.",
    "rebuttal": "The user is practising rebuttal: end with one pointed challenge they must answer directly.",
    "logic": "The user is practising logic: expose the hidden assumption or gap in their reasoning.",
}


def opponent_messages(d, turns):
    other = "AGAINST" if d["side"] == "for" else "FOR"
    sys = (f"You are the user's debate opponent. Motion: \"{d['topic']}\". The user argues "
           f"{d['side'].upper()}; you argue {other}. {STYLE[d['difficulty']]} {SCRIPT[d['language']]} "
           f"Each reply: answer the user's last point first, then add at most one new argument. "
           f"Spoken words only: no lists, no markdown, no stage directions. At most {REPLY_CHARS} characters. "
           f"Never claim made-up statistics as fact; say 'for example' when giving an illustration. "
           f"{FOCUS.get(d.get('focus'), '')}")
    msgs = [dict(role="system", content=sys)]
    for t in turns:
        msgs.append(dict(role="user" if t["who"] == "user" else "assistant", content=t["text"]))
    return msgs


def trim(text, n=REPLY_CHARS):
    text = re.sub(r"\s+", " ", text).strip().strip('"')
    if len(text) <= n: return text
    cut = max(text.rfind(c, 0, n) for c in "।.?!")
    return text[:cut + 1] if cut > n // 2 else text[:n].rsplit(" ", 1)[0] + "…"


COACH_KEYS = ["clarity", "evidence", "rebuttal", "logic"]


def coach_messages(d, turns):
    lines = [f"{'USER' if t['who'] == 'user' else 'OPPONENT'} (turn {t['n']}): {t['text']}" for t in turns]
    sys = ("You are a debate coach for a learner. Judge ONLY the USER's turns, using the transcript. "
           "Return strict JSON, no prose around it, with keys: "
           "\"scores\": {\"clarity\":0-10,\"evidence\":0-10,\"rebuttal\":0-10,\"logic\":0-10}, "
           "\"verdict\": one sentence, spoken to the user as 'you', on who argued better and why, "
           "\"winner\": \"user\" | \"opponent\" | \"draw\", "
           "\"moments\": 2 to 4 items, each on a different line, [{\"turn\": n, \"quote\": short exact quote copied from a USER turn, "
           "\"tag\": \"strong point\" | \"no evidence\" | \"fallacy: <name>\" | \"ignored rebuttal\" | \"unclear\", "
           "\"why\": one short sentence on what works or is missing, "
           "\"better\": the line itself rewritten the way the user should SAY it in the debate: first person, "
           "for the user's own side, ready to read aloud, under 200 characters, no advice and no invented statistics}], "
           "\"practise\": [three short tips]. "
           f"Write \"better\" like this: {SCRIPT[d['language']]} "
           "Be specific and honest; quote the user exactly.")
    user = f"Motion: {d['topic']}\nUser side: {d['side'].upper()}\nLanguage: {d['language']}\n\n" + "\n".join(lines)
    return [dict(role="system", content=sys), dict(role="user", content=user)]


def _json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m: raise ValueError("no JSON in the answer")
    j = json.loads(m.group(0))
    if not isinstance(j, dict): raise ValueError("not a JSON object")
    return j


def _score(x):
    return max(0, min(10, int(round(float(x)))))


def _plain(t):
    return re.sub(r"[\W_]+", "", t, flags=re.UNICODE).lower()


def parse_coach(text, turns):
    """Read the coach's JSON. A moment is kept only if its quote really is in one of the user's turns."""
    j = _json(text)
    s = j.get("scores") or {}
    if not all(k in s for k in COACH_KEYS): raise ValueError("a score is missing")
    said = [(t["n"], _plain(t["text"])) for t in turns if t["who"] == "user"]
    moments, seen = [], set()
    for x in j.get("moments") or []:
        q = _plain(str(x.get("quote") or "")) if isinstance(x, dict) else ""
        n = next((n for n, t in said if q and q in t), None)
        if n is None or q in seen: continue
        seen.add(q)
        moments.append(dict(turn=n, quote=str(x["quote"]).strip().strip('"'), tag=str(x.get("tag") or "unclear"),
                            why=str(x.get("why") or ""), better=trim(str(x.get("better") or ""), 260)))
    return dict(scores={k: _score(s[k]) for k in COACH_KEYS}, moments=moments[:5],
                practise=[str(x) for x in j.get("practise") or []][:3], verdict=str(j.get("verdict", "")),
                winner=j.get("winner") if j.get("winner") in ("user", "opponent", "draw") else "draw")


def drill_messages(d, moment, said):
    sys = ("You are a debate coach. A learner said a line in a debate, got feedback, and has now said it again. "
           "Score both attempts for this debate on the same strict 0-10 scale: clear claim, a reason or example, "
           "and fit with their side. If the new attempt is not better, or is off topic, say so and score it that way. "
           "Return strict JSON only: {\"before\": 0-10, \"after\": 0-10, "
           "\"feedback\": one or two short sentences to the learner, naming what improved and the next fix}.")
    user = (f"Motion: {d['topic']}\nLearner's side: {d['side'].upper()}\nCoach's note: {moment['tag']}. {moment.get('why', '')}\n"
            f"FIRST ATTEMPT: {moment['quote']}\nNEW ATTEMPT: {said}")
    return [dict(role="system", content=sys), dict(role="user", content=user)]


def parse_drill(text):
    j = _json(text)
    return dict(before=_score(j["before"]), after=_score(j["after"]), feedback=str(j.get("feedback", "")))


def chat_cost(messages, reply):
    chars_in = sum(len(m["content"]) for m in messages)
    # ~3 characters per token for mixed Hindi/English is a safe over-estimate of tokens
    return chars_in / 3 / 1e6 * INR_PER_M_IN + len(reply) / 3 / 1e6 * INR_PER_M_OUT
