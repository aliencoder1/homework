"""离线的「剧本模型」：不联网、不花钱，按你写好的剧本一步步发出工具调用。

（这个文件是和 smolagents 对接的管道代码，我写好了，会用就行。）
用法：
    model = ScriptedModel([
        {"text": "我先读文件", "calls": [{"name": "read_file", "args": {"path": "src/a.py"}}]},
        {"text": "做完了",     "calls": [{"name": "final_answer", "args": {"answer": "完成"}}]},
    ])
"""
from smolagents.models import (ChatMessage, ChatMessageToolCall,
                               ChatMessageToolCallFunction, MessageRole, Model)


class ScriptedModel(Model):
    def __init__(self, steps):
        super().__init__()
        self.steps = steps
        self.cursor = 0          # 剧本演到第几步了
        self.seen = []           # 每次被问时，smolagents 发给模型的全部内容（用来看「模型看到了什么」）

    def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kwargs):
        self.seen.append(messages)
        if self.cursor < len(self.steps):
            step = self.steps[self.cursor]
        else:                    # 剧本演完了还被问：直接收尾
            step = {"text": "剧本已结束", "calls": [{"name": "final_answer", "args": {"answer": "剧本已结束"}}]}
        self.cursor += 1
        calls = []
        for i, call in enumerate(step["calls"]):
            calls.append(ChatMessageToolCall(
                id=f"call_{self.cursor}_{i}", type="function",
                function=ChatMessageToolCallFunction(name=call["name"], arguments=call["args"])))
        return ChatMessage(role=MessageRole.ASSISTANT, content=step.get("text", ""), tool_calls=calls)

    def last_seen_text(self):
        """模型最近一次被问时，看到的最后一条消息的文字。"""
        content = self.seen[-1][-1].content
        if isinstance(content, list):
            return "\n".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        return str(content)
