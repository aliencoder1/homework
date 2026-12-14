"""登录会话的单元测试。

统一入口见 docs/testing-guide.md：python -m pytest tests/auth/test_session.py -q
"""

from app.session import SESSION_TTL_SECONDS, is_session_valid, refresh_expiry


def test_valid_before_expiry():
    """到期前一秒，会话仍然有效。"""
    assert is_session_valid(now=999, expires_at=1000) is True


def test_expire_boundary():
    """恰好到期（now == expires_at）视为已过期。"""
    assert is_session_valid(now=1000, expires_at=1000) is False


def test_refresh_extends_ttl():
    """续期后的到期时间 = 请求时刻 + 30 分钟。"""
    assert refresh_expiry(now=1000) == 1000 + SESSION_TTL_SECONDS
    assert SESSION_TTL_SECONDS == 30 * 60
