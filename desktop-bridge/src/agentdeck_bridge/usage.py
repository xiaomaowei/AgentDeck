"""Local Codex and Antigravity usage snapshots for the idle device screen."""

from __future__ import annotations

import asyncio
import json
import os
import queue
import re
import subprocess
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from time import monotonic
from typing import Any
from urllib.request import Request, urlopen

USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CACHE_SECONDS = 300.0
RETRY_SECONDS = 30.0
ANTIGRAVITY_TIMEOUT_SECONDS = 45.0
USAGE_REFRESH_SECONDS = 300.0
ANSI_ESCAPE_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
WINDOW_RE = re.compile(r"^(weekly|five\s+hour)\s+limit\s+remaining$", re.IGNORECASE)
PERCENT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:\.\d+)?)\s*%")
REMAINING_RE = re.compile(
    r"(?P<percent>\d{1,3}(?:\.\d+)?)\s*%\s*remaining"
    r"(?:\s*(?:·|•|-)?\s*(?P<refresh>.*))?$",
    re.IGNORECASE,
)


class UsageProvider(StrEnum):
    CODEX = "codex"
    ANTIGRAVITY = "antigravity"


@dataclass(frozen=True, slots=True)
class UsageBucket:
    label: str
    remaining_percent: float
    refresh_text: str = ""

    def payload(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "remaining_percent": self.remaining_percent,
            "refresh_text": self.refresh_text,
        }


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    remaining_percent: int
    reset_date: str
    reset_available: int
    provider: str = UsageProvider.CODEX
    model_label: str = ""
    weekly_remaining_percent: int | None = None
    weekly_refresh_text: str = ""
    five_hour_remaining_percent: int | None = None
    five_hour_refresh_text: str = ""
    buckets: tuple[UsageBucket, ...] = ()
    reset_text: str = ""
    gemini_five_hour_remaining_percent: float | None = None
    gemini_five_hour_refresh_text: str = ""
    claude_five_hour_remaining_percent: float | None = None
    claude_five_hour_refresh_text: str = ""


def parse_usage(payload: dict[str, Any]) -> UsageSnapshot | None:
    rate_limit = payload.get("rate_limit")
    if not isinstance(rate_limit, dict):
        return None
    primary_window = rate_limit.get("primary_window")
    if not isinstance(primary_window, dict):
        return None
    used_percent = primary_window.get("used_percent")
    reset_at = primary_window.get("reset_at")
    if not isinstance(used_percent, int) or not isinstance(reset_at, int):
        return None

    reset_credits = payload.get("rate_limit_reset_credits")
    available = 0
    if isinstance(reset_credits, dict):
        available = reset_credits.get("available_count", 0)
    if not isinstance(available, int):
        available = 0

    reset = datetime.fromtimestamp(reset_at, UTC).astimezone()
    remaining = max(0, min(100, 100 - used_percent))
    reset_text = f"{reset.month}/{reset.day} {reset.hour:02d}:{reset.minute:02d}"
    return UsageSnapshot(
        remaining_percent=remaining,
        reset_date=f"{reset.month}/{reset.day}",
        reset_available=max(0, available),
        weekly_remaining_percent=remaining,
        reset_text=reset_text,
    )


MAX_ANTIGRAVITY_OUTPUT_LENGTH = 128 * 1024


def bounded_append(buffer: str, chunk: str, max_length: int = MAX_ANTIGRAVITY_OUTPUT_LENGTH) -> str:
    """Append chunk to buffer while bounding total length to max_length.

    Retains the tail of the buffer when capacity is exceeded. Does not perform
    per-chunk ANSI stripping so cross-chunk escape sequences remain intact.
    """
    combined = buffer + chunk
    if len(combined) <= max_length:
        return combined
    return combined[-max_length:]


def _strip_terminal_control(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text).replace("\r", "")


KNOWN_PROVIDER_HEADINGS = ("GEMINI MODELS", "CLAUDE AND GPT MODELS")


