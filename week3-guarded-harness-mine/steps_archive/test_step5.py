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
