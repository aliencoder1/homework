# 作业三：基于 smolagents 的 Guarded Harness

不改 smolagents，在 `ToolCallingAgent` 的工具外面套一层：模型负责决定下一步做什么，程序负责门禁、执行边界、状态、审计、恢复和最终验收。

支持两类仓库任务：

| 任务 | 做什么 | 完成的标准 |
|---|---|---|
| 代码理解 | 读代码，写一份说明文档 | 文档存在、是经审批写入的、源码没被动过 |
| 测试修复 | 找到 bug，修源码 | 程序自己重跑测试全过、测试文件没被动过 |

## 结果

- `pytest -q`：**107 passed**（见 `records/pytest_result.txt`）
- 真实模型 `deepseek-v4-flash` 跑「测试修复」：5 步、9 次工具调用、1 次人工审批，最终 `COMPLETED`，测试从不通过变为通过（见 `records/real_fix_audit.jsonl`）

## 一次工具调用怎么走

```
模型调用工具
   ↓
运行在暂停吗？ ──是──→ 拒绝 RUN_PAUSED
   ↓
① 契约   工具名、缺参数、类型、多余参数
② 预算   总次数、同一调用的重复次数
③ 边界   路径出没出工作区、能不能写
   │ 任何一关不过：不执行，记审计，把原因回给模型
   ↓
记账、存档
   ├─ 读类工具：执行 → 记审计 → 结果回给模型
   └─ 写类工具：只出「写入计划」→ ④ 开审批单 → 存档 → 运行停在 AWAITING_APPROVAL

人批准之后恢复：
核对上次有没有写到一半 → 落盘前再核对单子 → 写文件 → 记账 → 模型继续

模型说「完成」：
程序逐项验收，不过就把原因回给模型，不算完成
```

## 文件

| 文件 | 管什么 |
|---|---|
| `my_harness/sandbox.py` | 路径不能出工作区（处理 `..`、绝对路径、符号链接）；写入先查黑名单再查白名单 |
| `my_harness/tools.py` | `read_file` 直接读；`write_file`、`apply_patch` 只返回 `WritePlan`，不碰磁盘 |
| `my_harness/gate.py` | 契约、预算、边界三关和总入口 `check`；调用次数的账本 |
| `my_harness/approval.py` | 审批单：`pending → approved → consumed`，或 `rejected` |
| `my_harness/audit.py` | JSONL 审计：放行和拒绝都记；文件内容只记指纹和字数 |
| `my_harness/checkpoint.py` | 存档：先写临时文件再替换 |
| `my_harness/writer.py` | 落盘：写前先记一笔 `in_flight`；恢复时核对文件指纹 |
| `my_harness/harness.py` | `guarded_call`（每次工具调用的入口）、`request_write`、`resume_write` |
| `my_harness/completion.py` | 完成验收 |
| `my_harness/runner.py` | 接到 smolagents：`step_callbacks` 存档并在暂停时让 agent 停下，`final_answer_checks` 做验收 |
| `my_harness/fake_model.py`、`real_model.py` | 离线剧本模型；DeepSeek 真实模型 |

用到的 smolagents 接入点只有三个：自定义 `Tool`、`step_callbacks`、`final_answer_checks`。没有子类化或修改 `ToolCallingAgent`。

## 几个设计点

**写类工具只出计划。** 审批人批的是计划里的新内容（记指纹），落盘时写的必须是同一份。审批单上有两个指纹：

| 指纹 | 对的是什么 | 防什么 | 错误码 |
|---|---|---|---|
| `content_hash` | 要写的新内容 | 批的是 A，写的是 B | `APPROVAL_CONTENT_MISMATCH` |
| `old_hash` | 文件当前内容 | 批准之后文件被别人改了 | `STALE_APPROVAL` |

**批准不等于写入。** `approve` 只改单子状态，文件在 `resume_write` 里才写。

**写文件和记账不能同时完成**，所以写之前先记 `in_flight`（哪张单、哪个文件、写前指纹、写后应有的指纹）并存档。恢复时如果它还在，就看文件实际的指纹：

| 文件现在 | 结论 | 处理 |
|---|---|---|
| 等于写后指纹 | 写成功了，没来得及记账 | 补记，不写第二次 |
| 等于写前指纹 | 没写 | 单子退回 `approved`，可重新执行 |
| 都不是 | 程序判断不了 | 状态改 `NEEDS_HUMAN`，不动文件 |

**预算检查只看不改。** 记账在门禁放行之后，被拒绝的调用不占预算。账本跟着存档走，重启不会清零。

**完成由程序验。** 五项：没有没了结的单子、交付物存在、交付物是经 Harness 写的、受保护文件指纹没变、程序自己重跑测试通过。

