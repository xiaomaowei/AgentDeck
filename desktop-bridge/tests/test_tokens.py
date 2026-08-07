from pathlib import Path

from agentdeck_bridge.tokens import CodexTokenReader


def test_token_reader_nonexistent_file(tmp_path: Path) -> None:
    reader = CodexTokenReader(sessions_root=tmp_path)
    tokens = reader.get_conversation_tokens("nonexistent-session")
    assert tokens is None


def test_token_reader_extracts_tokens(tmp_path: Path) -> None:
    session_dir = tmp_path / "2026" / "08" / "07"
    session_dir.mkdir(parents=True)
    rollout_file = session_dir / "rollout-2026-08-07-sess123.jsonl"

    content = (
        '{"payload":{"type":"some_event"}}\n'
        '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":12345}}}}\n'
    )
    rollout_file.write_text(content, encoding="utf-8")

    reader = CodexTokenReader(sessions_root=tmp_path)
    tokens = reader.get_conversation_tokens("sess123")
    assert tokens == 12345


def test_token_reader_handles_truncated_and_malformed_lines(tmp_path: Path) -> None:
    session_dir = tmp_path / "2026" / "08" / "07"
    session_dir.mkdir(parents=True)
    rollout_file = session_dir / "rollout-2026-08-07-sess456.jsonl"

    content = (
        '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":9999}}}}\n'
        '{"invalid_json: true\n'
    )
    rollout_file.write_text(content, encoding="utf-8")

    reader = CodexTokenReader(sessions_root=tmp_path)
    tokens = reader.get_conversation_tokens("sess456")
    assert tokens == 9999


def test_token_reader_cache_updates_on_file_append(tmp_path: Path) -> None:
    session_dir = tmp_path / "2026" / "08" / "07"
    session_dir.mkdir(parents=True)
    rollout_file = session_dir / "rollout-2026-08-07-sess789.jsonl"

    rollout_file.write_text(
        '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":1000}}}}\n',
        encoding="utf-8",
    )

    reader = CodexTokenReader(sessions_root=tmp_path)
    assert reader.get_conversation_tokens("sess789") == 1000

    # Append new tokens event
    with rollout_file.open("a", encoding="utf-8") as f:
        f.write(
            '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":2500}}}}\n'
        )

    assert reader.get_conversation_tokens("sess789") == 2500


def test_token_reader_finds_token_count_beyond_32kb(tmp_path: Path) -> None:
    session_dir = tmp_path / "2026" / "08" / "07"
    session_dir.mkdir(parents=True)
    rollout_file = session_dir / "rollout-2026-08-07-sess_big.jsonl"

    token_line = (
        '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":88888}}}}\n'
    )
    # Generate 45KB of filler logs after the token line
    filler_line = '{"payload":{"type":"response_chunk","content":"' + ("x" * 200) + '"}}\n'
    filler_count = (45 * 1024) // len(filler_line)
    filler = filler_line * filler_count

    rollout_file.write_text(token_line + filler, encoding="utf-8")

    reader = CodexTokenReader(sessions_root=tmp_path)
    assert reader.get_conversation_tokens("sess_big") == 88888


def test_token_reader_handles_json_line_split_across_chunks(tmp_path: Path) -> None:
    session_dir = tmp_path / "2026" / "08" / "07"
    session_dir.mkdir(parents=True)
    rollout_file = session_dir / "rollout-2026-08-07-sess_chunk.jsonl"

    content = (
        '{"payload":{"type":"some_event"}}\n'
        '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":5000}}}}\n'
        '{"payload":{"type":"end_event"}}\n'
    )
    rollout_file.write_text(content, encoding="utf-8")

    # Force small chunk_size=32 so token_count line is split across chunk boundaries
    tokens = CodexTokenReader._read_latest_token_count(rollout_file, chunk_size=32)
    assert tokens == 5000

