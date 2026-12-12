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
