"""Checks on uploaded audio. Only plain PCM WAV is accepted for the voice sample."""
import io
import wave

MAX_VOICE_BYTES = 2 * 1024 * 1024      # the product rule: under 2 MB
MAX_VOICE_SEC = 15.0                   # and at most 15 s (Sarvam recommends 10-15 s)
MIN_VOICE_SEC = 5.0                    # shorter samples clone badly
MAX_TURN_SEC = 60.0                    # a turn; sent to Saaras in pieces of at most CHUNK_SEC
CHUNK_SEC = 29.0                       # Saaras REST accepts up to 30 s per request


class BadAudio(ValueError):
    pass


def wav_info(data):
    try:
        with wave.open(io.BytesIO(data)) as w:
            n, sr, ch, width = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
    except (wave.Error, EOFError):
        raise BadAudio("Not a WAV file we can read. Export it as WAV (PCM).") from None
    if sr <= 0 or n <= 0: raise BadAudio("The WAV file is empty.")
    return dict(seconds=round(n / sr, 2), rate=sr, channels=ch, bits=8 * width, bytes=len(data))


def check_voice(data):
    if len(data) > MAX_VOICE_BYTES:
        raise BadAudio(f"Too big: {len(data) / 1048576:.1f} MB. It must be under 2 MB.")
    info = wav_info(data)
    if info["seconds"] > MAX_VOICE_SEC + 0.05:
        raise BadAudio(f"Too long: {info['seconds']:.1f} s. Trim it to 15 s or less.")
    if info["seconds"] < MIN_VOICE_SEC:
        raise BadAudio(f"Too short: {info['seconds']:.1f} s. Record at least {MIN_VOICE_SEC:.0f} s.")
    return info


def check_turn(data):
    info = wav_info(data)
    if info["seconds"] > MAX_TURN_SEC + 0.05:
        raise BadAudio(f"Your turn was {info['seconds']:.0f} s. Keep it under {MAX_TURN_SEC:.0f} s.")
    if info["seconds"] < 0.5: raise BadAudio("Nothing recorded.")
    return info


def split_wav(data, max_sec=CHUNK_SEC):
    """Cut a WAV into pieces of at most max_sec, each a valid WAV."""
    with wave.open(io.BytesIO(data)) as w:
        p = w.getparams(); frames = w.readframes(w.getnframes())
    step = int(max_sec * p.framerate) * p.sampwidth * p.nchannels
    out = []
    for i in range(0, len(frames), step):
        b = io.BytesIO()
        with wave.open(b, "wb") as o:
            o.setnchannels(p.nchannels); o.setsampwidth(p.sampwidth); o.setframerate(p.framerate)
            o.writeframes(frames[i:i + step])
        out.append(b.getvalue())
    return out
