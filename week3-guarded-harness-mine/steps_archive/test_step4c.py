import pytest
from my_harness.gate import check, check_sandbox, new_state, record_call


@pytest.fixture
def policy(tmp_path):
    (tmp_path / "src").mkdir()
    return {"root": tmp_path, "write_roots": ["src/*"], "deny_write": ["tests/*"],
            "max_tool_calls": 3, "max_repeated_call": 2}


def test_sandbox_read_inside_is_allowed(policy):
    # 读不受 write_roots 限制：README.md 不可写，但可以读
    assert check_sandbox("read_file", {"path": "README.md"}, policy["root"], ["src/*"], []).allowed is True


def test_sandbox_read_escape_is_denied(policy):
    d = check_sandbox("read_file", {"path": "../x"}, policy["root"], ["src/*"], [])
    assert (d.allowed, d.code, d.stage) == (False, "PATH_OUTSIDE_WORKSPACE", "sandbox")


def test_sandbox_write_uses_write_rules(policy):
    d = check_sandbox("write_file", {"path": "README.md", "content": "x"}, policy["root"], ["src/*"], [])
    assert (d.allowed, d.code, d.stage) == (False, "PATH_NOT_WRITABLE", "sandbox")


def test_check_all_pass(policy):
    assert check("write_file", {"path": "src/a.py", "content": "x"}, new_state(), policy).allowed is True


def test_check_stops_at_contract(policy):
    d = check("read_file", {}, new_state(), policy)
    assert (d.stage, d.code) == ("contract", "MISSING_ARGUMENT")


def test_check_stops_at_budget(policy):
    s = new_state()
    for i in range(3):
        record_call("read_file", {"path": f"f{i}"}, s)
    d = check("read_file", {"path": "src/a.py"}, s, policy)
    assert (d.stage, d.code) == ("budget", "MAX_TOOL_CALLS")


def test_check_stops_at_sandbox(policy):
    d = check("apply_patch", {"path": "tests/test_a.py", "old": "a", "new": "b"}, new_state(), policy)
    assert (d.stage, d.code) == ("sandbox", "PATH_DENY_WRITE")


def test_contract_is_checked_before_budget(policy):
    # 参数是坏的，预算也用完了：先报契约
    s = new_state()
    for i in range(3):
        record_call("read_file", {"path": f"f{i}"}, s)
    assert check("read_file", {"path": 123}, s, policy).stage == "contract"


def test_check_never_changes_state(policy):
    s = new_state()
    check("read_file", {"path": "src/a.py"}, s, policy)
    check("read_file", {"path": "../x"}, s, policy)
    assert s == new_state()
