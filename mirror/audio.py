"""Checks on uploaded audio. Only plain PCM WAV is accepted for the voice sample."""
import io
import wave

MAX_VOICE_BYTES = 2 * 1024 * 1024      # the product rule: under 2 MB
MAX_VOICE_SEC = 15.0                   # and at most 15 s (Sarvam recommends 10-15 s)
MIN_VOICE_SEC = 5.0                    # shorter samples clone badly
MAX_TURN_SEC = 30.0                    # Saaras REST limit per request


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
