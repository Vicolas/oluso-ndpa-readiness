"""Per-session state held in this process's memory only (brief Section 4.2).

Nothing is written to disk. A Streamlit session keeps its own id; when the
session ends or the user presses "delete session", ``wipe`` drops everything.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any


class InMemorySessionStore:
    def __init__(self) -> None:
        self._data: dict[str, dict[str, Any]] = defaultdict(dict)

    def get(self, session_id: str, key: str) -> Any:
        return self._data.get(session_id, {}).get(key)

    def set(self, session_id: str, key: str, value: Any) -> None:
        self._data[session_id][key] = value

    def wipe(self, session_id: str) -> None:
        self._data.pop(session_id, None)
