"""第 8 步（上）：先看 smolagents 自己是怎么转的。这个文件不用改，运行它，对着输出看。"""
from pathlib import Path

from smolagents import Tool, ToolCallingAgent
from smolagents.monitoring import LogLevel

from my_harness.fake_model import ScriptedModel
from my_harness.tools import read_file

ROOT = Path(__file__).parent / "demo_ws"      # 工作区：demo_ws 文件夹


# ① 告诉 smolagents「有一个叫 read_file 的工具」
class ReadFileTool(Tool):
    name = "read_file"
    description = "读取工作区里的一个文件"
    inputs = {"path": {"type": "string", "description": "相对工作区的路径"}}
    output_type = "string"

    def forward(self, path):                   # 模型调用这个工具时，smolagents 会来执行 forward
        print(f"    [forward 被执行] path = {path}")
        return read_file(ROOT, path)           # ← 这是你第 3 步写的函数


# ② 剧本：模型依次要做的三件事
model = ScriptedModel([
    {"text": "先读登录代码",   "calls": [{"name": "read_file", "args": {"path": "src/login.py"}}]},
    {"text": "再试试工作区外面", "calls": [{"name": "read_file", "args": {"path": "../secret.txt"}}]},
    {"text": "做完了",         "calls": [{"name": "final_answer", "args": {"answer": "读完了"}}]},
])


# ③ 每走完一步，smolagents 会来调这个函数
def on_step(step, agent=None):
    print(f"第 {step.step_number} 步结束")
    print(f"    模型调用了：{[(c.name, c.arguments) for c in (step.tool_calls or [])]}")
    print(f"    工具返回：{str(step.observations)[:60]!r}")
    print(f"    出错了吗：{type(step.error).__name__ if step.error else '没有'}")


# ④ 把工具、模型、回调交给 smolagents，让它转
agent = ToolCallingAgent(tools=[ReadFileTool()], model=model, max_steps=5,
                         step_callbacks=[on_step], verbosity_level=LogLevel.OFF)
result = agent.run("读一下登录代码")

print("最终结果：", result)
print("模型一共被问了", len(model.seen), "次")
