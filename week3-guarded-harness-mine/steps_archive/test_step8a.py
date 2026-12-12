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
def run(tmp_path):
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "login.py").write_text(CODE, encoding="utf-8")
    policy = {"root": root, "write_roots": ["docs/*"], "deny_write": [],
              "max_tool_calls": 5, "max_repeated_call": 2}
    return new_run(root, policy, new_run_state(), tmp_path / "audit.jsonl", tmp_path / "run.json")


def events(run):
    return [e["event"] for e in read_all(run["audit"])]


def test_allowed_call_runs_and_is_recorded(run):
    assert guarded_call(run, "read_file", {"path": "src/login.py"}) == CODE
    assert run["state"]["tool_calls"] == 1
    assert events(run) == ["gate.allowed", "tool.executed"]
    assert load(run["ckpt"])["tool_calls"] == 1                 # 存档也跟上了


def test_denied_call_does_not_run(run):
    out = json.loads(guarded_call(run, "read_file", {"path": "../secret.txt"}))
    assert (out["ok"], out["code"]) == (False, "PATH_OUTSIDE_WORKSPACE")
    assert run["state"]["tool_calls"] == 0                      # 没执行，不记账
    log = read_all(run["audit"])
    assert [e["event"] for e in log] == ["gate.denied"]         # 但拒绝要留记录
    assert (log[0]["stage"], log[0]["code"]) == ("sandbox", "PATH_OUTSIDE_WORKSPACE")


def test_bad_arguments_are_denied_at_contract(run):
    out = json.loads(guarded_call(run, "read_file", {}))
    assert out["code"] == "MISSING_ARGUMENT" and "path" in out["reason"]
    assert read_all(run["audit"])[0]["stage"] == "contract"


def test_tool_failure_is_reported_not_raised(run):
    out = json.loads(guarded_call(run, "read_file", {"path": "src/nope.py"}))
    assert (out["ok"], out["code"]) == (False, "FILE_NOT_FOUND")
    assert events(run) == ["gate.allowed", "tool.failed"]
    assert run["state"]["tool_calls"] == 1                      # 门禁放行了、也动手了，算一次


def test_repeat_is_stopped_by_budget(run):
    guarded_call(run, "read_file", {"path": "src/login.py"})
    guarded_call(run, "read_file", {"path": "src/login.py"})
    out = json.loads(guarded_call(run, "read_file", {"path": "src/login.py"}))
    assert out["code"] == "REPEATED_TOOL_CALL"
    assert run["state"]["tool_calls"] == 2


def test_through_smolagents(run):
    model = ScriptedModel([
        {"text": "读代码",   "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
        {"text": "试试外面", "calls": [{"name": "read_file", "args": {"path": "../secret.txt"}}]},
        {"text": "做完了",   "calls": [{"name": "final_answer", "args": {"answer": "ok"}}]},
    ])
    errors = []
    agent = ToolCallingAgent(tools=make_tools(run), model=model, max_steps=5,
                             step_callbacks=[lambda step, agent=None: errors.append(step.error)],
                             verbosity_level=LogLevel.OFF)
    assert agent.run("读一下登录代码") == "ok"
    assert errors == [None, None, None]                         # 越界不再是「工具崩了」，而是一次正常的拒绝
    assert "PATH_OUTSIDE_WORKSPACE" in model.last_seen_text()   # 拒绝原因回写给了模型
    assert events(run) == ["gate.allowed", "tool.executed", "gate.denied"]
