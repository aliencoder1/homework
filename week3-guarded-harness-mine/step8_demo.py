"""第 8 步（下）第三段：完整跑一遍「代码理解」任务。不用改，运行它，对着输出看。

流程：模型读代码 → 试图越界（被拒）→ 提出写文档 → 停下等批 → 有人批准 → 恢复、落盘 → 模型说完成
"""
import shutil
from pathlib import Path

from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.fake_model import ScriptedModel
from my_harness.harness import approve, new_run
from my_harness.runner import resume_run, start_run
from my_harness.writer import new_run_state

HERE = Path(__file__).parent
ROOT = HERE / "demo_ws"                    # 工作区
DATA = HERE / ".harness_demo"              # 存档和审计放这里：在工作区外面
shutil.rmtree(DATA, ignore_errors=True)    # 每次演示从头开始
shutil.rmtree(ROOT / "docs", ignore_errors=True)
DATA.mkdir()

POLICY = {"root": ROOT, "write_roots": ["docs/*"], "deny_write": ["src/*"],
          "max_tool_calls": 10, "max_repeated_call": 2}
DOC = "# 登录流程\n\n`src/login.py` 的 `login(username, password)` 比对用户名和密码，都对才返回 True。\n"


def make(state):
    return new_run(ROOT, POLICY, state, DATA / "audit.jsonl", DATA / "run.json")


print("══ 第一段：模型开始干活 ══")
run = make(new_run_state())
part1 = ScriptedModel([
    {"text": "先读登录代码",     "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
    {"text": "试试工作区外面",   "calls": [{"name": "read_file", "args": {"path": "../secret.txt"}}]},
    {"text": "把理解写成文档",   "calls": [{"name": "write_file", "args": {"path": "docs/login-flow.md", "content": DOC}}]},
    {"text": "（这一步不该被执行）", "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
])
print("运行结果：", start_run(run, part1, "读懂登录流程，写成 docs/login-flow.md"))
print("文档存在吗：", (ROOT / "docs" / "login-flow.md").exists())

print("\n══ 第二段：人来审批（这里用脚本代替人，审批人写的是 demo-lead）══")
run = make(load(DATA / "run.json"))        # 模拟程序关了重开：手里只有存档
approve(run, "demo-lead", ["tech_lead"], True)
print("批准之后，文档存在吗：", (ROOT / "docs" / "login-flow.md").exists())

print("\n══ 第三段：恢复 ══")
part2 = ScriptedModel([
    {"text": "文档写好了，收工", "calls": [{"name": "final_answer", "args": {"answer": "已写好 docs/login-flow.md"}}]},
])
print("运行结果：", resume_run(run, part2))
print("文档存在吗：", (ROOT / "docs" / "login-flow.md").exists())

print("\n══ 审计日志（一行一件事）══")
for e in read_all(DATA / "audit.jsonl"):
    rest = {k: v for k, v in e.items() if k not in ("seq", "event", "args", "task")}
    print(f"{e['seq']:>3}  {e['event']:<20} {rest}")
