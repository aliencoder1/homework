import json
import pytest

import my_harness.writer as writer
from my_harness.approval import ApprovalError
from my_harness.audit import query, read_all
from my_harness.checkpoint import load
from my_harness.harness import approve, guarded_call, new_run, resume_write
from my_harness.writer import new_run_state

OLD, NEW = "LIMIT = 1\n", "LIMIT = 2\n"
PATCH = {"path": "src/policy.py", "old": "LIMIT = 1", "new": "LIMIT = 2"}


def make_run(tmp_path, state):
    root = tmp_path / "ws"
    policy = {"root": root, "write_roots": ["docs/*", "src/*"], "deny_write": [],
              "max_tool_calls": 10, "max_repeated_call": 2}
    return new_run(root, policy, state, tmp_path / "audit.jsonl", tmp_path / "run.json")


@pytest.fixture
def waiting(tmp_path):
    """模型已经提出了一个补丁，运行停在 AWAITING_APPROVAL。"""
    (tmp_path / "ws" / "src").mkdir(parents=True)
    (tmp_path / "ws" / "src" / "policy.py").write_text(OLD, encoding="utf-8")
    run = make_run(tmp_path, new_run_state())
    tid = json.loads(guarded_call(run, "apply_patch", PATCH))["ticket"]
    return run, tid, tmp_path


def content(run):
    return (run["root"] / "src" / "policy.py").read_text(encoding="utf-8")


def test_paused_run_refuses_new_calls(waiting):
    run, tid, _ = waiting
    before = run["state"]["tool_calls"]
    out = json.loads(guarded_call(run, "read_file", {"path": "src/policy.py"}))
    assert out["code"] == "RUN_PAUSED"
    assert run["state"]["tool_calls"] == before
    assert read_all(run["audit"])[-1]["event"] == "gate.denied"


def test_resume_before_decision_keeps_waiting(waiting):
    run, tid, _ = waiting
    assert resume_write(run) == "STILL_WAITING"
    assert content(run) == OLD and run["state"]["status"] == "AWAITING_APPROVAL"


def test_approved_then_applied(waiting):
    run, tid, _ = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    assert content(run) == OLD                           # 批准本身不写文件
    assert resume_write(run) == "APPLIED"
    assert content(run) == NEW
    s = run["state"]
    assert (s["status"], s["pending"], s["applied"]) == ("RUNNING", None, [tid])
    assert [e["event"] for e in query(run["audit"], "ticket", tid)] == [
        "approval.requested", "approval.decided", "write.applied"]      # 一张单串起整条链


def test_resume_twice_writes_once(waiting):
    run, tid, _ = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    resume_write(run)
    assert resume_write(run) == "NOTHING_PENDING"
    assert run["state"]["applied"] == [tid]


def test_rejected_writes_nothing(waiting):
    run, tid, _ = waiting
    approve(run, "lead-1", ["tech_lead"], False)
    assert resume_write(run) == "REJECTED"
    assert content(run) == OLD
    assert (run["state"]["status"], run["state"]["pending"], run["state"]["applied"]) == ("RUNNING", None, [])


def test_wrong_role_changes_nothing(waiting):
    run, tid, _ = waiting
    with pytest.raises(ApprovalError) as e:
        approve(run, "dev-1", ["developer"], True)
    assert e.value.code == "APPROVER_ROLE_DENIED"
    assert resume_write(run) == "STILL_WAITING" and content(run) == OLD


def test_file_changed_after_approval(waiting):
    run, tid, _ = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    (run["root"] / "src" / "policy.py").write_text("LIMIT = 5\n", encoding="utf-8")
    assert resume_write(run) == "STALE_APPROVAL"
    assert content(run) == "LIMIT = 5\n"                 # 没有盖掉别人的改动
    assert run["state"]["applied"] == [] and run["state"]["status"] == "RUNNING"


def test_survives_process_restart(waiting):
    run, tid, tmp_path = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    fresh = make_run(tmp_path, load(run["ckpt"]))        # 模拟：程序关了重开，手里只有存档
    assert resume_write(fresh) == "APPLIED"
    assert content(fresh) == NEW and fresh["state"]["applied"] == [tid]


def test_crash_right_after_write_does_not_write_twice(waiting, monkeypatch):
    run, tid, tmp_path = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    real_save, calls = writer.save, []

    def crashing_save(path, st):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt("模拟崩溃：文件写了，账没记")
        real_save(path, st)

    monkeypatch.setattr(writer, "save", crashing_save)
    with pytest.raises(KeyboardInterrupt):
        resume_write(run)
    monkeypatch.setattr(writer, "save", real_save)
    assert content(run) == NEW

    fresh = make_run(tmp_path, load(run["ckpt"]))        # 重启
    assert fresh["state"]["applied"] == [] and fresh["state"]["status"] == "AWAITING_APPROVAL"
    assert resume_write(fresh) == "APPLIED"
    assert fresh["state"]["applied"] == [tid] and fresh["state"]["pending"] is None
    assert content(fresh) == NEW
    assert resume_write(fresh) == "NOTHING_PENDING"


def test_unknown_file_state_goes_to_human(waiting, monkeypatch):
    run, tid, tmp_path = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    real_save, calls = writer.save, []

    def crashing_save(path, st):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt
        real_save(path, st)

    monkeypatch.setattr(writer, "save", crashing_save)
    with pytest.raises(KeyboardInterrupt):
        resume_write(run)
    monkeypatch.setattr(writer, "save", real_save)
    (run["root"] / "src" / "policy.py").write_text("LIMIT = 7\n", encoding="utf-8")   # 崩溃后又被人改了

    fresh = make_run(tmp_path, load(run["ckpt"]))
    assert resume_write(fresh) == "NEEDS_HUMAN"
    assert fresh["state"]["status"] == "NEEDS_HUMAN" and content(fresh) == "LIMIT = 7\n"
