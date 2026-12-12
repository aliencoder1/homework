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
