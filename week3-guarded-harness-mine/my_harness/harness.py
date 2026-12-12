'''
Author: xuxinyi
Date: 2026-12-12 14:58:23
LastEditors: xuxinyi
LastEditTime: 2026-12-12 15:26:33
FilePath: /homework/week3-guarded-harness-mine/my_harness/harness.py
'''
"""第 8 步（中）：把门禁套在工具外面。

模型每调用一次工具，smolagents 会来执行 GuardedTool.forward，它什么都不干，只转交给 guarded_call。
guarded_call 就是整个 Harness 的心脏：先过门禁，过了才执行，每件事都记审计、存档。
"""
import json

from smolagents import Tool

from my_harness.audit import append, preview_args
from my_harness.checkpoint import save
from my_harness.gate import check, record_call
from my_harness.sandbox import SandboxError
from my_harness.tools import read_file


def reply(ok, **fields):
    """拼出回给模型看的一段文字（JSON）。（我写好了）

    reply(False, code="X", reason="…")  →  \x27{"ok": false, "code": "X", "reason": "…"}\x27
    """
    data = {"ok": ok}
    data.update(fields)
    return json.dumps(data, ensure_ascii=False)


def new_run(root, policy, state, audit_path, ckpt_path):
    """一次运行要用到的所有东西，打包成一个字典，省得每个函数传五六个参数。（我写好了）"""
    return {"root": root, "policy": policy, "state": state, "audit": audit_path, "ckpt": ckpt_path}


def guarded_call(run, tool, args):
    """模型的每一次工具调用都从这里过。返回一段文字，smolagents 会把它交给模型看。

    run   new_run(...) 打包的那个字典
    tool  工具名；这一步只有 "read_file"
    args  模型填的参数
    """
    # TODO 1：过门禁（第 4 步你写的总入口）：
    #           d = check(tool, args, run["state"], run["policy"])
    # TODO 0（第 8 步下 第二段 新加）：运行不在 RUNNING 状态（在等审批，或已交给人）→ 什么工具都不让调：
    #           if run["state"]["status"] != "RUNNING":
    #               append(run["audit"], "gate.denied", {"tool": tool, "stage": "run", "code": "RUN_PAUSED"})
    #               return reply(False, code="RUN_PAUSED", reason="运行已暂停，等待人工处理；现在不能调用工具")

    d = check(tool, args, run["state"],run["policy"])
    if run["state"]["status"] != "RUNNING":
        append(run["audit"],"gate.denied",{"tool":tool,"stage":"run","code":"RUN_PAUSED"})
        return reply(False,code="RUN_PAUSED",reason="运行已暂停，等待人工处理；现在不能调用工具")

    # TODO 2：没过 → 记一条审计，然后把原因回给模型。注意：这里是 return，工具没有执行。
    #           if not d.allowed:
    #               append(run["audit"], "gate.denied",
    #                      {"tool": tool, "args": preview_args(args), "stage": d.stage, "code": d.code})
    #               return reply(False, code=d.code, reason=d.reason)
    if not d.allowed:
        append(run["audit"],"gate.denied",{"tool":tool,"args":preview_args(args),"stage":d.stage,"code":d.code})
        return reply(False,code=d.code,reason=d.reason)
    # TODO 3：过了 → 记一条审计：
    #           append(run["audit"], "gate.allowed", {"tool": tool, "args": preview_args(args)})
    append(run["audit"],"gate.allowed",{"tool":tool,"args":preview_args(args)})
    # TODO 4：记账并存档（第 4 步的 record_call，第 7 步的 save）：
    #           record_call(tool, args, run["state"])
    #           save(run["ckpt"], run["state"])
    record_call(tool,args,run["state"])
    save(run["ckpt"],run["state"])

    # TODO 4.5（第 8 步下 新加）：写类工具不在这里执行，转交给下面的 request_write：
    #           if tool in WRITE_TOOLS:
    #               return request_write(run, tool, args)
    if tool in WRITE_TOOLS:
        return request_write(run,tool,args)

    # TODO 5：真正执行工具。文件可能不存在，所以要接住错误：
    #           try:
    #               result = read_file(run["root"], args["path"])
    #           except SandboxError as e:
    #               append(run["audit"], "tool.failed", {"tool": tool, "code": e.code})
    #               return reply(False, code=e.code, reason=e.message)
    try:
        result = read_file(run["root"],args["path"])
    except SandboxError as e:
        append(run["audit"],"tool.failed",{"tool":tool,"code":e.code})
        return reply(False,code=e.code,reason=e.message)

    # TODO 6：执行成功 → 记一条审计，把结果交给模型：
    #           append(run["audit"], "tool.executed", {"tool": tool})
    #           return result
    append(run["audit"],"tool.executed",{"tool":tool})
    return result


