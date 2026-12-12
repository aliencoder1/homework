"""登录路由：取参数、做非空校验、把业务结果映射成状态码。"""
from src.services.auth_service import AuthError, login


def handle_login(body: dict) -> tuple[int, dict]:
    email = body.get("email")
    password = body.get("password")
    if not email or not password:
        return 400, {"error": "email_and_password_required"}
    try:
        result = login(email, password)
    except AuthError:
        return 401, {"error": "invalid_credentials"}
    return 200, result
