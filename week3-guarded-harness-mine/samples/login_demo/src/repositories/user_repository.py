"""用户仓储：这里用内存列表代替数据库。"""
USERS = [
    {"id": 1, "email": "alice@example.com", "password_hash": "hash:alice-pass", "role": "admin"},
    {"id": 2, "email": "bob@example.com", "password_hash": "hash:bob-pass", "role": "member"},
]


def find_by_email(email: str) -> dict | None:
    for user in USERS:
        if user["email"] == email:
            return user
    return None
