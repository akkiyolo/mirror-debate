"""Vercel runs this file for every /api address. Everywhere else: uvicorn mirror.server:app"""
import traceback


def load():
    """The app, or, if it cannot start, a tiny one that says why instead of a bare error 500."""
    try:
        from mirror.server import app
        return app
    except Exception as e:
        traceback.print_exc()                       # full story in the host's private log
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse
        kind = type(e).__name__
        why = str(e) if isinstance(e, (RuntimeError, ImportError)) else (
            "The database did not answer. Check DATABASE_URL." if kind in ("PoolTimeout", "OperationalError") else f"{kind}. See the server log.")
        broken = FastAPI()

        @broken.api_route("/{path:path}", methods=["GET", "POST", "DELETE"])
        def say_why(path: str):
            return JSONResponse(dict(detail=f"The server could not start. {why}"), 503)
        return broken


app = load()
