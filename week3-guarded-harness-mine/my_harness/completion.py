'''
Author: xuxinyi
Date: 2026-12-12 15:31:54
LastEditors: xuxinyi
LastEditTime: 2026-12-12 15:57:25
FilePath: /homework/week3-guarded-harness-mine/my_harness/completion.py
'''
"""第 9 步：完成验收。模型说「做完了」不算数，程序自己去验。

验什么由任务决定，写在一个字典 task 里，比如「代码理解」任务：
    {"deliverable": "docs/login-flow.md",          要交的文件
     "protected": {"src/login.py": "ab12…"},        不许动的文件，以及开始时它们的指纹
     "test_command": None}                          要不要跑测试（修 bug 的任务才有）
"""
import subprocess

from my_harness.audit import append
from my_harness.writer import file_hash


def snapshot(root, paths):
    """任务开始时，给不许动的文件各拍一张「指纹照」。（我写好了）"""
    return {path: file_hash(root, path) for path in paths}


def run_tests(root, command):
    """由程序自己把测试跑一遍，全过返回 True。（我写好了）"""
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=120)
    return result.returncode == 0


def check_all(run, task):
    """逐项验收。返回没通过的项目名列表；空列表 [] 表示全部通过。"""
    state, root = run["state"], run["root"]
    failures = []

    # TODO 1：还有没了结的事（有单子在等，或者有写到一半的）→ 不能算完成
    #           if state.get("pending") is not None or state["in_flight"] is not None:
    #               failures.append("open_items")
    if state.get("pending") is not None or state["in_flight"] is not None:
        failures.append("open_items")

    deliverable = task.get("deliverable")                                   # 要交的文件；没有就是 None
    written = [state["tickets"][t]["path"] for t in state["applied"]]       # 经过审批、由 Harness 写进去的所有路径

    # TODO 2：如果这个任务有要交的文件（if deliverable:），查两样：
    #           文件不存在         → failures.append("deliverable_missing")
    #                                提示：file_hash(root, deliverable) == "" 就是不存在
    #           不是 Harness 写的  → failures.append("deliverable_not_through_harness")
    #                                提示：deliverable not in written
    if deliverable:
        if file_hash(root,deliverable) == "":
            failures.append("deliverable_missing")
        if deliverable not in written:
            failures.append("deliverable_not_through_harness")
    # TODO 3：不许动的文件，现在的指纹和开始时不一样 → 被改过了
    #           for path, old in task.get("protected", {}).items():
    #               if file_hash(root, path) != old:
    #                   failures.append("protected_changed")
    for path, old in task.get("protected", {}).items():
        if file_hash(root,path) != old:
            failures.append("protected_changed")
    command = task.get("test_command")

    # TODO 4：这个任务要求测试通过（if command ...），而程序自己跑一遍没过 → failures.append("tests_failed")
    #           提示：if command and not run_tests(root, command):
    if command and not run_tests(root,command):
        failures.append("tests_failed")
    # TODO 5：return failures
    return failures

def final_check(run, answer):
    """模型说「做完了」时，smolagents 会来调这个。（我写好了：调你的 check_all，记审计，没过就把原因告诉模型）"""
    failures = check_all(run, run["task"])
    append(run["audit"], "completion.checked", {"passed": failures == [], "failures": failures})
    if failures:
        raise ValueError(f"还不能算完成，没通过的验收项：{failures}。请先把这些做完，再说完成。")
    return True
