"""A response cache on disk, for development and evaluation runs only (brief Section 3.2).

Re-running the evaluation should not spend free-tier quota on questions it has
already asked. The cache is switched on only by ``OLUSO_LLM_CACHE=true``: never
in the public demo or Pilot Mode, where a cached prompt could hold what a
visitor typed. Files live under ``.cache/llm/`` (git-ignored).
"""

from __future__ import annotations

from pathlib import Path

from oluso.core.models import LLMResult


class DiskResponseCache:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> LLMResult | None:
        path = self._path(key)
        if not path.is_file():
            return None
        return LLMResult.model_validate_json(path.read_text(encoding="utf-8"))

    def put(self, key: str, result: LLMResult) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(), encoding="utf-8")