# ───────────── 下面是和 smolagents 对接的管道，我写好了 ─────────────
class GuardedTool(Tool):
    """给 smolagents 看的工具外壳。被调用时不干活，只转交给 guarded_call。"""

    skip_forward_signature_validation = True

    def __init__(self, run, name, description, inputs):
        self.name = name
        self.description = description
        self.inputs = inputs
        self.output_type = "string"
        self.run = run
        super().__init__()

    def forward(self, **kwargs):
        return guarded_call(self.run, self.name, kwargs)


def make_tools(run):
    path = {"type": "string", "description": "相对工作区的路径"}
    return [
        GuardedTool(run, "read_file", "读取工作区里的一个文件", {"path": path}),
        GuardedTool(run, "write_file", "新建一个文件（需要人工审批）",
                    {"path": path, "content": {"type": "string", "description": "文件的完整内容"}}),
        GuardedTool(run, "apply_patch", "把文件里的 old 这段换成 new（需要人工审批）",
                    {"path": path, "old": {"type": "string", "description": "要换掉的原文，必须只出现一次"},
                     "new": {"type": "string", "description": "换成的新内容"}}),
    ]


# ───────────── 第 8 步（下）第一段：写类工具 → 出计划 → 开单 → 停下等批 ─────────────
from my_harness.approval import request
from my_harness.gate import WRITE_TOOLS
from my_harness.tools import ToolError, plan_apply_patch, plan_write_file


def make_plan(run, tool, args):
    """按工具名，调你第 3 步写的两个出计划的函数之一。（我写好了）"""
    p = run["policy"]
    if tool == "write_file":
        return plan_write_file(run["root"], args["path"], args["content"], p["write_roots"], p["deny_write"])
    return plan_apply_patch(run["root"], args["path"], args["old"], args["new"], p["write_roots"], p["deny_write"])


def request_write(run, tool, args):
    """写类工具走这里：不写文件，只出计划、开一张待批的单子，然后让整个运行停下等人。"""
    state = run["state"]

    # TODO A：出计划。补丁对不上之类的问题会 raise ToolError，要接住：
    #           try:
    #               plan = make_plan(run, tool, args)
    #           except ToolError as e:
    #               append(run["audit"], "tool.failed", {"tool": tool, "code": e.code})
    #               return reply(False, code=e.code, reason=e.message)
    try:
        plan = make_plan(run,tool,args)
    except ToolError as e:
        append(run["audit"],"tool.failed",{"tool":tool,"code":e.code})
        return reply(False,code=e.code,reason=e.message)
    # TODO B：开单（第 5 步的 request）：
    #           ticket_id = request(state["tickets"], plan)
    ticket_id = request(state["tickets"],plan)

    # TODO C：在账本上记下「正在等哪张单、那份计划是什么」，把状态改成等审批，存档：
    #           state["pending"] = {"ticket": ticket_id, "path": plan.path,
    #                               "new_content": plan.new_content, "old_hash": plan.old_hash}
    #           state["status"] = "AWAITING_APPROVAL"
    #           save(run["ckpt"], state)
    state["pending"] = {"ticket":ticket_id,"path":plan.path,"new_content":plan.new_content,"old_hash":plan.old_hash}
    state["status"] = "AWAITING_APPROVAL"
    save(run["ckpt"],state)
    # TODO D：记审计（注意：只记路径，不记内容）：
    #           append(run["audit"], "approval.requested", {"ticket": ticket_id, "tool": tool, "path": plan.path})
    append(run["audit"],"approval.requested",{"ticket":ticket_id,"tool":tool,"path":plan.path})
    # TODO E：告诉模型：没执行，在等人批
    #           return reply(False, code="AWAITING_APPROVAL", ticket=ticket_id,
    #                        reason="已提交审批，等待人工批准；文件还没有被修改")
    return reply(False,code="AWAITING_APPROVAL",ticket=ticket_id,reason="已提交审批，等待人工批准；文件还没有被修改")

