'''
Author: xuxinyi
Date: 2026-12-11 19:38:04
LastEditors: xuxinyi
LastEditTime: 2026-12-11 20:55:48
FilePath: /homework/week3-guarded-harness-mine/my_harness/sandbox.py
'''
"""第 1 步：路径边界。模型给一个路径，程序判断它是不是还在工作区里。"""
from pathlib import Path


class SandboxError(Exception):
    """带错误码的拒绝。code 给程序看，message 给模型看。"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def resolve(root, rel_path):
    """把模型给的相对路径变成工作区里的真实路径；出了工作区就拒绝。

    root      工作区目录，比如 "/tmp/demo"
    rel_path  模型给的路径，比如 "src/login.py"
    返回      一个 Path，指向工作区里的那个文件
    """
    root = Path(root).resolve()

    # TODO 1：如果 rel_path 以 "/" 开头，说明是绝对路径，拒绝：
    #         raise SandboxError("PATH_OUTSIDE_WORKSPACE", "只接受相对路径")
    if Path(rel_path).is_absolute():
        raise SandboxError("PATH_OUTSIDE_WORKSPACE", "只接受相对路径")

    # TODO 2：把 root 和 rel_path 拼起来，再 .resolve()，存进变量 target
    #         （resolve 会把 ".." 算掉，也会跟着符号链接走到真实位置）
    target = (root / rel_path).resolve()
    
    # TODO 3：如果 target 不在 root 里面，拒绝（错误码同上）
    #         提示：target.is_relative_to(root) 返回 True / False
    if not target.is_relative_to(root):
        raise SandboxError("PATH_OUTSIDE_WORKSPACE", "只接受工作区里的路径")

    # TODO 4：return target
    return target


# ───────────── 第 2 步：哪些文件能写 ─────────────
from fnmatch import fnmatch  # fnmatch("src/a.py", "src/*") → True；这里的 * 也能跨过 "/"


def matches(rel, patterns):
    """rel 是否命中 patterns 里的任意一条规则。

    rel       相对路径字符串，比如 "src/auth/login.py"
    patterns  规则列表，比如 ["src/*", "docs/*"]
    """
    # TODO 1：遍历 patterns，只要有一条 fnmatch(rel, 规则) 为 True 就 return True
    # TODO 2：都没命中，return False
    for pattern in patterns:
        if fnmatch(rel, pattern):
            return True 
    return False


def check_write(root, rel_path, write_roots, deny_write):
    """这个路径能不能写。能写返回真实路径，不能写就抛 SandboxError。

    write_roots  允许写的范围（白名单），比如 ["src/*"]
    deny_write   明确禁止写的（黑名单），比如 ["tests/*"]
    """
    root = Path(root).resolve()
    target = resolve(root, rel_path)              # 第 1 步：先保证没出工作区
    rel = target.relative_to(root).as_posix()     # 变回 "src/a.py" 这种相对写法，方便和规则比

    # TODO 3：如果 rel 命中 deny_write → raise SandboxError("PATH_DENY_WRITE", ...)
    # TODO 4：如果 rel 没命中 write_roots → raise SandboxError("PATH_NOT_WRITABLE", ...)
    # TODO 5：return target
    if matches(rel, deny_write):
        raise SandboxError("PATH_DENY_WRITE", f"禁止写入 {rel}")
    if not matches(rel, write_roots):
        raise SandboxError("PATH_NOT_WRITABLE", f"禁止写入 {rel}")
    return target