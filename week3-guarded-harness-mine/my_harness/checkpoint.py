'''
Author: xuxinyi
Date: 2026-12-12 14:21:59
LastEditors: xuxinyi
LastEditTime: 2026-12-12 14:23:57
FilePath: /homework/week3-guarded-harness-mine/my_harness/checkpoint.py
'''
"""第 7 步（上）：存档。把账本（state）存到磁盘上，程序崩了、关了，下次能从存档接着来。

关键是「要么存完整，要么等于没存」：不能出现存了一半的坏文件。
做法：先写到一个临时文件，写完再一步换成正式文件。
"""
import json
import os
from pathlib import Path


def save(path, state):
    """把 state（一个字典）存到 path。"""
    tmp = str(path) + ".tmp"          # 临时文件名，比如 "run.json.tmp"

    # TODO 1：把 state 写进临时文件 tmp（注意这里用 "w"：存档每次都是整份重写）
    #           with open(tmp, "w", encoding="utf-8") as f:
    #               f.write(json.dumps(state, ensure_ascii=False))
    with open(tmp,"w",encoding="utf-8") as f:
        f.write(json.dumps(state, ensure_ascii=False))
    # TODO 2：把临时文件换成正式文件：os.replace(tmp, path)
    #         （这一步是瞬间完成的：要么还是旧存档，要么已经是新存档，没有中间状态）
    os.replace(tmp, path)

def load(path):
    """读回存档。没有存档返回 None。"""
    path = Path(path)

    # TODO 3：如果 path 不存在 → return None
    if not path.exists():
        return None

    # TODO 4：return json.loads(path.read_text(encoding="utf-8"))
    return json.loads(path.read_text(encoding="utf-8"))
