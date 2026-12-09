"""Scopes monitoring delivery to a random, HttpOnly browser cookie."""
import re
from uuid import uuid4

from flask import g, request

COOKIE_NAME = "ai_monitor_session"
HEADER_NAME = "X-AI-Monitor-Session"
_TOKEN = re.compile(r"[a-f0-9]{32}\Z")


def register_monitoring_session(app):
    @app.before_request
    def establish_monitoring_session():
        value = request.cookies.get(COOKIE_NAME, "")
        g.ai_monitor_session_id = value if _TOKEN.fullmatch(value) else uuid4().hex
        g.ai_monitor_session_new = not bool(_TOKEN.fullmatch(value))

    @app.after_request
    def persist_monitoring_session(response):
        if getattr(g, "ai_monitor_session_new", False):
            response.set_cookie(
                COOKIE_NAME,
                g.ai_monitor_session_id,
                httponly=True,
                secure=request.is_secure,
                samesite="Lax",
                max_age=60 * 60 * 24 * 30,
                path="/",
            )
        return response


def monitoring_headers():
    value = getattr(g, "ai_monitor_session_id", None)
    return {HEADER_NAME: value} if value else {}
