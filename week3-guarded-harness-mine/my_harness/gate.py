'''
Author: xuxinyi
Date: 2026-12-12 13:32:39
LastEditors: xuxinyi
LastEditTime: 2026-12-12 14:00:36
FilePath: /homework/week3-guarded-harness-mine/my_harness/gate.py
'''
"""第 4 步：门禁。模型发来一次工具调用，先在这里过关，过了才轮到工具执行。

这一步只写第一关：契约（工具名对不对、参数齐不齐、类型对不对）。
"""
from dataclasses import dataclass


@dataclass
class GateDecision:
    """门禁的结论。和前面不同：这里不抛错，而是返回一个结论，由调用方决定怎么办。"""

    allowed: bool      # True 放行，False 拒绝
    code: str = "OK"   # 给程序看的错误码
    reason: str = ""   # 给模型看的说明
    stage: str = ""    # 是哪一关拒绝的："contract" / "budget" / "sandbox" / "approval"


def allow():
    return GateDecision(allowed=True)


def deny(stage, code, reason):
    return GateDecision(allowed=False, code=code, reason=reason, stage=stage)


# 每个工具要哪些参数、各是什么类型。这就是「契约」。
TOOL_SPECS = {
    "read_file":   {"path": str},
    "write_file":  {"path": str, "content": str},
    "apply_patch": {"path": str, "old": str, "new": str},
}


def check_contract(tool, args):
    """第一关：契约。

    tool  工具名，比如 "read_file"
    args  模型填的参数，是个字典，比如 {"path": "src/a.py"}
    返回  GateDecision
    """
    # TODO 1：tool 不在 TOOL_SPECS 里 → return deny("contract", "UNKNOWN_TOOL", ...)
    if tool not in TOOL_SPECS:
        return deny("contract", "UNKNOWN_TOOL", f"未知工具: {tool}")

    spec = TOOL_SPECS[tool]          # 这个工具的契约，比如 {"path": str}

    # TODO 2：遍历契约里的每一项：for name, typ in spec.items():  查缺的
    #           name 不在 args 里                → return deny("contract", "MISSING_ARGUMENT", ...)
    #           args[name] 的类型不是 typ        → return deny("contract", "INVALID_ARGUMENT", ...)
    #         提示：isinstance(args[name], typ) 返回 True / False
    for name,typ in spec.items():
        if name not in args:
            return deny("contract", "MISSING_ARGUMENT", f"缺少参数: {name}")
        if not isinstance(args[name], typ):
            return deny("contract", "INVALID_ARGUMENT", f"参数类型错误: {name} 应该是 {typ.__name__}")

    # TODO 3：遍历模型给的每个参数名：for name in args: 查多出来的参数
    #           name 不在 spec 里                → return deny("contract", "UNKNOWN_ARGUMENT", ...)
    for name in args:
        if name not in spec:
            return deny("contract", "UNKNOWN_ARGUMENT", f"未知参数: {name}")

    # TODO 4：都没问题 → return allow()
    return allow()


# ───────────── 第 4 步（中）：第二关 预算 ─────────────
import json


def call_key(tool, args):
    """把一次调用变成一个字符串，用来认出「同一个调用又来了」。

    call_key("read_file", {"path": "a.py"})  →  'read_file:{"path": "a.py"}'
    """
    return tool + ":" + json.dumps(args, sort_keys=True, ensure_ascii=False)


def new_state():
    """一次运行的账本。先只记两样。"""
    return {
        "tool_calls": 0,     # 到现在一共执行了几次工具
        "call_counts": {},   # 每种调用各执行了几次，比如 {'read_file:{"path": "a.py"}': 2}
    }


def check_budget(tool, args, state, max_tool_calls, max_repeated_call):
    """第二关：预算。只看账本，不改账本。"""
    # TODO 1：state["tool_calls"] 已经 >= max_tool_calls
    #         → return deny("budget", "MAX_TOOL_CALLS", ...)
    if state["tool_calls"] >= max_tool_calls:
        return deny("budget", "MAX_TOOL_CALLS", f"工具调用次数已达上限: {max_tool_calls}")

    # TODO 2：算出这次调用的 key = call_key(tool, args)
    #         取出它已经执行过几次：count = state["call_counts"].get(key, 0)
    #         （.get(key, 0) 的意思：字典里有这个 key 就取它的值，没有就当 0）
    key = call_key(tool, args)
    count = state["call_counts"].get(key, 0)

    # TODO 3：count 已经 >= max_repeated_call
    #         → return deny("budget", "REPEATED_TOOL_CALL", ...)
    if count >= max_repeated_call:
        return deny("budget", "REPEATED_TOOL_CALL", f"同一个调用次数已达上限: {max_repeated_call}")

    # TODO 4：return allow()
    return allow()


def record_call(tool, args, state):
    """工具真的执行之后，记一笔账。"""
    # TODO 5：state["tool_calls"] 加 1
    # TODO 6：key = call_key(tool, args)
    #         state["call_counts"][key] = 原来的次数（没有就当 0）再加 1
    state["tool_calls"] += 1
    key = call_key(tool, args)
    state["call_counts"][key] =   state["call_counts"].get(key,0)  + 1


# ───────────── 第 4 步（下）：第三关 边界，再把三关串起来 ─────────────
from my_harness.sandbox import SandboxError, check_write, resolve

WRITE_TOOLS = {"write_file", "apply_patch"}   # 会改文件的工具


def check_sandbox(tool, args, root, write_roots, deny_write):
    """第三关：边界。第 1、2 步的检查出问题是 raise；这里接住它，转成 GateDecision。"""
    try:
        # ← 删掉这行，换成 TODO 1
        # TODO 1：如果 tool 在 WRITE_TOOLS 里 → 调 check_write(root, args["path"], write_roots, deny_write)
        #         否则（读类工具）          → 调 resolve(root, args["path"])
        #         两个都不用接返回值：它们没 raise 就说明没问题
        if tool in WRITE_TOOLS:
            check_write(root, args["path"], write_roots, deny_write)
        else:
            resolve(root, args["path"])
    except SandboxError as e:
        # ← 删掉这行，换成 TODO 2
        # TODO 2：return deny("sandbox", e.code, e.message)
        return deny("sandbox", e.code, e.message)
    # TODO 3：return allow()
    return allow()


def check(tool, args, state, policy):
    """门禁总入口：契约 → 预算 → 边界，按顺序过；哪一关不过，就把那一关的结论交出去。

    policy 是一个字典，装着这次任务的规矩：
        {"root": ..., "write_roots": [...], "deny_write": [...],
         "max_tool_calls": 20, "max_repeated_call": 2}
    """
    # TODO 4：第一关
    #         d = check_contract(tool, args)
    #         if not d.allowed:
    #             return d
    d=check_contract(tool, args)
    if not d.allowed:
        return d
    # TODO 5：第二关 check_budget(tool, args, state, policy["max_tool_calls"], policy["max_repeated_call"])
    #         写法同上
    d=check_budget(tool, args, state, policy["max_tool_calls"], policy["max_repeated_call"])
    if not d.allowed:
        return d
    # TODO 6：第三关 check_sandbox(tool, args, policy["root"], policy["write_roots"], policy["deny_write"])
    #         写法同上
    d=check_sandbox(tool, args, policy["root"], policy["write_roots"], policy["deny_write"])
    if not d.allowed:
        return d
    # TODO 7：三关都过 → return allow()
    return allow()
