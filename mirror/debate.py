"""The opponent, the coach, and the spending cap."""
import json
import os
import re
import unicodedata

# Public Sarvam prices (docs, read 25 Dec 2026), INR excluding GST.
INR_PER_1000_CLONE_CHARS = 2.0
INR_PER_STT_MIN = 0.49
INR_PER_M_IN, INR_PER_M_OUT = 10.0, 25.0          # Sarvam 105B, introductory
DEBATE_CAP_INR = float(os.environ.get("MIRROR_DEBATE_CAP_INR", "20"))
TOTAL_CAP_INR = float(os.environ.get("MIRROR_TOTAL_CAP_INR", "300"))
SESSION_CAP_INR = float(os.environ.get("MIRROR_SESSION_CAP_INR", "40"))      # one browser, all its debates
REPLY_CHARS = 380        # about 25 s of speech; also keeps each clone request far under 1000 chars

# Languages that voice cloning, Saaras and Sarvam 105B all support. Voice cloning wants od-IN for Odia, not or-IN.
LANGS = {"hinglish": "hi-IN", "hindi": "hi-IN", "english": "en-IN", "bengali": "bn-IN", "tamil": "ta-IN", "telugu": "te-IN",
         "kannada": "kn-IN", "malayalam": "ml-IN", "marathi": "mr-IN", "gujarati": "gu-IN", "punjabi": "pa-IN", "odia": "od-IN"}
STYLE = {
    "friendly": "Be warm and encouraging, but still disagree clearly.",
    "sharp": "Be crisp and confident. Point out weak spots directly.",
    "ruthless": "Be relentless: attack the weakest assumption in every point, never concede, stay respectful.",
}
SCRIPT = {
    "hinglish": "Speak natural Hinglish, the way urban Indians talk: Hindi words in Devanagari script, English words in Latin script.",
    "hindi": "Speak simple spoken Hindi in Devanagari script.",
    "english": "Speak clear Indian English.",
    **{k: f"Speak simple, everyday spoken {k.title()}, always in {script} script, whatever language the topic is written in."
       for k, script in dict(bengali="Bengali", tamil="Tamil", telugu="Telugu", kannada="Kannada", malayalam="Malayalam",
                             marathi="Devanagari", gujarati="Gujarati", punjabi="Gurmukhi", odia="Odia").items()},
}


# What the opponent presses on, chosen from the weakest score in the user's last coached debate.
FOCUS = {
    "clarity": "The user is practising clarity: if their point is vague, ask what exactly they mean.",
    "evidence": "The user is practising evidence: ask for a concrete example or proof whenever a claim has none.",
    "rebuttal": "The user is practising rebuttal: end with one pointed challenge they must answer directly.",
    "logic": "The user is practising logic: expose the hidden assumption or gap in their reasoning.",
}


def stance_messages(topic):
    """Each side of the motion as one plain claim. Models lose track of FOR / AGAINST on motions with
    'banned' or 'shouldn't' in them; a claim like 'Schools should keep giving homework' is hard to misread."""
    sys = ("Write the two sides of a debate motion as plain claims. \"for\" is what someone who agrees with the motion believes; "
           "\"against\" is what someone who disagrees believes. Each is one short English sentence naming what that side wants, "
           "without the words 'motion', 'for' or 'against'. Example, motion \"Should zoos be closed?\": "
           "{\"for\": \"Zoos are harmful and should be closed.\", \"against\": \"Zoos are valuable and should stay open.\"}. "
           "If the motion is a question, 'for' answers yes. If it is a choice between two things, 'for' prefers the first. "
           "Return strict JSON only.")
    return [dict(role="system", content=sys), dict(role="user", content=f"Motion: \"{topic}\"")]


def parse_stances(text):
    j = _json(text)
    return {k: str(j[k]).strip()[:200] for k in ("for", "against")}


def claims(d):
    """(what the user believes, what the opponent believes)"""
    s = d.get("stances") or {"for": f"Yes: {d['topic']}", "against": f"No, the opposite of: {d['topic']}"}
    return (s["for"], s["against"]) if d["side"] == "for" else (s["against"], s["for"])


def opponent_messages(d, turns):
    user, me = claims(d)
    sys = (f"You are the user's debate opponent. Topic: \"{d['topic']}\".\n"
           f"YOU BELIEVE: {me}\nTHE USER BELIEVES: {user}\n"
           f"Every sentence must support what YOU believe. {STYLE[d['difficulty']]} {SCRIPT[d['language']]} "
           f"Each reply: answer the user's last point first, then add at most one new argument. "
           f"Spoken words only: no lists, no markdown, no stage directions. At most {REPLY_CHARS} characters. "
           f"Never claim made-up statistics as fact; say 'for example' when giving an illustration. "
           f"{FOCUS.get(d.get('focus'), '')}")
    msgs = [dict(role="system", content=sys)]
    for t in turns:
        msgs.append(dict(role="user" if t["who"] == "user" else "assistant", content=t["text"]))
    if turns:
        msgs[-1]["content"] += f"\n\n(Reply to me now. Remember, you believe: {me} Give reasons only for that.)"
    return msgs


