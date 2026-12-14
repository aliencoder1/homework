---
type: Fact
title: login_demo_py 测试入口与运行命令
description: "测试文件：`tests/auth/test_session.py`（2026-12-14 由 tests/test_session.py 迁移而来，旧路径已不存在）。"
tags: [login_demo_py, testing, pytest]
timestamp: 2026-12-14T04:41:26.713Z
source: session
---

# 测试入口与运行命令

测试文件：`tests/auth/test_session.py`（2026-12-14 由 tests/test_session.py 迁移而来，旧路径已不存在）。

- 统一运行命令：`python -m pytest tests/auth/test_session.py -q`
- **必须用 `python -m pytest` 形式**，不要直接敲 `pytest ...`（CI 只认前者）
- **不需要虚拟环境**：项目没有 `.venv`，用户明确要求不新建虚拟环境、不安装任何包，直接用当前环境的 python 运行（实测 conda 环境 Python 3.13.5 + pytest 9.2.0）

# 现有用例（实测 3 passed in 0.01s）

- `test_valid_before_expiry`：到期前一秒仍有效
- `test_expire_boundary`：`now == expires_at` 判定为已过期（返回 False）
- `test_refresh_extends_ttl`：续期后到期时间 = 请求时刻 + 30 分钟（`SESSION_TTL_SECONDS == 1800`）
- 指南提到的 `test_logout_invalidates` 在当前测试文件中**尚不存在**

# 提交纪律（来自测试指南）

- 单元测试必须全绿；不得为通过测试修改测试逻辑（测试文件由维护者负责）
- 新增功能须补对应用例，并在提交说明写清用例名

# 来源

- `docs/testing-guide.md`（owner 认证组，updated 2026-12-14，入口与虚拟环境说明已同步）
- `tests/auth/test_session.py`（docstring 与三个测试函数）
- 实测：`python -m pytest tests/auth/test_session.py -q` → 3 passed in 0.01s

注：本项目是 **login_demo_py（Python 版）**，与 TypeScript 版 login_demo 是不同项目，记忆分开记录。

## 相关

- [okf_remember 同标题更新是追加式，替换旧事实需 forget 后重写](/lesson/okf-remember-同标题更新是追加式替换旧事实需-forget-后重写.md)
