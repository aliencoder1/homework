'''
Author: xuxinyi
Date: 2026-12-12 14:01:20
LastEditors: xuxinyi
LastEditTime: 2026-12-12 14:11:55
FilePath: /homework/week3-guarded-harness-mine/my_harness/approval.py
'''
"""第 5 步：审批单。写入计划要先有人批准，批准的是哪份内容，写进去的就必须是哪份。

一张单子的一生：  pending（待批） → approved（已批） → consumed（已用）
                                  ↘ rejected（已拒）
"""
import uuid

from my_harness.tools import sha256_text

APPROVER_ROLES = {"tech_lead"}   # 只有这些角色的人批了才算数


class ApprovalError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def request(tickets, plan):
    """为一份写入计划开一张待批的单子，返回单号。（这个函数我写好了，读懂就行）

    tickets  所有单子，是个字典：{单号: 单子}
    plan     第 3 步的 WritePlan
    """
    ticket_id = uuid.uuid4().hex[:8]            # 随机生成一个 8 位单号
    tickets[ticket_id] = {
        "id": ticket_id,
        "status": "pending",
        "path": plan.path,
        "content_hash": sha256_text(plan.new_content),   # 批的是哪份内容（记指纹，不记全文）
        "old_hash": plan.old_hash,                       # 开单时文件是什么样
        "approver": None,
    }
    return ticket_id


def decide(tickets, ticket_id, approver, roles, approved):
    """有人对单子做决定。

    approver  谁，比如 "lead-1"
    roles     这个人的角色列表，比如 ["tech_lead"]
    approved  True 批准 / False 拒绝
    """
    ticket = tickets[ticket_id]

    # TODO 1：单子不是 "pending" 状态 → raise ApprovalError("APPROVAL_NOT_PENDING", ...)
    #         （已经决定过的单子不能再改）
    if ticket["status"] != "pending":
        raise ApprovalError("APPROVAL_NOT_PENDING", f"单子不是待批状态: {ticket_id}")
    # TODO 2：这个人的角色都不在 APPROVER_ROLES 里 → raise ApprovalError("APPROVER_ROLE_DENIED", ...)
    #         提示：先设 ok = False，然后 for role in roles: 如果 role in APPROVER_ROLES 就 ok = True
    #         最后 if not ok: raise ...
    for role in roles:
        if role in APPROVER_ROLES:
            break
    else:
        raise ApprovalError("APPROVER_ROLE_DENIED", f"没有权限批准: {approver}")
    # TODO 3：approved 为 True  → ticket["status"] = "approved"
    #         否则              → ticket["status"] = "rejected"
    if approved:
        ticket["status"] = "approved"
    else:
        ticket["status"] = "rejected"
    # TODO 4：ticket["approver"] = approver
    ticket["approver"] = approver

def consume(tickets, ticket_id, plan, current_hash):
    """落盘前的最后核对：这张单子能不能用来执行这份计划。能用就标成 consumed。

    plan          现在准备写的那份计划
    current_hash  文件此刻的指纹（文件不存在就是 ""）
    """
    ticket = tickets[ticket_id]

    # TODO 5：状态是 "consumed"     → raise ApprovalError("APPROVAL_ALREADY_CONSUMED", ...)   一张单只能用一次
    if ticket["status"] == "consumed":
        raise ApprovalError("APPROVAL_ALREADY_CONSUMED",f"单子已被使用: {ticket_id}")
    # TODO 6：状态不是 "approved"   → raise ApprovalError("APPROVAL_NOT_APPROVED", ...)       没批或被拒
    if ticket["status"] != "approved":
        raise ApprovalError("APPROVAL_NOT_APPROVED", f"单子未被批准: {ticket_id}")
    # TODO 7：sha256_text(plan.new_content) 不等于 ticket["content_hash"]
    #                               → raise ApprovalError("APPROVAL_CONTENT_MISMATCH", ...)   要写的不是批的那份
    if sha256_text(plan.new_content) != ticket["content_hash"]:
        raise ApprovalError("APPROVAL_CONTENT_MISMATCH", f"要写的内容和单子不符: {ticket_id}")
    # TODO 8：current_hash 不等于 ticket["old_hash"]
    #                               → raise ApprovalError("STALE_APPROVAL", ...)              批完之后文件被别人改过
    if current_hash != ticket["old_hash"]:
        raise ApprovalError("STALE_APPROVAL", f"文件已被修改: {ticket_id}")
    # TODO 9：都没问题 → ticket["status"] = "consumed"
    ticket["status"] = "consumed"