def _is_group_heading(line: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Z0-9 &/+_.-]{2,}", line)) and not WINDOW_RE.match(line)


def _extract_group_heading(line: str) -> str | None:
    if _is_group_heading(line):
        return line
    for heading in KNOWN_PROVIDER_HEADINGS:
        if line.endswith(heading):
            return heading
    return None


_GEMINI_KEYWORDS = re.compile(r"gemini", re.IGNORECASE)
_CLAUDE_KEYWORDS = re.compile(r"claude", re.IGNORECASE)


def _clamp_percent(value: float) -> float:
    clamped = max(0.0, min(100.0, float(value)))
    rounded = round(clamped, 2)
    if rounded.is_integer():
        return float(int(rounded))
    return float(f"{rounded:.2f}".rstrip("0"))


def parse_antigravity_usage(output: str) -> UsageSnapshot | None:
    """Parse the text/ANSI quota view emitted by Antigravity's usage command.

    The parser intentionally accepts the human-readable TUI text rather than
    depending on progress-bar glyphs or terminal width. It retains every
    recognized weekly/five-hour bucket while exposing the first bucket of each
    window as the compact device fields.
    """

    if not isinstance(output, str):
        return None

    buckets: list[UsageBucket] = []
    current_group = "USAGE"
    current_window = ""
    pending_percent: float | None = None
    pending_refresh = ""
    model_label = ""

    def flush_bucket() -> None:
        nonlocal pending_percent, pending_refresh, current_window

        if current_window and pending_percent is not None:
            label = f"{current_group} {current_window}".strip()
            bucket = UsageBucket(label[:64], pending_percent, pending_refresh[:64])
            buckets.append(bucket)

        pending_percent = None
        pending_refresh = ""
        current_window = ""

    for raw_line in _strip_terminal_control(output).splitlines():
        line = raw_line.strip()
        if not line:
            continue

        model_match = re.match(r"Models within this group:\s*(.+)$", line, re.IGNORECASE)
        if model_match and not model_label:
            model_label = model_match.group(1).strip()[:64]
            continue

        window_match = WINDOW_RE.search(line)
        if window_match:
            flush_bucket()
            current_window = "weekly" if window_match.group(1).lower() == "weekly" else "five-hour"
            inline_percent = PERCENT_RE.search(line[window_match.end() :])
            if inline_percent:
                pending_percent = _clamp_percent(float(inline_percent.group(1)))
            continue

        heading = _extract_group_heading(line)
        if heading:
            flush_bucket()
            current_group = heading
            continue

        if not current_window:
            continue

        remaining_match = REMAINING_RE.match(line)
        if remaining_match:
            if pending_percent is None:
                pending_percent = _clamp_percent(float(remaining_match.group("percent")))
            pending_refresh = (remaining_match.group("refresh") or "").strip()
            if pending_refresh:
                flush_bucket()
            continue

        if pending_percent is None:
            percent_match = PERCENT_RE.search(line)
            if percent_match:
                pending_percent = _clamp_percent(float(percent_match.group(1)))
                continue

        if pending_percent is not None and line.lower() == "quota available":
            pending_refresh = line
            flush_bucket()

    flush_bucket()
    if not buckets:
        return None

    weekly = next((bucket for bucket in buckets if bucket.label.endswith(" weekly")), None)
    five_hour = next((bucket for bucket in buckets if bucket.label.endswith(" five-hour")), None)
    if weekly is None:
        return None

    gemini_bucket: UsageBucket | None = None
    claude_bucket: UsageBucket | None = None

    for bucket in buckets:
        if bucket.label.endswith(" five-hour"):
            group_part = bucket.label[:-10].strip()
            if gemini_bucket is None and _GEMINI_KEYWORDS.search(group_part):
                gemini_bucket = bucket
            if claude_bucket is None and _CLAUDE_KEYWORDS.search(group_part):
                claude_bucket = bucket

    return UsageSnapshot(
        remaining_percent=int(weekly.remaining_percent),
        reset_date="",
        reset_available=0,
        provider=UsageProvider.ANTIGRAVITY,
        model_label=model_label,
        weekly_remaining_percent=int(weekly.remaining_percent),
        weekly_refresh_text=weekly.refresh_text,
        five_hour_remaining_percent=int(five_hour.remaining_percent) if five_hour else None,
        five_hour_refresh_text=five_hour.refresh_text if five_hour else "",
        buckets=tuple(buckets[:8]),
        reset_text="",
        gemini_five_hour_remaining_percent=(
            gemini_bucket.remaining_percent if gemini_bucket else None
        ),
        gemini_five_hour_refresh_text=gemini_bucket.refresh_text if gemini_bucket else "",
        claude_five_hour_remaining_percent=(
            claude_bucket.remaining_percent if claude_bucket else None
        ),
        claude_five_hour_refresh_text=claude_bucket.refresh_text if claude_bucket else "",
    )


