# Checkpoint 恢复记录

数据来源：`real_fix_audit.jsonl`（审计）和 `real_fix_checkpoint.json`（最终存档），是 2026-12-12 用真实模型 `deepseek-v4-flash` 跑「测试修复」任务的一次实际运行。公开前把审批人的本机用户名替换成了 `human-approver`，把测试命令里的解释器路径写成了 `python`，其余未改。

## 这次运行跨了三个进程

每条命令是一个独立的进程，进程之间唯一的联系是磁盘上的存档 `run.json` 和审计 `audit.jsonl`。

| 进程 | 命令 | 做了什么 | 审计行 |
|---|---|---|---|
| 1 | `real_run.py start fix` | 模型读了 4 个文件，提出 1 个补丁；Harness 开单 `ce3ab91c`，存档，停在 `AWAITING_APPROVAL`；进程退出 | 1～12 |
| 2 | `real_run.py approve fix` | 读回存档，人批准，单子 `pending → approved`，存档；进程退出。**文件未改** | 13 |
| 3 | `real_run.py resume fix` | 读回存档，核对 → 落盘 → 记账；模型接着运行；程序自己跑测试验收通过，`COMPLETED` | 14～27 |

## 恢复时发生的事（进程 3）

1. `load` 读回存档：状态 `AWAITING_APPROVAL`，`pending` 指向单号 `ce3ab91c`，账本里已有 5 次工具调用。
2. `resume_write` 先调 `reconcile`：`in_flight` 为空，返回 `CLEAN`（上次没有写到一半的事）。
3. 单子状态是 `approved` → `execute_write`：`consume` 核对通过（内容指纹与批准的一致、文件未被别人改过），记 `in_flight` 并存档，写文件，记 `applied` 并存档。审计第 14 行 `write.applied`。
4. 审计第 15 行 `run.resumed`，结果 `APPLIED`。模型拿到的续跑提示只有任务原文和「上次在等审批，结果 APPLIED」。

## 存档确实带着账本过来了

恢复后模型把 4 个文件各重读了一遍（第 16～23 行），再想读第三遍时被预算关拒绝，第 24、25 行：

```
{"seq": 24, "event": "gate.denied", "tool": "read_file", "stage": "budget", "code": "REPEATED_TOOL_CALL"}
{"seq": 25, "event": "gate.denied", "tool": "read_file", "stage": "budget", "code": "REPEATED_TOOL_CALL"}
```

「同一调用最多 2 次」的计数是在进程 1 里记下第 1 次、在进程 3 里记下第 2 次的。如果账本没有跟着存档恢复，进程 3 会从 0 数起，这两次不会被拒。

## 一张单只写了一次

最终存档里 `applied` 是 `["ce3ab91c"]`，单子状态 `consumed`，`pending` 和 `in_flight` 都是空。

## 这次运行没有覆盖到的恢复场景

「文件写完、记账前进程崩溃」这次没有真实发生，它由测试用模拟崩溃覆盖，见 `tests/test_state_checkpoint.py`：

- `test_crash_right_after_write_does_not_write_twice`：恢复后补记账，不写第二次。
- `test_crash_before_write_is_cleared`：没写成，单子退回已批，可重新执行。
- `test_unknown_file_state_goes_to_human_step8c`：文件成了第三种样子，转 `NEEDS_HUMAN`，不动文件。
