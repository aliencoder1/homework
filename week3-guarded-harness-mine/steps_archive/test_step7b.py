import pytest
import my_harness.writer as writer
from my_harness.approval import ApprovalError, decide, request
from my_harness.checkpoint import load
from my_harness.tools import plan_apply_patch, sha256_text
from my_harness.writer import execute_write, file_hash, new_run_state, reconcile

OLD, NEW = "LIMIT = 1\n", "LIMIT = 2\n"


@pytest.fixture
def run(tmp_path):
    """工作区里有 src/policy.py；一张把 1 改成 2 的单子已经批准。"""
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "policy.py").write_text(OLD, encoding="utf-8")
    state = new_run_state()
    plan = plan_apply_patch(root, "src/policy.py", "LIMIT = 1", "LIMIT = 2", ["src/*"], [])
    tid = request(state["tickets"], plan)
    decide(state["tickets"], tid, "lead-1", ["tech_lead"], True)
    return root, state, tid, plan, tmp_path / "run.json"


def read(root):
    return (root / "src" / "policy.py").read_text(encoding="utf-8")


def test_normal_write(run):
    root, state, tid, plan, ckpt = run
    execute_write(root, state, tid, plan, ckpt)
    assert read(root) == NEW
    assert state["applied"] == [tid] and state["in_flight"] is None
    assert state["tickets"][tid]["status"] == "consumed"
    assert load(ckpt) == state                         # 磁盘上的存档和内存里的账本一致


def test_unapproved_ticket_writes_nothing(run):
    root, state, tid, plan, ckpt = run
    state["tickets"][tid]["status"] = "pending"
    with pytest.raises(ApprovalError):
        execute_write(root, state, tid, plan, ckpt)
    assert read(root) == OLD


def test_cannot_write_twice_with_one_ticket(run):
    root, state, tid, plan, ckpt = run
    execute_write(root, state, tid, plan, ckpt)
    with pytest.raises(ApprovalError) as e:
        execute_write(root, state, tid, plan, ckpt)
    assert e.value.code == "APPROVAL_ALREADY_CONSUMED"
    assert state["applied"] == [tid]


def test_creates_missing_folder(tmp_path):
    from my_harness.tools import plan_write_file
    root = tmp_path / "ws"
    root.mkdir()
    state = new_run_state()
    plan = plan_write_file(root, "docs/flow.md", "# flow\n", ["docs/*"], [])
    tid = request(state["tickets"], plan)
    decide(state["tickets"], tid, "lead-1", ["tech_lead"], True)
    execute_write(root, state, tid, plan, tmp_path / "run.json")
    assert (root / "docs" / "flow.md").read_text(encoding="utf-8") == "# flow\n"


def test_reconcile_clean(run):
    root, state, tid, plan, ckpt = run
    assert reconcile(root, state, ckpt) == "CLEAN"


def test_crash_after_write_is_backfilled(run, monkeypatch):
    # 模拟：文件写进去了，第二次存档（记账）时程序崩了
    root, state, tid, plan, ckpt = run
    real_save, calls = writer.save, []

    def crashing_save(path, st):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt("模拟崩溃")
        real_save(path, st)

    monkeypatch.setattr(writer, "save", crashing_save)
    with pytest.raises(KeyboardInterrupt):
        execute_write(root, state, tid, plan, ckpt)
    monkeypatch.setattr(writer, "save", real_save)

    assert read(root) == NEW                           # 文件确实写了
    restored = load(ckpt)                              # 重启：只有磁盘上的存档
    assert restored["applied"] == [] and restored["in_flight"]["ticket"] == tid   # 账上还没记

    assert reconcile(root, restored, ckpt) == "BACKFILLED"
    assert restored["applied"] == [tid] and restored["in_flight"] is None
    assert load(ckpt) == restored
    assert reconcile(root, restored, ckpt) == "CLEAN"  # 再恢复一次也不会重复记
    assert read(root) == NEW


def test_crash_before_write_is_cleared(run):
    # 模拟：记了「正要写」并存了档，还没写文件就崩了
    root, state, tid, plan, ckpt = run
    state["tickets"][tid]["status"] = "consumed"
    state["in_flight"] = {"ticket": tid, "path": plan.path,
                          "pre_hash": sha256_text(OLD), "post_hash": sha256_text(NEW)}
    assert reconcile(root, state, ckpt) == "NOT_APPLIED"
    assert state["in_flight"] is None and state["applied"] == []
    assert state["tickets"][tid]["status"] == "approved"      # 单子还给它，可以重新执行
    execute_write(root, state, tid, plan, ckpt)
    assert read(root) == NEW and state["applied"] == [tid]


def test_unknown_file_state_goes_to_human(run):
    root, state, tid, plan, ckpt = run
    state["in_flight"] = {"ticket": tid, "path": plan.path,
                          "pre_hash": sha256_text(OLD), "post_hash": sha256_text(NEW)}
    (root / "src" / "policy.py").write_text("LIMIT = 5\n", encoding="utf-8")   # 被别人改成了第三种样子
    assert reconcile(root, state, ckpt) == "NEEDS_HUMAN"
    assert state["status"] == "NEEDS_HUMAN"
    assert read(root) == "LIMIT = 5\n"                 # 程序没有擅自动它
    assert load(ckpt)["status"] == "NEEDS_HUMAN"
