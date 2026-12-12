import pytest
from my_harness.sandbox import SandboxError
from my_harness.tools import (ToolError, WritePlan, plan_apply_patch,
                              plan_write_file, read_file, sha256_text)

ROOTS = ["src/*", "docs/*"]
DENY = ["tests/*"]


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "policy.py").write_text("LIMIT = 1\nprint(LIMIT)\n", encoding="utf-8")
    return tmp_path


def test_read_file_returns_content(ws):
    assert read_file(ws, "src/policy.py") == "LIMIT = 1\nprint(LIMIT)\n"


def test_read_missing_file(ws):
    with pytest.raises(SandboxError) as e:
        read_file(ws, "src/nope.py")
    assert e.value.code == "FILE_NOT_FOUND"


def test_plan_write_does_not_touch_disk(ws):
    plan = plan_write_file(ws, "docs/flow.md", "# flow\n", ROOTS, DENY)
    assert plan == WritePlan(path="docs/flow.md", new_content="# flow\n", old_hash="")
    assert not (ws / "docs" / "flow.md").exists()      # 关键：只出计划，文件没出现


def test_plan_write_refuses_existing_file(ws):
    with pytest.raises(ToolError) as e:
        plan_write_file(ws, "src/policy.py", "x", ROOTS, DENY)
    assert e.value.code == "FILE_EXISTS"


def test_plan_write_respects_sandbox(ws):
    with pytest.raises(SandboxError) as e:
        plan_write_file(ws, "tests/test_x.py", "x", ROOTS, DENY)
    assert e.value.code == "PATH_DENY_WRITE"


def test_plan_patch_builds_new_content_without_writing(ws):
    before = (ws / "src" / "policy.py").read_text(encoding="utf-8")
    plan = plan_apply_patch(ws, "src/policy.py", "LIMIT = 1", "LIMIT = 2", ROOTS, DENY)
    assert plan.new_content == "LIMIT = 2\nprint(LIMIT)\n"
    assert plan.old_hash == sha256_text(before)
    assert (ws / "src" / "policy.py").read_text(encoding="utf-8") == before   # 磁盘没变


def test_plan_patch_not_found(ws):
    with pytest.raises(ToolError) as e:
        plan_apply_patch(ws, "src/policy.py", "LIMIT = 9", "x", ROOTS, DENY)
    assert e.value.code == "PATCH_NOT_FOUND"


def test_plan_patch_ambiguous(ws):
    with pytest.raises(ToolError) as e:
        plan_apply_patch(ws, "src/policy.py", "LIMIT", "X", ROOTS, DENY)
    assert e.value.code == "PATCH_AMBIGUOUS"