class CodexUsage:
    """Reads the local Codex sign-in only when an idle update needs it."""

    def __init__(self) -> None:
        self._snapshot: UsageSnapshot | None = None
        self._fetched_at: float | None = None
        self._retry_at = 0.0

    async def current(self) -> UsageSnapshot | None:
        return await asyncio.to_thread(self._current)

    def _current(self) -> UsageSnapshot | None:
        now = monotonic()
        if self._fetched_at is not None and now - self._fetched_at < CACHE_SECONDS:
            return self._snapshot
        if now < self._retry_at:
            return self._snapshot
        snapshot = self._fetch()
        if snapshot is not None:
            self._snapshot = snapshot
            self._fetched_at = now
            self._retry_at = 0.0
        else:
            self._retry_at = now + RETRY_SECONDS
        return self._snapshot

    def invalidate(self) -> None:
        self._fetched_at = None
        self._retry_at = 0.0

    @staticmethod
    def _fetch() -> UsageSnapshot | None:
        try:
            auth_path = Path.home() / ".codex" / "auth.json"
            auth = json.loads(auth_path.read_text(encoding="utf-8"))
            token = auth["tokens"]["access_token"]
            if not isinstance(token, str) or not token:
                return None
            request = Request(USAGE_URL, headers={"Authorization": f"Bearer {token}"})
            with urlopen(request, timeout=5) as response:  # noqa: S310 - fixed HTTPS endpoint
                payload = json.load(response)
            return parse_usage(payload) if isinstance(payload, dict) else None
        except (KeyError, OSError, TypeError, ValueError):
            return None


