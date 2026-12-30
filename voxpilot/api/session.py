"""Server-controlled anonymous session and call ownership."""

from secrets import token_urlsafe
from threading import RLock

COOKIE = "voxpilot_session"


class SessionError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


class Sessions:
    def __init__(self, max_sessions=256, max_calls=16):
        self.max_sessions, self.max_calls = max_sessions, max_calls
        self._sessions = {}
        self._lock = RLock()

    def verify(self, token):
        with self._lock:
            if token is None or token not in self._sessions:
                raise SessionError(401, "NO_SESSION", "Start a new local simulation session.")
            return token

    def open_call(self, token, language, create):
        with self._lock:
            fresh = token is None
            if fresh:
                if len(self._sessions) >= self.max_sessions:
                    raise SessionError(429, "SESSION_LIMIT", "Local session limit reached.")
                token = token_urlsafe(32)
                self._sessions[token] = {}
            else:
                self.verify(token)
            if len(self._sessions[token]) >= self.max_calls:
                raise SessionError(429, "CALL_LIMIT", "Local call limit reached.")
            try:
                result = create(language)
            except Exception:
                if fresh:
                    self._sessions.pop(token, None)
                raise
            self._sessions[token][result["call_id"]] = language
            return token, result

    def ownership(self, token, call_id):
        with self._lock:
            token = self.verify(token)
            language = self._sessions[token].get(call_id)
            if language is None:
                raise SessionError(404, "CALL_NOT_FOUND", "Call not in this session.")
            return language
