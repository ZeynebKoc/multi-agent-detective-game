"""JSONL conversation log: line format, content and failure handling."""

from __future__ import annotations

import datetime as dt
import json
import logging

import pytest

from app.game.conversation_log import ConversationLog, validate_session_id

FIXED = dt.datetime(1894, 11, 14, 22, 30, tzinfo=dt.UTC)

EXCHANGE = {
    "character_id": "walter-hobbs",
    "matched_topics": ("Anahtarlar ve kilit",),
    "stress_level": 2,
    "question": "Ana anahtarınız nerede?",
    "answer": "Zincirimde, efendim; hiç çıkmadı.",
}


def read_lines(log):
    return log.path.read_text(encoding="utf-8").splitlines()


def test_one_line_per_exchange_with_all_fields(tmp_path):
    log = ConversationLog(tmp_path, "oturum-1", clock=lambda: FIXED)
    assert log.write(**EXCHANGE)
    assert log.write(**{**EXCHANGE, "matched_topics": (), "stress_level": 0})
    lines = read_lines(log)
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first == {
        "timestamp": "1894-11-14T22:30:00+00:00",
        "session_id": "oturum-1",
        "character_id": "walter-hobbs",
        "matched_topics": ["Anahtarlar ve kilit"],
        "stress_level": 2,
        "question": "Ana anahtarınız nerede?",
        "answer": "Zincirimde, efendim; hiç çıkmadı.",
    }
    assert json.loads(lines[1])["matched_topics"] == []


def test_file_is_utf8_without_escapes(tmp_path):
    log = ConversationLog(tmp_path, "s1", clock=lambda: FIXED)
    log.write(**EXCHANGE)
    raw = log.path.read_bytes().decode("utf-8")
    assert "çıkmadı" in raw
    assert "\\u" not in raw
    assert raw.endswith("\n") and "\r" not in raw


def test_default_timestamp_is_utc_iso(tmp_path):
    log = ConversationLog(tmp_path, "s1")
    log.write(**EXCHANGE)
    stamp = dt.datetime.fromisoformat(json.loads(read_lines(log)[0])["timestamp"])
    assert stamp.utcoffset() == dt.timedelta(0)


def test_non_utc_clock_is_converted(tmp_path):
    istanbul = dt.timezone(dt.timedelta(hours=3))
    local = dt.datetime(2026, 12, 2, 13, 0, tzinfo=istanbul)
    log = ConversationLog(tmp_path, "s1", clock=lambda: local)
    log.write(**EXCHANGE)
    assert json.loads(read_lines(log)[0])["timestamp"] == "2026-12-02T10:00:00+00:00"


def test_missing_log_dir_is_created(tmp_path):
    log_dir = tmp_path / "data" / "logs"
    log = ConversationLog(log_dir, "s1")
    assert not log_dir.exists()
    assert log.write(**EXCHANGE)
    assert log.path == log_dir / "s1.jsonl"


def test_sessions_use_separate_files(tmp_path):
    a = ConversationLog(tmp_path, "a")
    b = ConversationLog(tmp_path, "b")
    a.write(**EXCHANGE)
    b.write(**EXCHANGE)
    b.write(**EXCHANGE)
    assert len(read_lines(a)) == 1
    assert len(read_lines(b)) == 2


def test_no_system_prompt_field(tmp_path):
    log = ConversationLog(tmp_path, "s1")
    log.write(**EXCHANGE)
    record = json.loads(read_lines(log)[0])
    assert not any("system" in key or "prompt" in key for key in record)


def test_write_failure_returns_false_and_warns(tmp_path, caplog):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    log = ConversationLog(blocker / "logs", "s1")
    with caplog.at_level(logging.WARNING, logger="app.game.conversation_log"):
        assert log.write(**EXCHANGE) is False
    assert "could not write conversation log" in caplog.text


@pytest.mark.parametrize("session_id", ["abc", "A-1_b", "0" * 64])
def test_valid_session_ids(session_id):
    assert validate_session_id(session_id) == session_id


@pytest.mark.parametrize(
    "session_id", ["", "../x", "a/b", "a\\b", "a.b", "oturum ş", "0" * 65]
)
def test_invalid_session_ids_rejected(tmp_path, session_id):
    with pytest.raises(ValueError, match="invalid session_id"):
        ConversationLog(tmp_path, session_id)
