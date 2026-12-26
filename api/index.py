"""Vercel runs this file for every /api address. Everywhere else: uvicorn mirror.server:app"""
from mirror.server import app  # noqa: F401
