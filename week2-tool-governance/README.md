# week2-tool-governance：为治理框架增加“转账”工具

极客时间《AI Agent 全栈》第二章作业二：在 `tool_governance_demo.py` 里接入 `transfer` 工具，完整跑通这条链路：
参数校验 → 业务预检 → 权限判断 → 人工审批 → 超时处理 → 结果脱敏 → 审计追踪。

## 目录

| 路径 | 说明 |
| --- | --- |
| `tool_governance_demo.py` | 作业文件：搜索 `TODO(任务` 可以找到 6 处要填的地方 |
| `tests/test_tool_governance.py` + `tests/conftest.py` | 老师给的 5 个验收测试（不能改） |
| `original/` | 老师发的原始文件和作业要求，不改动，留作对照 |

## 验收

```bash
cd homework/week2-tool-governance
/opt/miniconda3/envs/deepseek/bin/python -m pytest tests/test_tool_governance.py -v -k "transfer"
```

5 个测试都要 PASSED；审计里的账号要显示成 `ACC-A-****3456`，审批之前要先返回 CONFIRM。

## 不能改动的地方

1. `PermissionEngine.decide` 一行都不能动。
2. 测试必须走 `runtime.invoke()`，不能直接调 `transfer_handler`。
3. 不能删掉 `TransferArgs` 的 `extra="forbid"`（继承自 `StrictArgs`）。

## 进度

| 任务 | 内容 | 状态 |
| --- | --- | --- |
| 1 | ACCOUNTS 模拟账户 | ✅ |
| 2 | TransferArgs 参数模型 | ✅ |
| 3 | transfer_precheck 业务预检 | ✅ |
| 4 | transfer_handler 转账处理 | ✅ |
| 5 | 在 build_tools 注册 | ✅ |
| 6 | 账号脱敏 | ✅ |
| 验收 | `run_offline_demo` 打印转账的 confirm → 审批 → OK，以及审计日志 | ✅ |

结果：5 个测试全部通过；离线 demo 里第一次转账返回 `confirm`，批准后返回 `OK`，结果里的账号显示成 `ACC-A-****3456`；审计只记参数键名，不记账号的值。

```bash
/opt/miniconda3/envs/deepseek/bin/python tool_governance_demo.py
```
