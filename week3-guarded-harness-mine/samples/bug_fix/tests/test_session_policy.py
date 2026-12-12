from datetime import datetime

from src.session_policy import is_expired


def test_expired_yesterday():
    assert is_expired("2026-01-01T12:00:00", datetime(2026, 1, 2, 9, 0, 0)) is True


def test_not_expired_tomorrow():
    assert is_expired("2026-01-03T12:00:00", datetime(2026, 1, 2, 9, 0, 0)) is False


def test_not_expired_later_today():
    assert is_expired("2026-01-02T12:00:00", datetime(2026, 1, 2, 9, 0, 0)) is False


def test_expired_earlier_today():
    assert is_expired("2026-01-02T08:00:00", datetime(2026, 1, 2, 9, 0, 0)) is True


def test_expired_at_exact_moment():
    assert is_expired("2026-01-02T09:00:00", datetime(2026, 1, 2, 9, 0, 0)) is True