class AntigravityUsage:
    """Reads Antigravity quota through a bounded hidden Windows ConPTY session."""

    def __init__(
        self,
        cli: str | None = None,
        timeout: float = ANTIGRAVITY_TIMEOUT_SECONDS,
        runner: Callable[[], str | None] | None = None,
    ) -> None:
        self.cli = cli or os.environ.get("AGENTDECK_ANTIGRAVITY_CLI", "agy")
        self.timeout = timeout
        self._runner = runner
        self._snapshot: UsageSnapshot | None = None
        self._fetched_at: float | None = None
        self._retry_at = 0.0

    async def current(self) -> UsageSnapshot | None:
        return await asyncio.to_thread(self._current)

    def _current(self) -> UsageSnapshot | None:
        now = monotonic()
        if self._fetched_at is not None and now - self._fetched_at < CACHE_SECONDS:
            return self._snapshot
        if now < self._retry_at:
            return self._snapshot
        snapshot = self._fetch()
        if snapshot is not None:
            self._snapshot = self._merge_snapshots(self._snapshot, snapshot)
            self._fetched_at = now
            self._retry_at = 0.0
        else:
            self._retry_at = now + RETRY_SECONDS
        return self._snapshot

    @staticmethod
    def _merge_snapshots(cached: UsageSnapshot | None, fresh: UsageSnapshot) -> UsageSnapshot:
        if cached is None or cached.provider != fresh.provider:
            return fresh

        gemini_percent = (
            fresh.gemini_five_hour_remaining_percent
            if fresh.gemini_five_hour_remaining_percent is not None
            else cached.gemini_five_hour_remaining_percent
        )
        gemini_refresh = (
            fresh.gemini_five_hour_refresh_text
            if fresh.gemini_five_hour_refresh_text
            else cached.gemini_five_hour_refresh_text
        )
        claude_percent = (
            fresh.claude_five_hour_remaining_percent
            if fresh.claude_five_hour_remaining_percent is not None
            else cached.claude_five_hour_remaining_percent
        )
        claude_refresh = (
            fresh.claude_five_hour_refresh_text
            if fresh.claude_five_hour_refresh_text
            else cached.claude_five_hour_refresh_text
        )

        if (
            gemini_percent == fresh.gemini_five_hour_remaining_percent
            and gemini_refresh == fresh.gemini_five_hour_refresh_text
            and claude_percent == fresh.claude_five_hour_remaining_percent
            and claude_refresh == fresh.claude_five_hour_refresh_text
        ):
            return fresh

        return replace(
            fresh,
            gemini_five_hour_remaining_percent=gemini_percent,
            gemini_five_hour_refresh_text=gemini_refresh,
            claude_five_hour_remaining_percent=claude_percent,
            claude_five_hour_refresh_text=claude_refresh,
        )

    def invalidate(self) -> None:
        self._fetched_at = None
        self._retry_at = 0.0

    def _fetch(self) -> UsageSnapshot | None:
        try:
            output = self._runner() if self._runner is not None else self._run_cli()
            return parse_antigravity_usage(output or "")
        except (OSError, subprocess.SubprocessError, TypeError, ValueError):
            return None

    def _run_cli(self) -> str:
        if os.name != "nt":
            return ""
        try:
            from winpty import PtyProcess
        except ImportError:
            return ""

        env = os.environ.copy()
        env["AGY_CLI_HIDE_ACCOUNT_INFO"] = "1"
        project_root = Path(__file__).resolve().parents[3]
        cwd = Path(os.environ.get("AGENTDECK_ANTIGRAVITY_CWD", project_root))
        process = PtyProcess.spawn(
            self.cli,
            cwd=str(cwd),
            env=env,
            dimensions=(80, 160),
        )
        chunks: queue.Queue[str | None] = queue.Queue()

        def read_output() -> None:
            try:
                while process.isalive():
                    chunks.put(process.read(4096))
            except (EOFError, OSError, RuntimeError):
                pass
            finally:
                chunks.put(None)

        reader = threading.Thread(target=read_output, name="agentdeck-agy-reader", daemon=True)
        reader.start()
        output = ""
        trust_sent = False
        usage_sent = False
        ready_after = monotonic() + 4.0
        deadline = monotonic() + self.timeout
        idle_count = 0
        try:
            while monotonic() < deadline:
                try:
                    chunk = chunks.get(timeout=0.25)
                except queue.Empty:
                    if usage_sent and output:
                        snapshot = parse_antigravity_usage(output)
                        if snapshot is not None:
                            idle_count += 1
                            if idle_count >= 2:
                                break
                    continue
                if chunk is None:
                    break
                idle_count = 0
                output = bounded_append(output, chunk)
                plain = _strip_terminal_control(output)
                if not trust_sent and "Do you trust the contents of this project?" in plain:
                    process.write("\r")
                    trust_sent = True
                    ready_after = monotonic() + 4.0
                if (
                    not usage_sent
                    and monotonic() >= ready_after
                    and "? for shortcuts" in plain
                    and "Models & Quota" not in plain[-2000:]
                ):
                    process.write("/usage")
                    threading.Event().wait(0.2)
                    process.write("\r")
                    usage_sent = True
                if usage_sent:
                    snapshot = parse_antigravity_usage(output)
                    if (
                        snapshot is not None
                        and snapshot.gemini_five_hour_remaining_percent is not None
                        and snapshot.claude_five_hour_remaining_percent is not None
                    ):
                        break
        finally:
            with suppress(OSError, RuntimeError):
                process.terminate()
            reader.join(timeout=1.0)
        return output
