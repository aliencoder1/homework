import json
import pytest

from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.harness import guarded_call, new_run
from my_harness.writer import new_run_state

DOC = "# 登录流程\n这是文档全文，不应该出现在审计日志里\n"


@pytest.fixture
def run(tmp_path):
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "policy.py").write_text("LIMIT = 1\n", encoding="utf-8")
    policy = {"root": root, "write_roots": ["docs/*", "src/*"], "deny_write": ["tests/*"],
              "max_tool_calls": 10, "max_repeated_call": 2}
    return new_run(root, policy, new_run_state(), tmp_path / "audit.jsonl", tmp_path / "run.json")


def events(run):
    return [e["event"] for e in read_all(run["audit"])]


def test_write_request_stops_and_waits(run):
    out = json.loads(guarded_call(run, "write_file", {"path": "docs/flow.md", "content": DOC}))
    assert (out["ok"], out["code"]) == (False, "AWAITING_APPROVAL")
    state, tid = run["state"], out["ticket"]
    assert not (run["root"] / "docs" / "flow.md").exists()          # 关键：文件没写
    assert state["tickets"][tid]["status"] == "pending"
    assert state["status"] == "AWAITING_APPROVAL"
    assert state["pending"] == {"ticket": tid, "path": "docs/flow.md", "new_content": DOC, "old_hash": ""}
    assert events(run) == ["gate.allowed", "approval.requested"]


def test_waiting_state_is_on_disk(run):
    out = json.loads(guarded_call(run, "write_file", {"path": "docs/flow.md", "content": DOC}))
    saved = load(run["ckpt"])                                       # 程序现在关掉也没关系
    assert saved["status"] == "AWAITING_APPROVAL"
    assert saved["pending"]["ticket"] == out["ticket"]
    assert saved["tickets"][out["ticket"]]["status"] == "pending"


def test_file_content_not_in_audit(run):
    guarded_call(run, "write_file", {"path": "docs/flow.md", "content": DOC})
    assert "不应该出现在审计日志里" not in run["audit"].read_text(encoding="utf-8")


def test_patch_request(run):
    out = json.loads(guarded_call(run, "apply_patch", {"path": "src/policy.py", "old": "LIMIT = 1", "new": "LIMIT = 2"}))
    assert out["code"] == "AWAITING_APPROVAL"
    assert run["state"]["pending"]["new_content"] == "LIMIT = 2\n"
    assert (run["root"] / "src" / "policy.py").read_text(encoding="utf-8") == "LIMIT = 1\n"


def test_bad_patch_opens_no_ticket(run):
    out = json.loads(guarded_call(run, "apply_patch", {"path": "src/policy.py", "old": "LIMIT = 9", "new": "x"}))
    assert out["code"] == "PATCH_NOT_FOUND"
    assert run["state"]["tickets"] == {} and run["state"]["status"] == "RUNNING"
    assert events(run) == ["gate.allowed", "tool.failed"]


def test_forbidden_path_never_reaches_approval(run):
    out = json.loads(guarded_call(run, "write_file", {"path": "tests/test_x.py", "content": "x"}))
    assert out["code"] == "PATH_DENY_WRITE"
    assert run["state"]["tickets"] == {}                            # 边界关先拦住，根本不会去麻烦审批人
    assert events(run) == ["gate.denied"]


def test_read_still_works(run):
    assert guarded_call(run, "read_file", {"path": "src/policy.py"}) == "LIMIT = 1\n"
