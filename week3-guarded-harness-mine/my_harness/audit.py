'''
Author: xuxinyi
Date: 2026-12-12 14:13:29
LastEditors: xuxinyi
LastEditTime: 2026-12-12 14:21:27
FilePath: /homework/week3-guarded-harness-mine/my_harness/audit.py
'''
"""第 6 步：审计日志。每件事记一行，放行的记，拒绝的也记。事后能回答：谁、什么时候、做了什么、结果如何。

文件格式是 JSONL：一行一条记录，每行是一个 JSON。例如：
    {"seq": 1, "event": "gate.denied", "tool": "read_file", "code": "PATH_OUTSIDE_WORKSPACE"}
    {"seq": 2, "event": "tool.executed", "tool": "read_file"}
"""
import json
from pathlib import Path

from my_harness.tools import sha256_text

BIG_FIELDS = {"content", "old", "new"}   # 这些参数装的是文件内容，不能原样进日志


def read_all(path):
    """把日志文件读成一个列表，每条记录是一个字典。（我写好了，读懂就行）"""
    path = Path(path)
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():   # 一行一行取
        entries.append(json.loads(line))                         # json.loads：把一行文字变回字典
    return entries


def preview_args(args):
    """把参数变成可以安全写进日志的样子：文件内容换成「指纹 + 字数」，其余原样。

    {"path": "a.md", "content": "很长的全文…"}
      → {"path": "a.md", "content": {"sha256": "ab12…", "chars": 6}}
    """
    safe = {}
    # TODO 1：for name, value in args.items():
    #           如果 name 在 BIG_FIELDS 里 → safe[name] = {"sha256": sha256_text(value), "chars": len(value)}
    #           否则                      → safe[name] = value
    # TODO 2：return safe
    for name,value in args.items():
        if name in BIG_FIELDS:
            safe[name] = {"sha256": sha256_text(value), "chars": len(value)}
        else:
            safe[name] = value
    return safe


def append(path, event, data):
    """往日志末尾加一条记录，返回这条记录。

    event  发生了什么，比如 "gate.denied"
    data   这件事的细节，是个字典，比如 {"tool": "read_file", "code": "MAX_TOOL_CALLS"}
    """
    # TODO 3：算序号：seq = 现有记录条数 + 1        提示：len(read_all(path))
    seq = len(read_all(path)) + 1
    # TODO 4：拼出这条记录：
    #           entry = {"seq": seq, "event": event}
    #           entry.update(data)        ← 把 data 里的每一项都加进 entry
    entry = {"seq": seq, "event": event}
    entry.update(data)
    # TODO 5：写到文件末尾（"a" 表示追加，不会清掉原来的内容）：
    #           with open(path, "a", encoding="utf-8") as f:
    #               f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    # TODO 6：return entry

    return entry


def query(path, key, value):
    """查出所有「key 这一项等于 value」的记录。比如 query(path, "ticket", "ab12cd34")。"""
    found = []
    # TODO 7：for entry in read_all(path):
    #           如果 entry.get(key) == value → found.append(entry)
    for entry in read_all(path):
        if entry.get(key) == value:
            found.append(entry)
    # TODO 8：return found
    return found
