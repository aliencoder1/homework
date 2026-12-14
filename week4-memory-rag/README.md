# 作业四：项目长期记忆 + 混合检索 RAG

沿用课程的 `login_demo` 登录会话项目。

## 第一题：为 pi 增加项目长期记忆

用课程插件 `pi-okf-memory` 提供记忆，没有另写记忆代码。记忆库是全局的，在 `~/.pi/agent/okf-memory/`。

| 动作 | 插件工具 | 证据 |
| --- | --- | --- |
| 写入 | `okf_remember` | 第 1 步 |
| 按项目查找并读取 | `okf_search` + `okf_read` | 第 2 步（全新会话） |
| 更新 | `okf_remember` | 第 3 步 |
| 删除 | `okf_forget`（`delete_file: true`） | 第 3 步的补救 |

- `q1-memory/login_demo_py/`：样本项目。源码和测试说明取自课程语料，测试文件是自己补的。运行：`python -m pytest tests/auth/test_session.py -q`（3 passed）。
- `q1-memory/memory-records/`：最终的记忆记录副本，以及记忆库 `log.md` 里和本项目有关的行（created → updated → forgotten(deleted) → 重新写入）。

三步验证的结果：

1. 写入：记录落在记忆库的 `fact/login-demo-py-测试入口与运行命令.md`，带两条来源。
2. 新会话：`okf_search` → `okf_read` → `ls` 核对。核对出记忆里「先激活 `.venv`」照做不了（项目没有 `.venv`）。
3. 迁移到 `tests/auth/test_session.py` 后更新。发现 `okf_remember` 对同标题记录是追加式更新，旧路径还留在正文里；改为 `okf_forget` 删除后重写，读回确认只剩当前事实。

## 第二题：LlamaIndex 向量 + BM25 混合检索

代码由 pi 按题目提示词生成，我负责运行和验收。

| 文件 | 作用 |
| --- | --- |
| `q2-hybrid-rag/build_index.py` | 读 `corpus/` 12 个文件，切成 27 个节点；同一批节点建向量索引（fastembed `bge-small-zh-v1.5`，512 维）和 BM25（jieba + rank_bm25），存到 `storage/` |
| `q2-hybrid-rag/query.py` | 向量、BM25、RRF（k=60）各出前 5 条；混合前 5 条交给 DeepSeek 生成带 `[编号]` 的回答 |
| `q2-hybrid-rag/update_index.py` | 对比 `corpus/` 和 `corpus_v2/`，只替换变化文件的节点，重建 BM25，用断言确认旧节点在节点库、向量库、BM25 三处都不存在 |
| `q2-hybrid-rag/corpus_v2/` | 资料副本，登录会话有效期改为 20 分钟（6 个文件；支付会话 5 分钟和历史记录没改） |

运行（需要 `llama-index-core`、`fastembed`、`rank_bm25`、`jieba`、`pypdf`、`beautifulsoup4`、`openai`，以及环境变量 `DEEPSEEK_API_KEY`）：

```bash
cd q2-hybrid-rag
python build_index.py     # 12 个文件 → 27 个节点
python query.py           # 回答：30 分钟 [1][4]
python update_index.py    # 删 10、增 10、总数 27，断言通过
python query.py           # 回答：20 分钟 [1][4]，引用来自 corpus_v2/
```

`storage/` 和模型缓存 `models/` 是运行时生成的，没有提交。

验收中发现并修掉的两个问题：

- `StorageContext.from_defaults(persist_dir=…)` 是加载已有索引的意思，首次建库不能传。
- `index.delete_nodes(ids)` 默认只删向量库。第一次更新后节点库还留着 10 个旧节点，BM25 那一路仍能搜到「登录会话 30 分钟」的旧分块，而最终回答已经是 20 分钟。加 `delete_from_docstore=True` 后三处一致。

## 截图

第一题（`q1-memory/screenshots/`）：

| 步骤 | 截图 |
| --- | --- |
| 写入，返回保存路径 | ![](q1-memory/screenshots/1-写入-返回保存路径.webp) |
| 新会话查找并核对 | ![](q1-memory/screenshots/2-新会话-查找并核对.webp) |
| 迁移后更新 | ![](q1-memory/screenshots/3a-迁移后更新.webp) |
| 删除后重写 | ![](q1-memory/screenshots/3b-删除后重写.webp) |

第二题（`q2-hybrid-rag/screenshots/`）：

| 步骤 | 截图 |
| --- | --- |
| 建库结果 | ![](q2-hybrid-rag/screenshots/1-建库结果.webp) |
| 向量与 BM25 | ![](q2-hybrid-rag/screenshots/2a-向量与BM25.webp) |
| 混合与回答 | ![](q2-hybrid-rag/screenshots/2b-混合与回答.webp) |
| 更新后的查询与回答 | ![](q2-hybrid-rag/screenshots/3-更新后的查询与回答.webp) |
