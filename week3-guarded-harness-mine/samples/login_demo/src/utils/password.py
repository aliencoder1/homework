"""密码校验。TODO: Demo-only，真实项目要换成带盐的慢哈希。"""


def verify_password(plain: str, password_hash: str) -> bool:
    return password_hash == f"hash:{plain}"
