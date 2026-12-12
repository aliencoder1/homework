'''
Author: xuxinyi
Date: 2026-12-11 20:57:13
LastEditors: xuxinyi
LastEditTime: 2026-12-12 13:31:55
FilePath: /homework/week3-guarded-harness-mine/my_harness/tools.py
'''
"""第 3 步：工具。读类工具直接干活；写类工具不写文件，只交出一份「写入计划」。"""
import hashlib
from dataclasses import dataclass

from my_harness.sandbox import SandboxError, check_write, resolve


class ToolError(Exception):
    """工具自己发现的问题（比如补丁对不上）。和 SandboxError 一样带 code。"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def sha256_text(text):
    """给一段文字算指纹。内容差一个字，指纹就完全不同。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class WritePlan:
    """写入计划：想把哪个文件改成什么样。只是一张纸，还没动磁盘。"""

    path: str          # 相对路径，比如 "src/policy.py"
    new_content: str   # 写完之后文件的完整内容
    old_hash: str      # 计划制定时文件的指纹；文件还不存在就是 ""


def read_file(root, path):
    """读类工具：返回文件内容。"""
    target = resolve(root, path)
    # TODO 1：如果 target 不是一个存在的文件 → raise SandboxError("FILE_NOT_FOUND", ...)
    #         提示：target.is_file() 返回 True / False
    # TODO 2：return target.read_text(encoding="utf-8")
    if not target.is_file():
        raise SandboxError("FILE_NOT_FOUND", f"文件不存在: {path}")
    return target.read_text(encoding="utf-8")


def plan_write_file(root, path, content, write_roots, deny_write):
    """写类工具：新建文件。只返回 WritePlan，不写磁盘。"""
    target = check_write(root, path, write_roots, deny_write)   # 第 2 步：先查能不能写
    # TODO 3：如果 target 已经存在 → raise ToolError("FILE_EXISTS", ...)
    #         提示：target.exists()
    # TODO 4：return WritePlan(path=path, new_content=content, old_hash="")
    if target.exists():
        raise ToolError("FILE_EXISTS", f"文件已存在: {path}")
    return WritePlan(path=path, new_content=content, old_hash="")


def plan_apply_patch(root, path, old, new, write_roots, deny_write):
    """写类工具：把文件里的 old 这段换成 new。只返回 WritePlan，不写磁盘。"""
    check_write(root, path, write_roots, deny_write)
    text = read_file(root, path)          # 用你上面写的 read_file
    n = text.count(old)                   # old 在文件里出现了几次
    # TODO 5：n == 0 → raise ToolError("PATCH_NOT_FOUND", ...)   文件里没有这段
    # TODO 6：n > 1  → raise ToolError("PATCH_AMBIGUOUS", ...)   有好几处，不知道改哪处
    # TODO 7：return WritePlan(path=path,
    #                          new_content=text.replace(old, new),
    #                          old_hash=sha256_text(text))
    if n == 0:
        raise ToolError("PATCH_NOT_FOUND", f"文件里没有这段: {old}")
    if n > 1:
        raise ToolError("PATCH_AMBIGUOUS", f"文件里有多处这段: {old}")
    return WritePlan(path=path,
                     new_content=text.replace(old, new),
                     old_hash=sha256_text(text))
