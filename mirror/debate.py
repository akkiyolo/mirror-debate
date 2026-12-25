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


class CapReached(Exception):
    pass


def opponent_messages(d, turns):
    other = "AGAINST" if d["side"] == "for" else "FOR"
    sys = (f"You are the user's debate opponent. Motion: \"{d['topic']}\". The user argues "
           f"{d['side'].upper()}; you argue {other}. {STYLE[d['difficulty']]} {SCRIPT[d['language']]} "
           f"Each reply: answer the user's last point first, then add at most one new argument. "
           f"Spoken words only: no lists, no markdown, no stage directions. At most {REPLY_CHARS} characters. "
           f"Never claim made-up statistics as fact; say 'for example' when giving an illustration.")
    msgs = [dict(role="system", content=sys)]
    for t in turns:
        msgs.append(dict(role="user" if t["who"] == "user" else "assistant", content=t["text"]))
    return msgs


def opening_messages(d):
    other = "AGAINST" if d["side"] == "for" else "FOR"
    return opponent_messages(d, []) + [dict(role="user", content=
        f"(The user has not spoken yet.) Open the debate for your side, {other}, in at most {REPLY_CHARS} characters.")]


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
           "\"verdict\": one sentence on who argued better and why, "
           "\"winner\": \"user\" | \"opponent\" | \"draw\", "
           "\"moments\": [{\"turn\": n, \"quote\": short exact quote from the user, "
           "\"tag\": \"strong point\" | \"no evidence\" | \"fallacy: <name>\" | \"ignored rebuttal\" | \"unclear\", "
           "\"better\": how to say it better, in the user's language}], "
           "\"practise\": [three short tips]. Be specific and honest; quote the user exactly.")
    user = f"Motion: {d['topic']}\nUser side: {d['side'].upper()}\nLanguage: {d['language']}\n\n" + "\n".join(lines)
    return [dict(role="system", content=sys), dict(role="user", content=user)]


def parse_coach(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m: raise ValueError("coach did not return JSON")
    j = json.loads(m.group(0))
    s = j.get("scores", {})
    j["scores"] = {k: max(0, min(10, int(round(float(s.get(k, 0)))))) for k in COACH_KEYS}
    j["moments"] = [x for x in j.get("moments", []) if isinstance(x, dict) and x.get("quote")][:8]
    j["practise"] = [str(x) for x in j.get("practise", [])][:3]
    j["winner"] = j.get("winner") if j.get("winner") in ("user", "opponent", "draw") else "draw"
    j["verdict"] = str(j.get("verdict", ""))
    return j


def chat_cost(messages, reply):
    chars_in = sum(len(m["content"]) for m in messages)
    # ~3 characters per token for mixed Hindi/English is a safe over-estimate of tokens
    return chars_in / 3 / 1e6 * INR_PER_M_IN + len(reply) / 3 / 1e6 * INR_PER_M_OUT