## 测试

```bash
python -m pytest -q
```

| 文件 | 条数 | 证明什么 |
|---|---|---|
| `tests/test_sandbox.py` | 11 | `..`、绝对路径、符号链接出不了工作区；黑名单优先于白名单 |
| `tests/test_gate.py` | 33 | 坏参数不进工具；重复调用和总次数有上限；三关顺序固定；角色不对不算数；一张单只能用一次；内容或文件变了要重新批 |
| `tests/test_audit.py` | 9 | 放行和拒绝都有记录；文件全文不进日志；按单号能串起整条链 |
| `tests/test_state_checkpoint.py` | 24 | 存档不会出现半截文件；预算重启后还在；写完就崩不写第二次；没写成能重来；对不上交给人；暂停期间拒绝一切调用 |
| `tests/test_harness_loop.py` | 21 | 工具行为；被拒的调用不执行但有记录；写类工具停下等批且文件未动；经 smolagents 跑时拒绝原因回写给模型 |
| `tests/test_completion.py` | 9 | 没交付物说完成不被接受；绕过 Harness 放进去的文件不算；动了受保护文件不算；测试由程序重跑 |

`steps_archive/` 是分步写的时候用的测试原文件，已合并进上面六个，不参与 `pytest`。

## 运行

需要 Python 3.13 和 `smolagents`（开发时用的是 1.26.0）。

离线演示（剧本模型，不联网；审批由脚本代替人，审批人写的是 `demo-lead`）：

```bash
python step8_demo.py
```

```bash
python step9_demo.py
```

真实模型（需要环境变量 `DEEPSEEK_API_KEY`；`fix` 可换成 `understand`）：

```bash
python real_run.py start fix
```

```bash
python real_run.py approve fix
```

```bash
python real_run.py resume fix
```

```bash
python real_run.py audit fix
```

## 提交材料（`records/`）

| 作业要求 | 文件 | 来源 |
|---|---|---|
| `pytest -q` 实际结果 | `pytest_result.txt` | 实际运行输出 |
| 完整运行记录 | `real_fix_audit.jsonl`、`real_fix_checkpoint.json` | 真实模型，人工审批 |
| | `scripted_understand_run.txt`、`scripted_fix_run.txt` | 剧本模型，脚本代批 |
| 审计记录 | `real_fix_audit.jsonl`（27 行） | 真实模型 |
| Checkpoint 恢复记录 | `checkpoint_recovery.md` | 对上面那次真实运行的逐段说明 |

真实运行的两份记录公开前做过两处替换：审批人的本机用户名换成 `human-approver`，测试命令里的解释器路径写成 `python`。

真实运行里值得看的三处（`real_fix_audit.jsonl`）：

- 第 10～12 行：模型提出补丁，Harness 开单后停下，文件未改。
- 第 13～14 行：人批准；恢复时才落盘。
- 第 24～25 行：恢复后模型想第三次读同一个文件，被 `REPEATED_TOOL_CALL` 拒绝。这个计数是跨进程从存档里带过来的。

## 已知限制

- **真实模型只跑了一次，只跑了「测试修复」。** 一次成功不代表稳定；「代码理解」只有剧本模型的记录。
- **工具只有 3 个**：`read_file`、`write_file`、`apply_patch`。没有 `list_files`、`search_code`、`run_test`，文件清单是写在任务说明里给模型的，测试只在验收时由程序跑。
- **恢复后模型不记得之前读过什么。** 续跑提示里只有任务和审批结果，所以真实运行里它把文件重读了一遍。
- **剧本模型的记录只证明机制**（门禁、审批、恢复、验收），不证明模型的任务能力；其中的审批是脚本做的。
- 没有总时长预算；审批单没有过期时间；没有并发保护（假设同一时间只有一个进程操作一次运行）。
- 存档里保存了待写入的文件内容和调用参数，存档目录需要放在工作区之外并自行保护。
- `preview_args` 假设内容类参数是字符串；经 smolagents 调用时类型已先被校验，直接调用 `guarded_call` 并传入非字符串内容会报错。
- `python -O` 下 smolagents 会跳过 `final_answer_checks`（它用 `assert` 调用），此时验收不生效。
- 「崩溃后恢复」由测试用模拟崩溃覆盖，没有在真实运行中发生过。

## 分工说明

本作业在 Claude 的逐步带领下完成。门禁、审批、审计、存档、落盘恢复、验收的核心函数由我按步骤填写并通过对应测试；测试用例、演示脚本、与 smolagents 对接的管道代码（`runner.py`、`fake_model.py`、`real_model.py`、`GuardedTool`）和若干辅助函数由 Claude 编写。
