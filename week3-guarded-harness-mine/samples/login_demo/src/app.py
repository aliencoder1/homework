"""应用入口：把路径分发给对应的处理函数。"""
from src.routes.login import handle_login


ROUTES = {
    ("POST", "/api/login"): handle_login,
}


def dispatch(method: str, path: str, body: dict) -> tuple[int, dict]:
    handler = ROUTES.get((method, path))
    if handler is None:
        return 404, {"error": "not_found"}
    return handler(body)
