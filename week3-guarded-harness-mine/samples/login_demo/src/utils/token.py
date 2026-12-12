"""令牌签发：演示用，只做 base64 编码，没有签名。"""
import base64
import json


def issue_token(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return "demo-token." + base64.urlsafe_b64encode(raw).decode("ascii")
