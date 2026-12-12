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
