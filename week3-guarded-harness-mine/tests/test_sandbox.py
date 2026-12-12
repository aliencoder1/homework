"""沙箱：路径边界、读写名单。

由分步练习时的测试文件合并而来：test_step1.py, test_step2.py（原文件保留在 steps_archive/）。
合并时只给重名的函数和常量加了后缀，测试内容没有改动。
"""

# ═════════════ 原 test_step1.py ═════════════
import os
import pytest
from my_harness.sandbox import SandboxError, resolve


def test_normal_path_is_allowed(tmp_path):
    (tmp_path / "src").mkdir()
    assert resolve(tmp_path, "src/login.py") == tmp_path.resolve() / "src" / "login.py"


def test_absolute_path_is_refused(tmp_path):
    with pytest.raises(SandboxError) as e:
        resolve(tmp_path, "/etc/passwd")
    assert e.value.code == "PATH_OUTSIDE_WORKSPACE"


def test_dotdot_escape_is_refused(tmp_path):
    with pytest.raises(SandboxError) as e:
        resolve(tmp_path, "../secret.txt")
    assert e.value.code == "PATH_OUTSIDE_WORKSPACE"


def test_dotdot_inside_workspace_is_allowed(tmp_path):
    assert resolve(tmp_path, "src/../README.md") == tmp_path.resolve() / "README.md"


def test_symlink_escape_is_refused(tmp_path):
    outside = tmp_path.parent / "outside_dir"
    outside.mkdir(exist_ok=True)
    os.symlink(outside, tmp_path / "link")
    with pytest.raises(SandboxError):
        resolve(tmp_path, "link/secret.txt")


# ═════════════ 原 test_step2.py ═════════════
import pytest
from my_harness.sandbox import SandboxError, check_write, matches

ROOTS = ["src/*", "tests/generated/*"]
DENY = ["tests/test_*.py", ".git/*"]


def test_matches_hit_and_miss():
    assert matches("src/auth/login.py", ["docs/*", "src/*"]) is True
    assert matches("README.md", ["docs/*", "src/*"]) is False
    assert matches("anything", []) is False


def test_write_inside_roots_is_allowed(tmp_path):
    assert check_write(tmp_path, "src/policy.py", ROOTS, DENY) == tmp_path.resolve() / "src" / "policy.py"


def test_write_outside_roots_is_refused(tmp_path):
    with pytest.raises(SandboxError) as e:
        check_write(tmp_path, "README.md", ROOTS, DENY)
    assert e.value.code == "PATH_NOT_WRITABLE"


def test_denied_file_is_refused(tmp_path):
    with pytest.raises(SandboxError) as e:
        check_write(tmp_path, "tests/test_policy.py", ROOTS, DENY)
    assert e.value.code == "PATH_DENY_WRITE"


def test_deny_wins_over_roots(tmp_path):
    # 同时命中白名单和黑名单：黑名单说了算
    with pytest.raises(SandboxError) as e:
        check_write(tmp_path, "src/secret.py", ["src/*"], ["src/secret.py"])
    assert e.value.code == "PATH_DENY_WRITE"


def test_escape_still_refused(tmp_path):
    with pytest.raises(SandboxError) as e:
        check_write(tmp_path, "../src/x.py", ROOTS, DENY)
    assert e.value.code == "PATH_OUTSIDE_WORKSPACE"
