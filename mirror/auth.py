"""Accounts: a username and a password. Passwords are stored only as salted scrypt hashes, and the login
cookie only as a hash, so a copy of the database lets nobody in."""
import hashlib
import hmac
import secrets
import threading
import time
import unicodedata

DAYS = 30


def clean_name(name):
    """Any script, spaces and signs are fine. Case, extra spaces and invisible characters do not make a new name."""
    name = unicodedata.normalize("NFKC", name)
    return " ".join("".join(c for c in name if c.isspace() or unicodedata.category(c)[0] != "C").split()).lower()


def _scrypt(password, salt): return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


def hash_password(password):
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + _scrypt(password, salt).hex()


NOBODY = hash_password(secrets.token_hex(8))        # checked for unknown names, so they take as long as known ones


def password_ok(password, stored):
    salt, h = (stored or NOBODY).split(":")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), h) and bool(stored)


def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()


class Tries:
    """At most `most` attempts per key in `window` seconds."""
    def __init__(self, most, window): self.most, self.window, self.seen, self.lock = most, window, {}, threading.Lock()

    def blocked(self, key):
        with self.lock:
            now = time.time()
            if len(self.seen) > 5000: self.seen = {k: v for k, v in self.seen.items() if v[-1] > now - self.window}
            recent = [t for t in self.seen.get(key, []) if t > now - self.window]
            if len(recent) >= self.most: return True
            self.seen[key] = recent + [now]
            return False

    def clear(self, key):
        with self.lock: self.seen.pop(key, None)
