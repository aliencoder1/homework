"""工具与 Harness 主循环。

由分步练习时的测试文件合并而来：test_step3.py, test_step8a.py, test_step8b.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step3.py ═════════════
import pytest
from my_harness.sandbox import SandboxError
from my_harness.tools import (ToolError, WritePlan, plan_apply_patch,
                              plan_write_file, read_file, sha256_text)

ROOTS = ["src/*", "docs/*"]
DENY = ["tests/*"]


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "policy.py").write_text("LIMIT = 1\nprint(LIMIT)\n", encoding="utf-8")
    return tmp_path


def test_read_file_returns_content(ws):
    assert read_file(ws, "src/policy.py") == "LIMIT = 1\nprint(LIMIT)\n"


def test_read_missing_file(ws):
    with pytest.raises(SandboxError) as e:
        read_file(ws, "src/nope.py")
    assert e.value.code == "FILE_NOT_FOUND"


def test_plan_write_does_not_touch_disk(ws):
    plan = plan_write_file(ws, "docs/flow.md", "# flow\n", ROOTS, DENY)
    assert plan == WritePlan(path="docs/flow.md", new_content="# flow\n", old_hash="")
    assert not (ws / "docs" / "flow.md").exists()      # 关键：只出计划，文件没出现


def test_plan_write_refuses_existing_file(ws):
    with pytest.raises(ToolError) as e:
        plan_write_file(ws, "src/policy.py", "x", ROOTS, DENY)
    assert e.value.code == "FILE_EXISTS"


def test_plan_write_respects_sandbox(ws):
    with pytest.raises(SandboxError) as e:
        plan_write_file(ws, "tests/test_x.py", "x", ROOTS, DENY)
    assert e.value.code == "PATH_DENY_WRITE"


def test_plan_patch_builds_new_content_without_writing(ws):
    before = (ws / "src" / "policy.py").read_text(encoding="utf-8")
    plan = plan_apply_patch(ws, "src/policy.py", "LIMIT = 1", "LIMIT = 2", ROOTS, DENY)
    assert plan.new_content == "LIMIT = 2\nprint(LIMIT)\n"
    assert plan.old_hash == sha256_text(before)
    assert (ws / "src" / "policy.py").read_text(encoding="utf-8") == before   # 磁盘没变


def test_plan_patch_not_found(ws):
    with pytest.raises(ToolError) as e:
        plan_apply_patch(ws, "src/policy.py", "LIMIT = 9", "x", ROOTS, DENY)
    assert e.value.code == "PATCH_NOT_FOUND"


def test_plan_patch_ambiguous(ws):
    with pytest.raises(ToolError) as e:
        plan_apply_patch(ws, "src/policy.py", "LIMIT", "X", ROOTS, DENY)
    assert e.value.code == "PATCH_AMBIGUOUS"


# ═════════════ 原 test_step8a.py ═════════════
import json
import pytest
from smolagents import ToolCallingAgent
from smolagents.monitoring import LogLevel

from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.fake_model import ScriptedModel
from my_harness.harness import guarded_call, make_tools, new_run
from my_harness.writer import new_run_state

CODE = "def login():\n    return True\n"


@pytest.fixture
def run_step8a(tmp_path):
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "login.py").write_text(CODE, encoding="utf-8")
    policy = {"root": root, "write_roots": ["docs/*"], "deny_write": [],
              "max_tool_calls": 5, "max_repeated_call": 2}
    return new_run(root, policy, new_run_state(), tmp_path / "audit.jsonl", tmp_path / "run.json")


def events_step8a(run_step8a):
    return [e["event"] for e in read_all(run_step8a["audit"])]


def test_allowed_call_runs_and_is_recorded(run_step8a):
    assert guarded_call(run_step8a, "read_file", {"path": "src/login.py"}) == CODE
    assert run_step8a["state"]["tool_calls"] == 1
    assert events_step8a(run_step8a) == ["gate.allowed", "tool.executed"]
    assert load(run_step8a["ckpt"])["tool_calls"] == 1                 # 存档也跟上了


def test_denied_call_does_not_run(run_step8a):
    out = json.loads(guarded_call(run_step8a, "read_file", {"path": "../secret.txt"}))
    assert (out["ok"], out["code"]) == (False, "PATH_OUTSIDE_WORKSPACE")
    assert run_step8a["state"]["tool_calls"] == 0                      # 没执行，不记账
    log = read_all(run_step8a["audit"])
    assert [e["event"] for e in log] == ["gate.denied"]         # 但拒绝要留记录
    assert (log[0]["stage"], log[0]["code"]) == ("sandbox", "PATH_OUTSIDE_WORKSPACE")


def test_bad_arguments_are_denied_at_contract(run_step8a):
    out = json.loads(guarded_call(run_step8a, "read_file", {}))
    assert out["code"] == "MISSING_ARGUMENT" and "path" in out["reason"]
    assert read_all(run_step8a["audit"])[0]["stage"] == "contract"


def test_tool_failure_is_reported_not_raised(run_step8a):
    out = json.loads(guarded_call(run_step8a, "read_file", {"path": "src/nope.py"}))
    assert (out["ok"], out["code"]) == (False, "FILE_NOT_FOUND")
    assert events_step8a(run_step8a) == ["gate.allowed", "tool.failed"]
    assert run_step8a["state"]["tool_calls"] == 1                      # 门禁放行了、也动手了，算一次


def test_repeat_is_stopped_by_budget(run_step8a):
    guarded_call(run_step8a, "read_file", {"path": "src/login.py"})
    guarded_call(run_step8a, "read_file", {"path": "src/login.py"})
    out = json.loads(guarded_call(run_step8a, "read_file", {"path": "src/login.py"}))
    assert out["code"] == "REPEATED_TOOL_CALL"
    assert run_step8a["state"]["tool_calls"] == 2


def test_through_smolagents(run_step8a):
    model = ScriptedModel([
        {"text": "读代码",   "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
        {"text": "试试外面", "calls": [{"name": "read_file", "args": {"path": "../secret.txt"}}]},
        {"text": "做完了",   "calls": [{"name": "final_answer", "args": {"answer": "ok"}}]},
    ])
    errors = []
    agent = ToolCallingAgent(tools=make_tools(run_step8a), model=model, max_steps=5,
                             step_callbacks=[lambda step, agent=None: errors.append(step.error)],
                             verbosity_level=LogLevel.OFF)
    assert agent.run("读一下登录代码") == "ok"
    assert errors == [None, None, None]                         # 越界不再是「工具崩了」，而是一次正常的拒绝
    assert "PATH_OUTSIDE_WORKSPACE" in model.last_seen_text()   # 拒绝原因回写给了模型
    assert events_step8a(run_step8a) == ["gate.allowed", "tool.executed", "gate.denied"]


# ═════════════ 原 test_step8b.py ═════════════
import json
import pytest

from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.harness import guarded_call, new_run
from my_harness.writer import new_run_state

DOC = "# 登录流程\n这是文档全文，不应该出现在审计日志里\n"


@pytest.fixture
def run_step8b(tmp_path):
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "policy.py").write_text("LIMIT = 1\n", encoding="utf-8")
    policy = {"root": root, "write_roots": ["docs/*", "src/*"], "deny_write": ["tests/*"],
              "max_tool_calls": 10, "max_repeated_call": 2}
    return new_run(root, policy, new_run_state(), tmp_path / "audit.jsonl", tmp_path / "run.json")


def events_step8b(run_step8b):
    return [e["event"] for e in read_all(run_step8b["audit"])]


def test_write_request_stops_and_waits(run_step8b):
    out = json.loads(guarded_call(run_step8b, "write_file", {"path": "docs/flow.md", "content": DOC}))
    assert (out["ok"], out["code"]) == (False, "AWAITING_APPROVAL")
    state, tid = run_step8b["state"], out["ticket"]
    assert not (run_step8b["root"] / "docs" / "flow.md").exists()          # 关键：文件没写
    assert state["tickets"][tid]["status"] == "pending"
    assert state["status"] == "AWAITING_APPROVAL"
    assert state["pending"] == {"ticket": tid, "path": "docs/flow.md", "new_content": DOC, "old_hash": ""}
    assert events_step8b(run_step8b) == ["gate.allowed", "approval.requested"]


def test_waiting_state_is_on_disk(run_step8b):
    out = json.loads(guarded_call(run_step8b, "write_file", {"path": "docs/flow.md", "content": DOC}))
    saved = load(run_step8b["ckpt"])                                       # 程序现在关掉也没关系
    assert saved["status"] == "AWAITING_APPROVAL"
    assert saved["pending"]["ticket"] == out["ticket"]
    assert saved["tickets"][out["ticket"]]["status"] == "pending"


def test_file_content_not_in_audit(run_step8b):
    guarded_call(run_step8b, "write_file", {"path": "docs/flow.md", "content": DOC})
    assert "不应该出现在审计日志里" not in run_step8b["audit"].read_text(encoding="utf-8")


def test_patch_request(run_step8b):
    out = json.loads(guarded_call(run_step8b, "apply_patch", {"path": "src/policy.py", "old": "LIMIT = 1", "new": "LIMIT = 2"}))
    assert out["code"] == "AWAITING_APPROVAL"
    assert run_step8b["state"]["pending"]["new_content"] == "LIMIT = 2\n"
    assert (run_step8b["root"] / "src" / "policy.py").read_text(encoding="utf-8") == "LIMIT = 1\n"


def test_bad_patch_opens_no_ticket(run_step8b):
    out = json.loads(guarded_call(run_step8b, "apply_patch", {"path": "src/policy.py", "old": "LIMIT = 9", "new": "x"}))
    assert out["code"] == "PATCH_NOT_FOUND"
    assert run_step8b["state"]["tickets"] == {} and run_step8b["state"]["status"] == "RUNNING"
    assert events_step8b(run_step8b) == ["gate.allowed", "tool.failed"]


def test_forbidden_path_never_reaches_approval(run_step8b):
    out = json.loads(guarded_call(run_step8b, "write_file", {"path": "tests/test_x.py", "content": "x"}))
    assert out["code"] == "PATH_DENY_WRITE"
    assert run_step8b["state"]["tickets"] == {}                            # 边界关先拦住，根本不会去麻烦审批人
    assert events_step8b(run_step8b) == ["gate.denied"]


def test_read_still_works(run_step8b):
    assert guarded_call(run_step8b, "read_file", {"path": "src/policy.py"}) == "LIMIT = 1\n"
