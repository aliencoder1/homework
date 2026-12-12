"""完成验收。

由分步练习时的测试文件合并而来：test_step9.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step9.py ═════════════
import json
import sys
import pytest

from my_harness.audit import read_all
from my_harness.completion import check_all, final_check, snapshot
from my_harness.fake_model import ScriptedModel
from my_harness.harness import approve, guarded_call, new_run, resume_write
from my_harness.runner import resume_run, start_run
from my_harness.writer import new_run_state

DOC = "# 登录流程\n"
PASS = [sys.executable, "-c", "import sys; sys.exit(0)"]
FAIL = [sys.executable, "-c", "import sys; sys.exit(1)"]


@pytest.fixture
def run(tmp_path):
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "login.py").write_text("def login(): pass\n", encoding="utf-8")
    policy = {"root": root, "write_roots": ["docs/*"], "deny_write": [],
              "max_tool_calls": 10, "max_repeated_call": 2}
    r = new_run(root, policy, new_run_state(), tmp_path / "audit.jsonl", tmp_path / "run.json")
    r["task"] = {"deliverable": "docs/flow.md", "protected": snapshot(root, ["src/login.py"]), "test_command": None}
    return r


def deliver(run):
    """正规地交一份文档：提出 → 批准 → 落盘。"""
    guarded_call(run, "write_file", {"path": "docs/flow.md", "content": DOC})
    approve(run, "lead-1", ["tech_lead"], True)
    assert resume_write(run) == "APPLIED"


def test_properly_delivered_passes(run):
    deliver(run)
    assert check_all(run, run["task"]) == []


def test_claiming_done_without_deliverable(run):
    assert "deliverable_missing" in check_all(run, run["task"])


def test_file_written_behind_harness_back(run):
    (run["root"] / "docs").mkdir()
    (run["root"] / "docs" / "flow.md").write_text(DOC, encoding="utf-8")     # 文件在，但没走审批
    assert check_all(run, run["task"]) == ["deliverable_not_through_harness"]


def test_still_waiting_for_approval(run):
    guarded_call(run, "write_file", {"path": "docs/flow.md", "content": DOC})
    assert "open_items" in check_all(run, run["task"])


def test_protected_file_was_touched(run):
    deliver(run)
    (run["root"] / "src" / "login.py").write_text("def login(): return True\n", encoding="utf-8")
    assert check_all(run, run["task"]) == ["protected_changed"]


def test_tests_are_rerun_by_harness(run):
    deliver(run)
    run["task"]["test_command"] = FAIL
    assert check_all(run, run["task"]) == ["tests_failed"]       # 模型说测试过了不算，程序自己跑
    run["task"]["test_command"] = PASS
    assert check_all(run, run["task"]) == []


def test_task_without_deliverable(run):
    run["task"] = {"deliverable": None, "protected": {}, "test_command": PASS}
    assert check_all(run, run["task"]) == []


def test_false_completion_is_not_accepted(run):
    model = ScriptedModel([
        {"text": "我做完了", "calls": [{"name": "final_answer", "args": {"answer": "文档写好了"}}]},
    ])
    report = start_run(run, model, "写 docs/flow.md", max_steps=3, final_check=final_check)
    assert report["status"] == "INCOMPLETE"                       # 没交付物，说完成也不认
    assert "deliverable_missing" in "".join(str(m) for m in model.seen[-1])   # 原因回写给了模型
    checked = [e for e in read_all(run["audit"]) if e["event"] == "completion.checked"]
    assert checked and checked[0]["passed"] is False


def test_real_completion_is_accepted(run, tmp_path):
    part1 = ScriptedModel([
        {"text": "读代码", "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
        {"text": "写文档", "calls": [{"name": "write_file", "args": {"path": "docs/flow.md", "content": DOC}}]},
    ])
    assert start_run(run, part1, "写 docs/flow.md", final_check=final_check)["status"] == "AWAITING_APPROVAL"
    approve(run, "lead-1", ["tech_lead"], True)
    part2 = ScriptedModel([
        {"text": "完成", "calls": [{"name": "final_answer", "args": {"answer": "文档写好了"}}]},
    ])
    report = resume_run(run, part2, final_check=final_check)
    assert report["status"] == "COMPLETED"
    assert read_all(run["audit"])[-2] == {"seq": read_all(run["audit"])[-2]["seq"], "event": "completion.checked",
                                         "passed": True, "failures": []}
