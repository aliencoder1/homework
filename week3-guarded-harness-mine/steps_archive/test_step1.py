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
