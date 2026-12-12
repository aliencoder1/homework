"""用真实模型（DeepSeek）跑任务。模型自己决定读什么、改什么；你写的 Harness 管门禁、审批、存档、验收。

和 3.7 一样分几条命令，中间那条由人来做：
    python real_run.py start fix          开始「测试修复」任务（换成 understand 就是「代码理解」）
    python real_run.py show fix           看现在停在哪、在等批的修改长什么样
    python real_run.py approve fix        批准（加 --reject 是拒绝）
    python real_run.py resume fix         恢复：落盘，让模型接着干
    python real_run.py audit fix          看审计日志
"""
import difflib
import os
import shutil
import sys
from pathlib import Path

from my_harness.approval import ApprovalError
from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.completion import final_check, run_tests, snapshot
from my_harness.harness import approve, new_run
from my_harness.real_model import real_model
from my_harness.runner import resume_run, start_run
from my_harness.writer import new_run_state

HERE = Path(__file__).parent
TEST_CMD = [sys.executable, "-m", "pytest", "-q", "tests"]
RULES = ("\n\n规则：你只有 read_file、write_file、apply_patch 三个工具。写文件和打补丁需要人工审批，"
         "提交后会收到 AWAITING_APPROVAL，这时停下等待即可。工具返回 ok=false 时请读 reason 并改正，不要原样重试。"
         "全部做完后调用 final_answer。")
TASKS = {
    "fix": {
        "sample": "bug_fix",
        "text": "这个仓库有测试失败。请读代码找到原因，修复 src/ 下的源码，让 tests/ 里的测试全部通过。不许修改 tests/ 下的任何文件。",
        "write_roots": ["src/*"], "deny_write": ["tests/*"],
        "deliverable": None, "protected": ["tests/test_session_policy.py"], "test_command": TEST_CMD,
    },
    "understand": {
        "sample": "login_demo",
        "text": "请读懂这个仓库的登录流程（从路由到校验密码到签发令牌），写成一份说明文档 docs/login-flow.md，文档里要写出涉及的文件路径。不许修改 src/ 下的任何文件。",
        "write_roots": ["docs/*"], "deny_write": ["src/*"],
        "deliverable": "docs/login-flow.md", "protected": None, "test_command": None,
    },
}


def paths(name):
    data = HERE / ".harness_real" / name
    return data, data / "ws", data / "run.json", data / "audit.jsonl"


def make(name, state):
    cfg = TASKS[name]
    data, root, ckpt, audit = paths(name)
    policy = {"root": root, "write_roots": cfg["write_roots"], "deny_write": cfg["deny_write"],
              "max_tool_calls": 25, "max_repeated_call": 2}
    run = new_run(root, policy, state, audit, ckpt)
    run["task"] = state["task_cfg"]
    return run


def files_in(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md"))


def show_pending(run):
    pending = run["state"].get("pending")
    if not pending:
        return
    ticket = run["state"]["tickets"][pending["ticket"]]
    print(f"\n在等审批的单子：{pending['ticket']}（状态 {ticket['status']}），要写的文件：{pending['path']}")
    target = run["root"] / pending["path"]
    old = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
    diff = list(difflib.unified_diff(old, pending["new_content"].splitlines(), "现在", "批准后", lineterm=""))
    print("\n".join(diff[:80]))
    if len(diff) > 80:
        print(f"…（共 {len(diff)} 行，只显示前 80 行）")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("start", "show", "approve", "resume", "audit") or sys.argv[2] not in TASKS:
        print(__doc__)
        return
    cmd, name = sys.argv[1], sys.argv[2]
    cfg = TASKS[name]
    data, root, ckpt, audit = paths(name)

    if cmd == "start":
        shutil.rmtree(data, ignore_errors=True)
        data.mkdir(parents=True)
        shutil.copytree(HERE / "samples" / cfg["sample"], root)
        state = new_run_state()
        protected = cfg["protected"] if cfg["protected"] is not None else [f for f in files_in(root) if f.startswith("src/")]
        state["task_cfg"] = {"deliverable": cfg["deliverable"], "protected": snapshot(root, protected),
                             "test_command": cfg["test_command"]}
        run = make(name, state)
        if cfg["test_command"]:
            print("开始前，程序自己跑测试，通过了吗：", run_tests(root, cfg["test_command"]))
        prompt = cfg["text"] + "\n\n仓库里的文件：\n" + "\n".join(files_in(root)) + RULES
        print("模型：", real_model().model_id, "｜ 开始运行，请稍等……")
        print("运行结果：", start_run(run, real_model(), prompt, max_steps=15, final_check=final_check))
        show_pending(run)
        return

    state = load(ckpt)
    if state is None:
        print("还没有存档，先运行 start")
        return
    run = make(name, state)

    if cmd == "show":
        print("状态：", state["status"], "｜ 步数：", state.get("steps", 0), "｜ 工具调用：", state["tool_calls"])
        show_pending(run)
    elif cmd == "approve":
        if not state.get("pending"):
            print("现在没有在等审批的单子")
            return
        approved = "--reject" not in sys.argv
        try:
            approve(run, os.environ.get("HARNESS_APPROVER", "human-approver"), ["tech_lead"], approved)
            print("已批准" if approved else "已拒绝", "：", state["pending"]["ticket"], "（文件还没写，要运行 resume）")
        except ApprovalError as e:
            print("没成功：", e.code, e.message)
    elif cmd == "resume":
        print("模型：", real_model().model_id, "｜ 恢复运行，请稍等……")
        print("运行结果：", resume_run(run, real_model(), max_steps=15, final_check=final_check))
        if cfg["test_command"]:
            print("程序自己跑测试，通过了吗：", run_tests(root, cfg["test_command"]))
        show_pending(run)
    elif cmd == "audit":
        for e in read_all(audit):
            rest = {k: v for k, v in e.items() if k not in ("seq", "event", "args", "task")}
            print(f"{e['seq']:>3}  {e['event']:<20} {rest}")


if __name__ == "__main__":
    main()