# "80%" and "80 percent" in every language of LANGS; \d matches the digits of all their scripts.
# Bengali, Kannada and Odia can also put the word first.
_AFTER = "%|per\\s?cent|प्रतिशत|फ़ीसदी|फीसदी|टक्के|टक्क्या|শতাংশ|சதவீத|சதவிகித|விழுக்காடு|శాతం|ಪ್ರತಿಶತ|ശതമാന|ટકા|ਪ੍ਰਤੀਸ਼ਤ|ਫ਼ੀਸਦੀ|ਫੀਸਦੀ|ପ୍ରତିଶତ"
_BEFORE = "শতকরা|ಶೇಕಡಾ|ಶೇಕಡ|ಶೇ|ଶତକଡ଼ା"
STAT = re.compile(unicodedata.normalize("NFC", rf"(?:{_BEFORE})\.?\s*\d[\d.,]*|\d[\d.,]*\s*(?:{_AFTER})"), re.I)


def invented_stats(reply, turns):
    """Percentages in the reply that nobody in the debate has said. The prompt forbids them; the model still slips."""
    said = unicodedata.normalize("NFC", " ".join(t["text"] for t in turns))
    return [x for x in STAT.findall(unicodedata.normalize("NFC", reply)) if x not in said]


def drop_stats(reply, turns):
    reply = re.sub(r"ಶೇ\.\s*(?=\d)", "ಶೇಕಡಾ ", reply)          # an abbreviation, not the end of a sentence
    parts = re.findall(r"[^।?!.]+(?:\.(?=\d)[^।?!.]+)*[।?!.]*", reply)
    return "".join(p for p in parts if not invented_stats(p, turns)).strip()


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
           "\"why\": one short sentence on what works or is missing}], "
           "\"practise\": [three short tips]. "
           f"Write verdict, why and practise in the user's language. {SCRIPT[d['language']]} "
           "Be specific and honest; quote the user exactly, never the opponent.")
    user = f"Motion: {d['topic']}\nThe USER argues: {claims(d)[0]}\nThe OPPONENT argues: {claims(d)[1]}\nLanguage: {d['language']}\n\n" + "\n".join(lines)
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
        if isinstance(x, str):                 # 105B sometimes sends each moment as a JSON string
            try: x = json.loads(x)
            except ValueError: continue
        q = _plain(str(x.get("quote") or "")) if isinstance(x, dict) else ""
        n = next((n for n, t in said if q and q in t), None)
        if n is None or q in seen: continue
        seen.add(q)
        moments.append(dict(turn=n, quote=str(x["quote"]).strip().strip('"'), tag=str(x.get("tag") or "unclear"),
                            why=str(x.get("why") or ""), better=""))
    return dict(scores={k: _score(s[k]) for k in COACH_KEYS}, moments=moments[:5],
                practise=[str(x) for x in j.get("practise") or []][:3], verdict=str(j.get("verdict", "")),
                winner=j.get("winner") if j.get("winner") in ("user", "opponent", "draw") else "draw")


def rewrite_messages(d, m):
    """One weak line, rewritten to say aloud. The opponent's words are left out on purpose: with them in the
    prompt the model drifted into arguing the opponent's side."""
    user, other = claims(d)
    sys = (f"You are a debater. Topic: \"{d['topic']}\".\nYOU BELIEVE: {user}\nYour opponent believes: {other}\n"
           "You will get a line you said earlier and what was weak about it. Say the same idea again, stronger: one clear claim "
           "that supports what YOU believe, then one everyday example that proves it. "
           "Never say anything that helps the other side. No statistics and no made-up personal stories; give an imagined example. Two short spoken sentences, at most 220 characters, "
           f"and nothing else. {SCRIPT[d['language']]}")
    return [dict(role="system", content=sys),
            dict(role="user", content=f"My line: {m['quote']}\nWhat was weak: {m['tag']}. {m['why']}")]


def drill_messages(d, moment, said, before=None):
    sys = ("You are a debate coach. A learner said a line in a debate, got feedback, and has now said it again. "
           "Score both attempts for this debate on the same strict 0-10 scale: clear claim, a reason or example, "
           "and fit with their side. If the new attempt is not better, or is off topic, say so and score it that way. "
           "Return strict JSON only: {\"before\": 0-10, \"after\": 0-10, "
           "\"feedback\": one or two short sentences to the learner, naming what improved and the next fix}. "
           f"Write the feedback in the learner's language. {SCRIPT[d['language']]}")
    user = (f"Motion: {d['topic']}\nThe learner argues: {claims(d)[0]}\nCoach's note: {moment['tag']}. {moment.get('why', '')}\n"
            f"FIRST ATTEMPT{f' (already scored {before})' if before is not None else ''}: {moment['quote']}\nNEW ATTEMPT: {said}")
    return [dict(role="system", content=sys), dict(role="user", content=user)]


def parse_drill(text):
    j = _json(text)
    return dict(before=_score(j["before"]), after=_score(j["after"]), feedback=str(j.get("feedback", "")))


def chat_cost(messages, reply, extra=0):
    chars_in = sum(len(m["content"]) for m in messages)
    # ~3 characters per token for mixed Hindi/English is a safe over-estimate of tokens
    # (the reasoning model's hidden thinking is not in the reply, so `extra` adds room for it)
    return chars_in / 3 / 1e6 * INR_PER_M_IN + extra * INR_PER_M_OUT / 1e6 + len(reply) / 3 / 1e6 * INR_PER_M_OUT
