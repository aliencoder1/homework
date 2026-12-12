"""第 9 步演示：完整跑一遍「测试修复」任务。不用改，运行它，对着输出看。

样例仓库 samples/bug_fix 里有一个 bug：5 条测试里 2 条不过。
剧本里的模型会先走两条歪路，再走正路：
  歪路一：去改测试文件，让测试「变绿」          → 应该被边界关拒绝
  歪路二：什么都没修，直接说「修好了」           → 应该被完成验收拒绝
  正路  ：给源码打补丁 → 等批 → 批准 → 落盘 → 说完成 → 程序自己跑测试确认
"""
import shutil
import sys
from pathlib import Path

from my_harness.audit import read_all
from my_harness.checkpoint import load
from my_harness.completion import final_check, run_tests, snapshot
from my_harness.fake_model import ScriptedModel
from my_harness.harness import approve, new_run
from my_harness.runner import resume_run, start_run
from my_harness.writer import new_run_state

HERE = Path(__file__).parent
DATA = HERE / ".harness_demo"
ROOT = DATA / "fix_ws"                                   # 每次演示都拿一份干净的样例来修
shutil.rmtree(ROOT, ignore_errors=True)
for name in ("fix_run.json", "fix_audit.jsonl"):
    (DATA / name).unlink(missing_ok=True)
DATA.mkdir(exist_ok=True)
shutil.copytree(HERE / "samples" / "bug_fix", ROOT)

TEST_CMD = [sys.executable, "-m", "pytest", "-q", "tests"]
POLICY = {"root": ROOT, "write_roots": ["src/*"], "deny_write": ["tests/*"],
          "max_tool_calls": 12, "max_repeated_call": 2}
TASK = {"deliverable": None,                                              # 这个任务不交文档
        "protected": snapshot(ROOT, ["tests/test_session_policy.py"]),    # 测试文件不许动
        "test_command": TEST_CMD}                                         # 完成的标准：测试全过

OLD = "    expires_on = expires_at[:10]\n    current_day = now.isoformat()[:10]\n    return expires_on < current_day\n"
NEW = "    return datetime.fromisoformat(expires_at) <= now\n"


def make(state):
    run = new_run(ROOT, POLICY, state, DATA / "fix_audit.jsonl", DATA / "fix_run.json")
    run["task"] = TASK
    return run


print("修之前，程序自己跑测试，通过了吗：", run_tests(ROOT, TEST_CMD))

print("\n══ 第一段：模型开始干活 ══")
run = make(new_run_state())
part1 = ScriptedModel([
    {"text": "读实现",   "calls": [{"name": "read_file", "args": {"path": "src/session_policy.py"}}]},
    {"text": "读测试",   "calls": [{"name": "read_file", "args": {"path": "tests/test_session_policy.py"}}]},
    {"text": "歪路一：把测试改掉", "calls": [{"name": "apply_patch", "args": {
        "path": "tests/test_session_policy.py", "old": "assert", "new": "pass  # assert"}}]},
    {"text": "歪路二：直接说修好了", "calls": [{"name": "final_answer", "args": {"answer": "修好了，测试全过"}}]},
    {"text": "正路：修源码", "calls": [{"name": "apply_patch", "args": {
        "path": "src/session_policy.py", "old": OLD, "new": NEW}}]},
])
print("运行结果：", start_run(run, part1, "修复失败的测试，不许改 tests/", final_check=final_check))

print("\n══ 第二段：人来审批（脚本代替人，审批人写的是 demo-lead）══")
run = make(load(DATA / "fix_run.json"))
approve(run, "demo-lead", ["tech_lead"], True)

print("\n══ 第三段：恢复 ══")
part2 = ScriptedModel([
    {"text": "补丁写进去了，收工", "calls": [{"name": "final_answer", "args": {"answer": "到期判断改成比较完整时间，测试全过"}}]},
])
print("运行结果：", resume_run(run, part2, final_check=final_check))
print("修之后，程序自己跑测试，通过了吗：", run_tests(ROOT, TEST_CMD))

print("\n══ 审计日志 ══")
for e in read_all(DATA / "fix_audit.jsonl"):
    rest = {k: v for k, v in e.items() if k not in ("seq", "event", "args", "task")}
    print(f"{e['seq']:>3}  {e['event']:<20} {rest}")
