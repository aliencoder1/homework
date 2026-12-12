"""门禁：契约 → 预算 → 边界 → 审批。

由分步练习时的测试文件合并而来：test_step4.py, test_step4b.py, test_step4c.py, test_step5.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step4.py ═════════════
from my_harness.gate import check_contract


def test_good_call_is_allowed():
    d = check_contract("read_file", {"path": "src/a.py"})
    assert d.allowed is True and d.code == "OK"


def test_unknown_tool():
    d = check_contract("delete_everything", {})
    assert (d.allowed, d.code, d.stage) == (False, "UNKNOWN_TOOL", "contract")


def test_missing_argument():
    d = check_contract("write_file", {"path": "docs/a.md"})
    assert (d.allowed, d.code) == (False, "MISSING_ARGUMENT")
    assert "content" in d.reason          # 说明里要点名缺的是哪个参数，模型才知道补什么


def test_wrong_type():
    d = check_contract("read_file", {"path": 123})
    assert (d.allowed, d.code) == (False, "INVALID_ARGUMENT")
    assert "path" in d.reason


def test_unknown_argument():
    d = check_contract("read_file", {"path": "a.py", "sudo": "yes"})
    assert (d.allowed, d.code) == (False, "UNKNOWN_ARGUMENT")
    assert "sudo" in d.reason


def test_all_three_patch_args_required():
    assert check_contract("apply_patch", {"path": "a.py", "old": "x", "new": "y"}).allowed is True
    assert check_contract("apply_patch", {"path": "a.py", "old": "x"}).code == "MISSING_ARGUMENT"


# ═════════════ 原 test_step4b.py ═════════════
from my_harness.gate import check_budget, new_state, record_call

A = ("read_file", {"path": "a.py"})
B = ("read_file", {"path": "b.py"})


def test_fresh_state_allows():
    assert check_budget(*A, new_state(), max_tool_calls=5, max_repeated_call=2).allowed is True


def test_record_call_counts():
    s = new_state()
    record_call(*A, s)
    record_call(*A, s)
    record_call(*B, s)
    assert s["tool_calls"] == 3
    assert sorted(s["call_counts"].values()) == [1, 2]


def test_check_does_not_change_state():
    s = new_state()
    check_budget(*A, s, 5, 2)
    assert s == new_state()            # 只是问一下能不能做，账本不能变


def test_total_budget_exhausted():
    s = new_state()
    for i in range(3):
        record_call("read_file", {"path": f"f{i}.py"}, s)
    d = check_budget(*A, s, max_tool_calls=3, max_repeated_call=2)
    assert (d.allowed, d.code, d.stage) == (False, "MAX_TOOL_CALLS", "budget")


def test_repeated_call_is_refused():
    s = new_state()
    record_call(*A, s)
    record_call(*A, s)
    d = check_budget(*A, s, max_tool_calls=10, max_repeated_call=2)
    assert (d.allowed, d.code) == (False, "REPEATED_TOOL_CALL")


def test_different_args_is_not_a_repeat():
    s = new_state()
    record_call(*A, s)
    record_call(*A, s)
    assert check_budget(*B, s, max_tool_calls=10, max_repeated_call=2).allowed is True


def test_argument_order_does_not_matter():
    s = new_state()
    record_call("apply_patch", {"path": "a.py", "old": "x", "new": "y"}, s)
    record_call("apply_patch", {"new": "y", "old": "x", "path": "a.py"}, s)
    assert check_budget("apply_patch", {"old": "x", "path": "a.py", "new": "y"}, s, 10, 2).code == "REPEATED_TOOL_CALL"


# ═════════════ 原 test_step4c.py ═════════════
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


# ═════════════ 原 test_step5.py ═════════════
import pytest
from my_harness.approval import ApprovalError, consume, decide, request
from my_harness.tools import WritePlan, sha256_text

OLD = "LIMIT = 1\n"
PLAN = WritePlan(path="src/policy.py", new_content="LIMIT = 2\n", old_hash=sha256_text(OLD))


@pytest.fixture
def tk():
    tickets = {}
    return tickets, request(tickets, PLAN)


def code_of(fn, *a):
    with pytest.raises(ApprovalError) as e:
        fn(*a)
    return e.value.code


def test_new_ticket_is_pending(tk):
    tickets, tid = tk
    assert tickets[tid]["status"] == "pending"
    assert "LIMIT" not in str(tickets[tid])           # 单子里只有指纹，没有文件全文


def test_approve(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], True)
    assert (tickets[tid]["status"], tickets[tid]["approver"]) == ("approved", "lead-1")


def test_reject(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["developer", "tech_lead"], False)
    assert tickets[tid]["status"] == "rejected"


def test_wrong_role_does_not_count(tk):
    tickets, tid = tk
    assert code_of(decide, tickets, tid, "dev-1", ["developer"], True) == "APPROVER_ROLE_DENIED"
    assert tickets[tid]["status"] == "pending"        # 不够格的人说了不算，单子原样


def test_cannot_decide_twice(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], False)
    assert code_of(decide, tickets, tid, "lead-1", ["tech_lead"], True) == "APPROVAL_NOT_PENDING"
    assert tickets[tid]["status"] == "rejected"


def test_consume_approved_ticket(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], True)
    consume(tickets, tid, PLAN, sha256_text(OLD))
    assert tickets[tid]["status"] == "consumed"


def test_pending_ticket_cannot_be_consumed(tk):
    tickets, tid = tk
    assert code_of(consume, tickets, tid, PLAN, sha256_text(OLD)) == "APPROVAL_NOT_APPROVED"


def test_rejected_ticket_cannot_be_consumed(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], False)
    assert code_of(consume, tickets, tid, PLAN, sha256_text(OLD)) == "APPROVAL_NOT_APPROVED"


def test_ticket_is_single_use(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], True)
    consume(tickets, tid, PLAN, sha256_text(OLD))
    assert code_of(consume, tickets, tid, PLAN, sha256_text(OLD)) == "APPROVAL_ALREADY_CONSUMED"


def test_changed_content_needs_new_approval(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], True)
    sneaky = WritePlan(path=PLAN.path, new_content="LIMIT = 999\n", old_hash=PLAN.old_hash)
    assert code_of(consume, tickets, tid, sneaky, sha256_text(OLD)) == "APPROVAL_CONTENT_MISMATCH"
    assert tickets[tid]["status"] == "approved"       # 没用掉


def test_file_changed_after_approval(tk):
    tickets, tid = tk
    decide(tickets, tid, "lead-1", ["tech_lead"], True)
    assert code_of(consume, tickets, tid, PLAN, sha256_text("LIMIT = 5\n")) == "STALE_APPROVAL"
