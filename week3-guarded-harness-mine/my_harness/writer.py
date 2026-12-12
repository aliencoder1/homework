'''
Author: xuxinyi
Date: 2026-12-12 14:25:25
LastEditors: xuxinyi
LastEditTime: 2026-12-12 14:47:44
FilePath: /homework/week3-guarded-harness-mine/my_harness/writer.py
'''
"""第 7 步（下）：真正落盘，以及崩溃后的核对。

落盘有两件事要做：①把文件写进磁盘  ②在账本上记「这张单子已经写了」。
这两件事不可能同时完成。如果做完①、还没做②时程序崩了，账本会以为没写，恢复后就会再写一遍。

办法：写之前先在账本上记一笔「我正要写这个」（in_flight），并存档。
恢复时如果发现这一笔还在，就去看文件实际是什么样，再决定怎么办。
"""
from my_harness.approval import consume
from my_harness.checkpoint import save
from my_harness.gate import new_state
from my_harness.sandbox import resolve
from my_harness.tools import sha256_text


def new_run_state():
    """一次运行的完整账本：在第 4 步的账本上再加几项。（我写好了）"""
    state = new_state()
    state["status"] = "RUNNING"
    state["tickets"] = {}       # 所有审批单（第 5 步的 tickets 放在这里，跟着账本一起存档）
    state["applied"] = []       # 已经写进磁盘的单号
    state["in_flight"] = None   # 「正要写」的那一笔；没有就是 None
    return state


def file_hash(root, path):
    """文件此刻的指纹；文件不存在返回 ""。（我写好了）"""
    target = resolve(root, path)
    if not target.is_file():
        return ""
    return sha256_text(target.read_text(encoding="utf-8"))


def execute_write(root, state, ticket_id, plan, ckpt_path):
    """按一张已批准的单子，把计划写进磁盘。"""
    pre_hash = file_hash(root, plan.path)                     # 写之前文件的指纹

    # TODO 1：最后核对并用掉单子（第 5 步你写的函数）：
    #           consume(state["tickets"], ticket_id, plan, pre_hash)
    consume(state["tickets"], ticket_id, plan, pre_hash)

    # TODO 2：写之前先记一笔，并存档：
    #           state["in_flight"] = {"ticket": ticket_id, "path": plan.path,
    #                                 "pre_hash": pre_hash,
    #                                 "post_hash": sha256_text(plan.new_content)}
    #           save(ckpt_path, state)
    state["in_flight"] = {"ticket":ticket_id,"path":plan.path,"pre_hash":pre_hash,"post_hash":sha256_text(plan.new_content)}
    save(ckpt_path, state)
    # TODO 3：真正写文件：
    #           target = resolve(root, plan.path)
    #           target.parent.mkdir(parents=True, exist_ok=True)     ← 上级文件夹不存在就建出来
    #           target.write_text(plan.new_content, encoding="utf-8")
    target = resolve(root,plan.path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(plan.new_content,encoding="utf-8")
    # TODO 4：写完了，记账并存档：
    #           state["applied"].append(ticket_id)
    #           state["in_flight"] = None
    #           save(ckpt_path, state)
    state["applied"].append(ticket_id)
    state["in_flight"] = None
    save(ckpt_path,state)


def reconcile(root, state, ckpt_path):
    """恢复运行时先调这个：看看上次有没有「正要写」却没记完账的。返回发生了什么。"""
    flight = state["in_flight"]

    # TODO 5：flight 是 None（上次没有写到一半的）→ return "CLEAN"
    #         提示：if flight is None:
    if flight is None:
        return "CLEAN"
    now = file_hash(root, flight["path"])        # 文件现在实际的指纹

    # TODO 6：now == flight["post_hash"]         文件已经是写完的样子 → 其实写成功了，只是没来得及记账
    #           把 flight["ticket"] 加进 state["applied"]
    #           state["in_flight"] = None
    #           save(ckpt_path, state)
    #           return "BACKFILLED"
    if now == flight["post_hash"]:
        state["applied"].append(flight["ticket"])
        state["in_flight"] = None
        save(ckpt_path,state)
        return "BACKFILLED"
        
    # TODO 7：now == flight["pre_hash"]          文件还是写之前的样子 → 根本没写
    #           把那张单子的状态改回 "approved"：state["tickets"][flight["ticket"]]["status"] = "approved"
    #           state["in_flight"] = None
    #           save(ckpt_path, state)
    #           return "NOT_APPLIED"
    if now == flight["pre_hash"]:
      state["tickets"][flight["ticket"]]["status"] = "approved"
      state["in_flight"] = None
      save(ckpt_path,state)
      return "NOT_APPLIED"

    # TODO 8：两个都不是（文件成了第三种样子）→ 程序判断不了，交给人
    #           state["status"] = "NEEDS_HUMAN"
    #           save(ckpt_path, state)
    #           return "NEEDS_HUMAN"
    state["status"] = "NEEDS_HUMAN"
    save(ckpt_path,state)
    return "NEEDS_HUMAN"