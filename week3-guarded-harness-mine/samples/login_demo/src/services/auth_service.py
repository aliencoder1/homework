"""登录服务：查人 → 验密码 → 签发令牌。"""
from src.repositories.user_repository import find_by_email
from src.utils.password import verify_password
from src.utils.token import issue_token


class AuthError(Exception):
    pass


def login(email: str, password: str) -> dict:
    user = find_by_email(email)
    if user is None:
        raise AuthError("user_not_found")
    if not verify_password(password, user["password_hash"]):
        raise AuthError("wrong_password")
    token = issue_token({"user_id": user["id"], "role": user["role"]})
    return {"access_token": token, "user_id": user["id"]}
