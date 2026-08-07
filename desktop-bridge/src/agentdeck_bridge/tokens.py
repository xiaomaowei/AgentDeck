"""Codex session conversation token reader."""

from __future__ import annotations

import json
from pathlib import Path

SESSIONS_ROOT = Path.home() / ".codex" / "sessions"


class CodexTokenReader:
    def __init__(self, sessions_root: Path | None = None) -> None:
        self.sessions_root = sessions_root or SESSIONS_ROOT
        self._path_cache: dict[str, Path] = {}
        self._token_cache: dict[str, tuple[float, int, int | None]] = {}

    def get_conversation_tokens(self, session_id: str) -> int | None:
        if not session_id or session_id == "unknown":
            return None

        path = self._find_session_file(session_id)
        if path is None or not path.exists():
            return None

        try:
            stat = path.stat()
            mtime = stat.st_mtime
            size = stat.st_size
        except OSError:
            return None

        cached = self._token_cache.get(session_id)
        if cached is not None:
            c_mtime, c_size, c_tokens = cached
            if c_mtime == mtime and c_size == size:
                return c_tokens

        tokens = self._read_latest_token_count(path)
        self._token_cache[session_id] = (mtime, size, tokens)
        return tokens

    def _find_session_file(self, session_id: str) -> Path | None:
        cached_path = self._path_cache.get(session_id)
        if cached_path is not None and cached_path.exists():
            return cached_path

        if not self.sessions_root.exists():
            return None

        # Search for rollout-*-{session_id}.jsonl
        pattern = f"*/*/*/rollout-*-{session_id}.jsonl"
        matches = list(self.sessions_root.glob(pattern))
        if not matches:
            pattern_fallback = f"**/rollout-*-{session_id}.jsonl"
            matches = list(self.sessions_root.glob(pattern_fallback))

        if matches:
            path = matches[0]
            self._path_cache[session_id] = path
            return path
        return None

    @staticmethod
    def _read_latest_token_count(path: Path, chunk_size: int = 8192) -> int | None:
        try:
            file_size = path.stat().st_size
            if file_size == 0:
                return None

            with path.open("rb") as f:
                pos = file_size
                tail_bytes = b""

                while pos > 0:
                    read_size = min(chunk_size, pos)
                    pos -= read_size
                    f.seek(pos)
                    chunk = f.read(read_size)
                    data = chunk + tail_bytes
                    parts = data.split(b"\n")

                    if pos > 0:
                        tail_bytes = parts[0]
                        lines_to_check = parts[1:]
                    else:
                        tail_bytes = b""
                        lines_to_check = parts

                    for raw_line in reversed(lines_to_check):
                        line = raw_line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line.decode("utf-8", errors="ignore"))
                        except Exception:
                            continue
                        if not isinstance(record, dict):
                            continue

                        payload = record.get("payload")
                        if not isinstance(payload, dict):
                            payload = record
                        if payload.get("type") == "token_count":
                            info = payload.get("info")
                            if isinstance(info, dict):
                                total_usage = info.get("total_token_usage")
                                if isinstance(total_usage, dict):
                                    tokens = total_usage.get("total_tokens")
                                    if isinstance(tokens, int) and tokens >= 0:
                                        return tokens
                                    if isinstance(tokens, float) and tokens >= 0:
                                        return int(tokens)
        except Exception:
            return None
        return None
