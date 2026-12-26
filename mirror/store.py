"""Accounts, voices, debates, clips, and a log of every paid call for the spending cap.

Postgres when a database address is given (a deployed server), otherwise one SQLite file."""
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
CREATE TABLE IF NOT EXISTS clips (id TEXT PRIMARY KEY, debate_id TEXT, wav BLOB);
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, name TEXT UNIQUE, password TEXT, created REAL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS busy (id TEXT PRIMARY KEY, until REAL);
CREATE TABLE IF NOT EXISTS tries (id TEXT, at REAL);
CREATE INDEX IF NOT EXISTS tries_id ON tries (id);
CREATE INDEX IF NOT EXISTS turns_debate ON turns (debate_id);
CREATE INDEX IF NOT EXISTS calls_debate ON calls (debate_id);
"""
# columns added after the first release: (table, column, type)
ADDED = [("voices", "owner", "TEXT"), ("debates", "owner", "TEXT"), ("debates", "focus", "TEXT"), ("debates", "stances", "TEXT"),
         ("turns", "wait_ms", "INTEGER"), ("calls", "owner", "TEXT"), ("calls", "ms", "INTEGER")]


class _Sqlite:
    """One connection shared by the server's worker threads; every statement takes the lock."""
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(path, check_same_thread=False); self.c.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.c.executescript(SCHEMA)
        for table, col, kind in ADDED:
            if col not in {r["name"] for r in self.rows(f"PRAGMA table_info({table})")}:
                self.write((f"ALTER TABLE {table} ADD COLUMN {col} {kind}", ()))
        self.write(("DELETE FROM busy", ()))              # one process: whatever was running died with the last one

    def rows(self, q, p=()):
        with self.lock: return [dict(r) for r in self.c.execute(q, p).fetchall()]

    def write(self, *statements):
        """Run all statements as one transaction: either every one is saved or none is.
        Returns how many rows the last one changed."""
        with self.lock, self.c:
            for q, p in statements: n = self.c.execute(q, p).rowcount
            return n


class _Postgres:
    """The same two methods on a small pool. The statements use ? marks and only SQL that both databases know."""
    def __init__(self, url, size=4):
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        self.pool = ConnectionPool(url, min_size=0, max_size=size, timeout=20, open=True, check=ConnectionPool.check_connection,
                                   kwargs=dict(row_factory=dict_row, connect_timeout=5, autocommit=True))
        schema = SCHEMA
        for a, b in (("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"), (" REAL", " DOUBLE PRECISION"), (" BLOB", " BYTEA")):
            schema = schema.replace(a, b)
        schema += "".join(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS {c} {k};\n" for t, c, k in ADDED)
        # several servers can start at once; the lock lets one of them make the tables
        with self.pool.connection() as c: c.execute("SELECT pg_advisory_xact_lock(7203);\n" + schema)

    def rows(self, q, p=()):
        with self.pool.connection() as c: return c.execute(q.replace("?", "%s"), p).fetchall()

    def write(self, *statements):
        with self.pool.connection() as c, c.transaction():
            for q, p in statements: n = c.execute(q.replace("?", "%s"), p).rowcount
            return n


class NameTaken(Exception): pass


class Store:
    def __init__(self, path="data/mirror.sqlite", url=None, pool=4):
        self.db = _Postgres(url, pool) if url else _Sqlite(path)

    def _one(self, q, p):
        r = self.db.rows(q, p)
        return r[0] if r else None

    # accounts
    def add_user(self, name, password):
        uid = "u" + uuid.uuid4().hex
        try:
            self.db.write(("INSERT INTO users (id, name, password, created) VALUES (?,?,?,?)", (uid, name, password, time.time())))
        except Exception:
            if self.user(name): raise NameTaken()
            raise
        return uid

    def user(self, name):
        return self._one("SELECT * FROM users WHERE name=?", (name,))

    def add_session(self, token, uid, expires):
        self.db.write(("DELETE FROM sessions WHERE expires<?", (time.time(),)),
                      ("INSERT INTO sessions (token, user_id, expires) VALUES (?,?,?)", (token, uid, expires)))

    def session_user(self, token):
        return self._one("SELECT u.id, u.name FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?",
                         (token, time.time()))

    def end_session(self, token):
        self.db.write(("DELETE FROM sessions WHERE token=?", (token,)))

    def claim(self, old, uid):
        """Give what a browser made before accounts existed to the account it just made."""
        self.db.write(*[(f"UPDATE {t} SET owner=? WHERE owner=?", (uid, old)) for t in ("voices", "debates", "calls")])

    # shared by every server process: work in progress, and how often something was tried
    def start(self, key, seconds=180):
        """Claim key. Returns a ticket, or None if someone holds it; a crashed holder loses it after `seconds`."""
        now = time.time(); until = now + seconds
        n = self.db.write(("INSERT INTO busy (id, until) VALUES (?,?) ON CONFLICT (id) DO UPDATE SET until=excluded.until "
                           "WHERE busy.until<?", (key, until, now)))
        return until if n == 1 else None

    def finish(self, key, ticket):
        self.db.write(("DELETE FROM busy WHERE id=? AND until=?", (key, ticket)))

    def tried_too_often(self, key, most, window):
        now = time.time()
        if self.db.rows("SELECT COUNT(*) AS n FROM tries WHERE id=? AND at>?", (key, now - window))[0]["n"] >= most: return True
        self.db.write(("DELETE FROM tries WHERE at<?", (now - 3600,)), ("INSERT INTO tries (id, at) VALUES (?,?)", (key, now)))
        return False

    def forget_tries(self, *keys):
        self.db.write(*[("DELETE FROM tries WHERE id=?", (k,)) for k in keys])

    # clips
    def save_clip(self, cid, did, wav):
        self.db.write(("DELETE FROM clips WHERE id=?", (cid,)), ("INSERT INTO clips (id, debate_id, wav) VALUES (?,?,?)", (cid, did, wav)))

    def clip(self, cid):
        r = self._one("SELECT wav FROM clips WHERE id=?", (cid,))
        return bytes(r["wav"]) if r else None

    def has_clip(self, cid):
        return bool(self._one("SELECT id FROM clips WHERE id=?", (cid,)))

    # voices
    def add_voice(self, sarvam_id, name, language, seconds, is_mock, owner=None):
        vid = uuid.uuid4().hex[:12]
        self.db.write(("INSERT INTO voices (id, sarvam_id, name, language, seconds, is_mock, created, owner) "
                       "VALUES (?,?,?,?,?,?,?,?)",
                       (vid, sarvam_id, name, language, seconds, int(is_mock), time.time(), owner)))
        return vid

    def voice(self, vid):
        return self._one("SELECT * FROM voices WHERE id=?", (vid,))

    def voices(self, is_mock, owner):
        return self.db.rows("SELECT * FROM voices WHERE deleted IS NULL AND is_mock=? AND owner=? ORDER BY created DESC", (int(is_mock), owner))

    def mark_deleted(self, vid):
        """Forget the voice and every clip spoken in it."""
        self.db.write(("UPDATE voices SET deleted=?, sarvam_id=NULL WHERE id=?", (time.time(), vid)),
                      ("DELETE FROM clips WHERE debate_id IN (SELECT id FROM debates WHERE voice_id=?)", (vid,)),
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

    def debates(self, is_mock, owner):
        rows = self.db.rows("SELECT id, topic, side, language, status, is_mock, created, coach "
                            "FROM debates WHERE is_mock=? AND owner=? ORDER BY created DESC", (int(is_mock), owner))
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