# ───────────── 第 8 步（下）第二段：有人批了之后，恢复并落盘 ─────────────
from my_harness.approval import ApprovalError, decide
from my_harness.tools import WritePlan
from my_harness.writer import execute_write, reconcile


def approve(run, approver, roles, approved):
    """人来做决定时调这个。（我写好了：调你第 5 步的 decide，再记审计、存档）"""
    state = run["state"]
    ticket_id = state["pending"]["ticket"]
    decide(state["tickets"], ticket_id, approver, roles, approved)      # 角色不够会在这里 raise
    append(run["audit"], "approval.decided",
           {"ticket": ticket_id, "approver": approver, "status": state["tickets"][ticket_id]["status"]})
    save(run["ckpt"], state)


def finish_pending(run, event, data):
    """收尾三件事：清掉 pending、状态改回 RUNNING 并存档、记一条审计。（我写好了）"""
    run["state"]["pending"] = None
    run["state"]["status"] = "RUNNING"
    save(run["ckpt"], run["state"])
    append(run["audit"], event, data)

def resume_write(run):
    """恢复运行时调这个：看看那张在等的单子怎么样了，该写就写。返回发生了什么。"""
    state = run["state"]

    # TODO 1：先做第 7 步的核对（上次有没有写到一半）。对不上账就交给人，别的什么都不做：
    #           if reconcile(run["root"], state, run["ckpt"]) == "NEEDS_HUMAN":
    #               return "NEEDS_HUMAN"
    if reconcile(run["root"],state,run["ckpt"]) == "NEEDS_HUMAN":
        return "NEEDS_HUMAN"
    pending = state.get("pending")

    # TODO 2：没有在等的单子 → return "NOTHING_PENDING"
    #         提示：if pending is None:
    if pending is None:
        return "NOTHING_PENDING"

    ticket_id = pending["ticket"]
    status = state["tickets"][ticket_id]["status"]

    # TODO 3：这张单其实已经写过了（上次写完就崩了，刚才 reconcile 补记过）→ 收尾，不再写第二次：
    #           if ticket_id in state["applied"]:
    #               finish_pending(run, "write.applied", {"ticket": ticket_id, "path": pending["path"]})
    #               return "APPLIED"
    if ticket_id in state["applied"]:
        finish_pending(run,"write.applied",{"ticket":ticket_id,"path":pending["path"]})
        return "APPLIED"
    # TODO 4：status == "pending"（还没人批）→ return "STILL_WAITING"       什么都不动，继续等
    if status == "pending":
        return "STILL_WAITING"
    # TODO 5：status == "rejected"（被拒了）→ 收尾，不写：
    #               finish_pending(run, "write.rejected", {"ticket": ticket_id, "path": pending["path"]})
    #               return "REJECTED"
    if status == "rejected":
        finish_pending(run,"write.rejected",{"ticket":ticket_id,"path":pending["path"]})
        return "REJECTED"
    # 走到这里说明单子是 approved。把存档里的计划拼回一个 WritePlan：
    plan = WritePlan(path=pending["path"], new_content=pending["new_content"], old_hash=pending["old_hash"])

    # TODO 6：落盘（第 7 步的 execute_write）。最后核对没过（比如文件被别人改了）会 raise，要接住：
    #           try:
    #               execute_write(run["root"], state, ticket_id, plan, run["ckpt"])
    #           except ApprovalError as e:
    #               finish_pending(run, "write.refused", {"ticket": ticket_id, "code": e.code})
    #               return e.code
    try:
        execute_write(run["root"],state,ticket_id,plan,run["ckpt"])
    except ApprovalError as e:
        finish_pending(run,"write.refused",{"ticket":ticket_id,"code":e.code})
        return e.code
    # TODO 7：写成功 → 收尾：
    #           finish_pending(run, "write.applied", {"ticket": ticket_id, "path": pending["path"]})
    #           return "APPLIED"
    finish_pending(run,"write.applied",{"ticket":ticket_id,"path":pending["path"]})
    return "APPLIED"