"""审计日志。

由分步练习时的测试文件合并而来：test_step6.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step6.py ═════════════
import json
from my_harness.audit import append, preview_args, query, read_all
from my_harness.tools import sha256_text

SECRET = "这是文件全文，不应该出现在日志里"


def test_preview_keeps_small_fields():
    assert preview_args({"path": "src/a.py"}) == {"path": "src/a.py"}


def test_preview_replaces_file_content():
    safe = preview_args({"path": "a.md", "content": SECRET})
    assert safe["path"] == "a.md"
    assert safe["content"] == {"sha256": sha256_text(SECRET), "chars": len(SECRET)}


def test_preview_does_not_change_original():
    args = {"path": "a.py", "old": "x", "new": "y"}
    preview_args(args)
    assert args == {"path": "a.py", "old": "x", "new": "y"}


def test_append_returns_entry_with_seq(tmp_path):
    log = tmp_path / "audit.jsonl"
    e = append(log, "tool.executed", {"tool": "read_file"})
    assert e == {"seq": 1, "event": "tool.executed", "tool": "read_file"}


def test_seq_keeps_counting(tmp_path):
    log = tmp_path / "audit.jsonl"
    append(log, "a", {})
    append(log, "b", {})
    assert append(log, "c", {})["seq"] == 3
    assert [e["event"] for e in read_all(log)] == ["a", "b", "c"]     # 旧记录没被清掉


def test_denials_are_recorded_too(tmp_path):
    log = tmp_path / "audit.jsonl"
    append(log, "gate.denied", {"tool": "write_file", "stage": "sandbox", "code": "PATH_DENY_WRITE"})
    append(log, "gate.allowed", {"tool": "read_file"})
    assert [e["event"] for e in read_all(log)] == ["gate.denied", "gate.allowed"]


def test_each_line_is_json(tmp_path):
    log = tmp_path / "audit.jsonl"
    append(log, "a", {"说明": "中文也行"})
    append(log, "b", {})
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["说明"] == "中文也行"
    assert "中文也行" in lines[0]                       # 中文原样可读，不是 中 这种


def test_file_content_never_reaches_log(tmp_path):
    log = tmp_path / "audit.jsonl"
    append(log, "tool.requested", {"tool": "write_file", "args": preview_args({"path": "a.md", "content": SECRET})})
    assert SECRET not in log.read_text(encoding="utf-8")


def test_query_follows_one_ticket(tmp_path):
    log = tmp_path / "audit.jsonl"
    append(log, "approval.requested", {"ticket": "t1"})
    append(log, "approval.requested", {"ticket": "t2"})
    append(log, "tool.executed", {"tool": "read_file"})
    append(log, "approval.decided", {"ticket": "t1", "status": "approved"})
    append(log, "approval.consumed", {"ticket": "t1"})
    assert [e["event"] for e in query(log, "ticket", "t1")] == [
        "approval.requested", "approval.decided", "approval.consumed"]
    assert query(log, "ticket", "nope") == []
