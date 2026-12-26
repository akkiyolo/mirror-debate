"""SQLite: voices, debates, turns, and a log of every paid call for the spending cap."""
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS voices (id TEXT PRIMARY KEY, sarvam_id TEXT, name TEXT, language TEXT,
  seconds REAL, is_mock INTEGER, created REAL, deleted REAL);
CREATE TABLE IF NOT EXISTS debates (id TEXT PRIMARY KEY, voice_id TEXT, topic TEXT, side TEXT, language TEXT,
  rounds INTEGER, difficulty TEXT, is_mock INTEGER, status TEXT, coach TEXT, created REAL);
CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY AUTOINCREMENT, debate_id TEXT, n INTEGER, who TEXT,
  text TEXT, audio_file TEXT, seconds REAL, created REAL);
CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY AUTOINCREMENT, debate_id TEXT, kind TEXT,
  units REAL, inr REAL, is_mock INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS drills (id INTEGER PRIMARY KEY AUTOINCREMENT, debate_id TEXT, moment INTEGER,
  said TEXT, before INTEGER, after INTEGER, feedback TEXT, created REAL);
"""
# columns added after the first release: (table, column, type)
ADDED = [("voices", "owner", "TEXT"), ("debates", "owner", "TEXT"), ("debates", "focus", "TEXT"), ("debates", "stances", "TEXT"),
         ("turns", "wait_ms", "INTEGER"), ("calls", "owner", "TEXT"), ("calls", "ms", "INTEGER")]


class _Locked:
    """One connection shared by the server's worker threads; every statement takes the lock."""
    def __init__(self, path):
        self.c = sqlite3.connect(path, check_same_thread=False); self.c.row_factory = sqlite3.Row
        self.lock = threading.RLock()

    def rows(self, q, p=()):
        with self.lock: return [dict(r) for r in self.c.execute(q, p).fetchall()]

    def write(self, *statements):
        """Run all statements as one transaction: either every one is saved or none is."""
        with self.lock, self.c:
            for q, p in statements: self.c.execute(q, p)


class Store:
    def __init__(self, path="data/mirror.sqlite"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = _Locked(path)
        self.db.c.executescript(SCHEMA)
        for table, col, kind in ADDED:
            if col not in {r["name"] for r in self.db.rows(f"PRAGMA table_info({table})")}:
                self.db.write((f"ALTER TABLE {table} ADD COLUMN {col} {kind}", ()))

    def _one(self, q, p):
        r = self.db.rows(q, p)
        return r[0] if r else None

    # voices
    def add_voice(self, sarvam_id, name, language, seconds, is_mock, owner=None):
        vid = uuid.uuid4().hex[:12]
        self.db.write(("INSERT INTO voices (id, sarvam_id, name, language, seconds, is_mock, created, owner) "
                       "VALUES (?,?,?,?,?,?,?,?)",
                       (vid, sarvam_id, name, language, seconds, int(is_mock), time.time(), owner)))
        return vid

    def voice(self, vid):
        return self._one("SELECT * FROM voices WHERE id=?", (vid,))

    def voices(self, is_mock):
        return self.db.rows("SELECT * FROM voices WHERE deleted IS NULL AND is_mock=? ORDER BY created DESC", (int(is_mock),))

    def mark_deleted(self, vid):
        """Forget the voice and every clip spoken in it."""
        self.db.write(("UPDATE voices SET deleted=?, sarvam_id=NULL WHERE id=?", (time.time(), vid)),
                      ("UPDATE turns SET audio_file=NULL WHERE debate_id IN (SELECT id FROM debates WHERE voice_id=?)", (vid,)))

    def voice_debates(self, vid):
        return [r["id"] for r in self.db.rows("SELECT id FROM debates WHERE voice_id=?", (vid,))]

    # debates
    def add_debate(self, voice_id, topic, side, language, rounds, difficulty, is_mock, owner=None, focus=None):
        did = uuid.uuid4().hex[:12]
        self.db.write(("INSERT INTO debates (id, voice_id, topic, side, language, rounds, difficulty, is_mock, status, "
                       "created, owner, focus) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (did, voice_id, topic, side, language, rounds, difficulty, int(is_mock), "live", time.time(),
                        owner, focus)))
        return did

    def debate(self, did):
        d = self._one("SELECT * FROM debates WHERE id=?", (did,))
        for k in ("coach", "stances"):
            if d and d[k]: d[k] = json.loads(d[k])
        return d

    def set_debate(self, did, **kw):
        for k in ("coach", "stances"):
            if k in kw: kw[k] = json.dumps(kw[k], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in kw)
        self.db.write((f"UPDATE debates SET {sets} WHERE id=?", (*kw.values(), did)))

    def debates(self):
        rows = self.db.rows("SELECT id, topic, side, language, status, is_mock, created, owner, coach "
                            "FROM debates ORDER BY created DESC")
        for r in rows: r["scores"] = json.loads(r.pop("coach") or "{}").get("scores")
        return rows

    # turns
    def add_exchange(self, did, text, seconds, reply, audio_file, reply_seconds, wait_ms, done):
        """The user's turn and the opponent's answer are saved together, so a failed answer never uses up a round."""
        n, now = len(self.turns(did)) + 1, time.time()
        q = "INSERT INTO turns (debate_id, n, who, text, audio_file, seconds, created, wait_ms) VALUES (?,?,?,?,?,?,?,?)"
        self.db.write((q, (did, n, "user", text, None, seconds, now, None)),
                      (q, (did, n + 1, "opponent", reply, audio_file, reply_seconds, now, wait_ms)),
                      *([("UPDATE debates SET status='done' WHERE id=?", (did,))] if done else []))

    def turns(self, did):
        return self.db.rows("SELECT * FROM turns WHERE debate_id=? ORDER BY id", (did,))

    # drills: a weak line, said again
    def add_drill(self, did, moment, said, before, after, feedback):
        self.db.write(("INSERT INTO drills (debate_id, moment, said, before, after, feedback, created) VALUES (?,?,?,?,?,?,?)",
                       (did, moment, said, before, after, feedback, time.time())))

    def drills(self, did):
        return self.db.rows("SELECT moment, said, before, after, feedback FROM drills WHERE debate_id=? ORDER BY id", (did,))

    # spending
    def log_call(self, did, kind, units, inr, is_mock, owner=None, ms=None):
        self.db.write(("INSERT INTO calls (debate_id, kind, units, inr, is_mock, created, owner, ms) VALUES (?,?,?,?,?,?,?,?)",
                       (did, kind, units, inr, int(is_mock), time.time(), owner, ms)))

    def spent(self, did=None, owner=None):
        q, p = "SELECT COALESCE(SUM(inr), 0) AS s FROM calls WHERE is_mock=0", ()
        if did: q, p = q + " AND debate_id=?", (*p, did)
        if owner: q, p = q + " AND owner=?", (*p, owner)
        return self.db.rows(q, p)[0]["s"]
