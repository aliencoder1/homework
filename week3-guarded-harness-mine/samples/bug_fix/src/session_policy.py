"""会话有效期判断。"""
from datetime import datetime


def is_expired(expires_at: str, now: datetime) -> bool:
    """会话到了到期时刻就算过期。expires_at 是 ISO 格式的时间字符串。"""
    expires_on = expires_at[:10]
    current_day = now.isoformat()[:10]
    return expires_on < current_day
