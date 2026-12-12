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
