"""状态、Checkpoint、落盘与恢复。

由分步练习时的测试文件合并而来：test_step7a.py, test_step7b.py, test_step8c.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step7a.py ═════════════
import os
from my_harness.checkpoint import load, save
from my_harness.gate import new_state, record_call


def test_load_without_checkpoint(tmp_path):
    assert load(tmp_path / "run.json") is None


def test_roundtrip(tmp_path):
    p = tmp_path / "run.json"
    s = new_state()
    record_call("read_file", {"path": "a.py"}, s)
    s["status"] = "AWAITING_APPROVAL"
    s["说明"] = "中文也能存"
    save(p, s)
    assert load(p) == s


def test_save_overwrites_old_checkpoint(tmp_path):
    p = tmp_path / "run.json"
    save(p, {"tool_calls": 1})
    save(p, {"tool_calls": 2})
    assert load(p) == {"tool_calls": 2}


def test_no_tmp_file_left_behind(tmp_path):
    p = tmp_path / "run.json"
    save(p, {"tool_calls": 1})
    assert os.listdir(tmp_path) == ["run.json"]


def test_half_written_tmp_does_not_hurt(tmp_path):
    # 模拟：上次存档写临时文件写到一半就崩了，留下一个坏的 .tmp
    p = tmp_path / "run.json"
    save(p, {"tool_calls": 1})
    (tmp_path / "run.json.tmp").write_text('{"tool_calls": 2, "call_cou', encoding="utf-8")
    assert load(p) == {"tool_calls": 1}          # 读到的还是上一份完整的存档


def test_budget_survives_restart(tmp_path):
    # 存档再读回来，预算账还在：重启不能把次数清零
    from my_harness.gate import check_budget
    p = tmp_path / "run.json"
    s = new_state()
    for _ in range(2):
        record_call("read_file", {"path": "a.py"}, s)
    save(p, s)
    restored = load(p)
    assert check_budget("read_file", {"path": "a.py"}, restored, 10, 2).code == "REPEATED_TOOL_CALL"


# ═════════════ 原 test_step7b.py ═════════════
import pytest
import my_harness.writer as writer
from my_harness.approval import ApprovalError, decide, request
from my_harness.checkpoint import load
from my_harness.tools import plan_apply_patch, sha256_text
from my_harness.writer import execute_write, file_hash, new_run_state, reconcile

OLD_step7b, NEW_step7b = "LIMIT = 1\n", "LIMIT = 2\n"


@pytest.fixture
def run(tmp_path):
    """工作区里有 src/policy.py；一张把 1 改成 2 的单子已经批准。"""
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "policy.py").write_text(OLD_step7b, encoding="utf-8")
    state = new_run_state()
    plan = plan_apply_patch(root, "src/policy.py", "LIMIT = 1", "LIMIT = 2", ["src/*"], [])
    tid = request(state["tickets"], plan)
    decide(state["tickets"], tid, "lead-1", ["tech_lead"], True)
    return root, state, tid, plan, tmp_path / "run.json"


def read(root):
    return (root / "src" / "policy.py").read_text(encoding="utf-8")


def test_normal_write(run):
    root, state, tid, plan, ckpt = run
    execute_write(root, state, tid, plan, ckpt)
    assert read(root) == NEW_step7b
    assert state["applied"] == [tid] and state["in_flight"] is None
    assert state["tickets"][tid]["status"] == "consumed"
    assert load(ckpt) == state                         # 磁盘上的存档和内存里的账本一致


def test_unapproved_ticket_writes_nothing(run):
    root, state, tid, plan, ckpt = run
    state["tickets"][tid]["status"] = "pending"
    with pytest.raises(ApprovalError):
        execute_write(root, state, tid, plan, ckpt)
    assert read(root) == OLD_step7b


def test_cannot_write_twice_with_one_ticket(run):
    root, state, tid, plan, ckpt = run
    execute_write(root, state, tid, plan, ckpt)
    with pytest.raises(ApprovalError) as e:
        execute_write(root, state, tid, plan, ckpt)
    assert e.value.code == "APPROVAL_ALREADY_CONSUMED"
    assert state["applied"] == [tid]


def test_creates_missing_folder(tmp_path):
    from my_harness.tools import plan_write_file
    root = tmp_path / "ws"
    root.mkdir()
    state = new_run_state()
    plan = plan_write_file(root, "docs/flow.md", "# flow\n", ["docs/*"], [])
    tid = request(state["tickets"], plan)
    decide(state["tickets"], tid, "lead-1", ["tech_lead"], True)
    execute_write(root, state, tid, plan, tmp_path / "run.json")
    assert (root / "docs" / "flow.md").read_text(encoding="utf-8") == "# flow\n"


def test_reconcile_clean(run):
    root, state, tid, plan, ckpt = run
    assert reconcile(root, state, ckpt) == "CLEAN"


def test_crash_after_write_is_backfilled(run, monkeypatch):
    # 模拟：文件写进去了，第二次存档（记账）时程序崩了
    root, state, tid, plan, ckpt = run
    real_save, calls = writer.save, []

    def crashing_save(path, st):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt("模拟崩溃")
        real_save(path, st)

    monkeypatch.setattr(writer, "save", crashing_save)
    with pytest.raises(KeyboardInterrupt):
        execute_write(root, state, tid, plan, ckpt)
    monkeypatch.setattr(writer, "save", real_save)

    assert read(root) == NEW_step7b                           # 文件确实写了
    restored = load(ckpt)                              # 重启：只有磁盘上的存档
    assert restored["applied"] == [] and restored["in_flight"]["ticket"] == tid   # 账上还没记

    assert reconcile(root, restored, ckpt) == "BACKFILLED"
    assert restored["applied"] == [tid] and restored["in_flight"] is None
    assert load(ckpt) == restored
    assert reconcile(root, restored, ckpt) == "CLEAN"  # 再恢复一次也不会重复记
    assert read(root) == NEW_step7b


def test_crash_before_write_is_cleared(run):
    # 模拟：记了「正要写」并存了档，还没写文件就崩了
    root, state, tid, plan, ckpt = run
    state["tickets"][tid]["status"] = "consumed"
    state["in_flight"] = {"ticket": tid, "path": plan.path,
                          "pre_hash": sha256_text(OLD_step7b), "post_hash": sha256_text(NEW_step7b)}
    assert reconcile(root, state, ckpt) == "NOT_APPLIED"
    assert state["in_flight"] is None and state["applied"] == []
    assert state["tickets"][tid]["status"] == "approved"      # 单子还给它，可以重新执行
    execute_write(root, state, tid, plan, ckpt)
    assert read(root) == NEW_step7b and state["applied"] == [tid]


def test_unknown_file_state_goes_to_human_step7b(run):
    root, state, tid, plan, ckpt = run
    state["in_flight"] = {"ticket": tid, "path": plan.path,
                          "pre_hash": sha256_text(OLD_step7b), "post_hash": sha256_text(NEW_step7b)}
    (root / "src" / "policy.py").write_text("LIMIT = 5\n", encoding="utf-8")   # 被别人改成了第三种样子
    assert reconcile(root, state, ckpt) == "NEEDS_HUMAN"
    assert state["status"] == "NEEDS_HUMAN"
    assert read(root) == "LIMIT = 5\n"                 # 程序没有擅自动它
    assert load(ckpt)["status"] == "NEEDS_HUMAN"


# ═════════════ 原 test_step8c.py ═════════════
import json
import pytest

import my_harness.writer as writer
from my_harness.approval import ApprovalError
from my_harness.audit import query, read_all
from my_harness.checkpoint import load
from my_harness.harness import approve, guarded_call, new_run, resume_write
from my_harness.writer import new_run_state

OLD_step8c, NEW_step8c = "LIMIT = 1\n", "LIMIT = 2\n"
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
    (tmp_path / "ws" / "src" / "policy.py").write_text(OLD_step8c, encoding="utf-8")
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
    assert content(run) == OLD_step8c and run["state"]["status"] == "AWAITING_APPROVAL"


def test_approved_then_applied(waiting):
    run, tid, _ = waiting
    approve(run, "lead-1", ["tech_lead"], True)
    assert content(run) == OLD_step8c                           # 批准本身不写文件
    assert resume_write(run) == "APPLIED"
    assert content(run) == NEW_step8c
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
    assert content(run) == OLD_step8c
    assert (run["state"]["status"], run["state"]["pending"], run["state"]["applied"]) == ("RUNNING", None, [])


def test_wrong_role_changes_nothing(waiting):
    run, tid, _ = waiting
    with pytest.raises(ApprovalError) as e:
        approve(run, "dev-1", ["developer"], True)
    assert e.value.code == "APPROVER_ROLE_DENIED"
    assert resume_write(run) == "STILL_WAITING" and content(run) == OLD_step8c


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
    assert content(fresh) == NEW_step8c and fresh["state"]["applied"] == [tid]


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
    assert content(run) == NEW_step8c

    fresh = make_run(tmp_path, load(run["ckpt"]))        # 重启
    assert fresh["state"]["applied"] == [] and fresh["state"]["status"] == "AWAITING_APPROVAL"
    assert resume_write(fresh) == "APPLIED"
    assert fresh["state"]["applied"] == [tid] and fresh["state"]["pending"] is None
    assert content(fresh) == NEW_step8c
    assert resume_write(fresh) == "NOTHING_PENDING"


def test_unknown_file_state_goes_to_human_step8c(waiting, monkeypatch):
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
