"""SQLite: voices, debates, turns, and a log of every paid call for the spending cap."""
import json
import sqlite3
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
"""


class Store:
    def __init__(self, path="data/mirror.sqlite"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def _one(self, q, p):
        r = self.db.execute(q, p).fetchone()
        return dict(r) if r else None

    # voices
    def add_voice(self, sarvam_id, name, language, seconds, is_mock):
        vid = uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO voices VALUES (?,?,?,?,?,?,?,NULL)",
                        (vid, sarvam_id, name, language, seconds, int(is_mock), time.time()))
        self.db.commit()
        return vid

    def voice(self, vid):
        return self._one("SELECT * FROM voices WHERE id=?", (vid,))

    def mark_deleted(self, vid):
        self.db.execute("UPDATE voices SET deleted=?, sarvam_id=NULL WHERE id=?", (time.time(), vid)); self.db.commit()

    # debates
    def add_debate(self, voice_id, topic, side, language, rounds, difficulty, is_mock):
        did = uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO debates VALUES (?,?,?,?,?,?,?,?,?,NULL,?)",
                        (did, voice_id, topic, side, language, rounds, difficulty, int(is_mock), "live", time.time()))
        self.db.commit()
        return did

    def debate(self, did):
        d = self._one("SELECT * FROM debates WHERE id=?", (did,))
        if d and d["coach"]: d["coach"] = json.loads(d["coach"])
        return d

    def set_debate(self, did, **kw):
        if "coach" in kw: kw["coach"] = json.dumps(kw["coach"], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in kw)
        self.db.execute(f"UPDATE debates SET {sets} WHERE id=?", (*kw.values(), did)); self.db.commit()

    def debates(self):
        return [dict(r) for r in self.db.execute("SELECT id, topic, side, language, status, is_mock, created "
                                                 "FROM debates ORDER BY created DESC")]

    # turns
    def add_turn(self, did, n, who, text, audio_file=None, seconds=None):
        self.db.execute("INSERT INTO turns (debate_id, n, who, text, audio_file, seconds, created) VALUES (?,?,?,?,?,?,?)",
                        (did, n, who, text, audio_file, seconds, time.time()))
        self.db.commit()

    def turns(self, did):
        return [dict(r) for r in self.db.execute("SELECT * FROM turns WHERE debate_id=? ORDER BY id", (did,))]

    # spending
    def log_call(self, did, kind, units, inr, is_mock):
        self.db.execute("INSERT INTO calls (debate_id, kind, units, inr, is_mock, created) VALUES (?,?,?,?,?,?)",
                        (did, kind, units, inr, int(is_mock), time.time()))
        self.db.commit()

    def spent(self, did=None):
        q, p = "SELECT COALESCE(SUM(inr), 0) FROM calls WHERE is_mock=0", ()
        if did: q, p = q + " AND debate_id=?", (did,)
        return self.db.execute(q, p).fetchone()[0]
