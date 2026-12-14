"""q2-hybrid-rag: 三路检索(向量 / BM25 / RRF 混合)+ DeepSeek 生成带引用的回答。

运行: python query.py ["你的问题"]
默认问题: 登录会话的有效期是多少分钟?

前置: 先运行 build_index.py 建好 storage/ 下的两路索引(本脚本只加载,不重建)。
生成需要环境变量 DEEPSEEK_API_KEY(未设置则报错退出)。
"""

from __future__ import annotations

import argparse
import os
import pickle
import sys
from typing import List, Tuple

from openai import OpenAI

from llama_index.core import StorageContext, load_index_from_storage
from llama_index.core.schema import MetadataMode, TextNode

# 复用建库脚本里的本地 Embedding 包装与 jieba 分词(保证查询与建库口径一致)
from build_index import STORAGE_DIR, FastEmbedEmbedding, tokenize_zh

DEFAULT_QUESTION = "登录会话的有效期是多少分钟?"
VECTOR_TOP_K = 20   # 向量候选数
BM25_TOP_K = 20     # BM25 候选数
RRF_K = 60          # RRF 平滑常数
FINAL_TOP_N = 5     # 各路最终输出条数,也是交给模型的证据条数

DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = "deepseek-v4-flash"

# 检索命中项: (node_id, score, node)
Hit = Tuple[str, float, TextNode]


# ---------------------------------------------------------------------------
# 加载已建好的两路索引(不重建)
# ---------------------------------------------------------------------------
def load_indexes():
    storage_context = StorageContext.from_defaults(persist_dir=str(STORAGE_DIR))
    vector_index = load_index_from_storage(
        storage_context, embed_model=FastEmbedEmbedding()
    )
    with (STORAGE_DIR / "bm25.pkl").open("rb") as f:
        bm25_bundle = pickle.load(f)
    return vector_index, storage_context, bm25_bundle


# ---------------------------------------------------------------------------
# 三路检索
# ---------------------------------------------------------------------------
def vector_search(vector_index, question: str) -> List[Hit]:
    retriever = vector_index.as_retriever(similarity_top_k=VECTOR_TOP_K)
    results = retriever.retrieve(question)
    return [(r.node.node_id, float(r.score), r.node) for r in results]


def bm25_search(storage_context, bm25_bundle, question: str) -> List[Hit]:
    bm25 = bm25_bundle["bm25"]
    node_ids = bm25_bundle["node_ids"]
    scores = bm25.get_scores(tokenize_zh(question))
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    hits: List[Hit] = []
    for i in order[:BM25_TOP_K]:
        node = storage_context.docstore.get_node(node_ids[i])
        hits.append((node_ids[i], float(scores[i]), node))
    return hits


def rrf_fuse(vector_hits: List[Hit], bm25_hits: List[Hit]) -> List[Hit]:
    """RRF: score(node) = Σ 1/(k + rank),rank 从 1 起,按 node_id 合并两路。"""
    fused: dict = {}
    for hits in (vector_hits, bm25_hits):
        for rank, (node_id, _score, node) in enumerate(hits, start=1):
            entry = fused.setdefault(node_id, {"score": 0.0, "node": node})
            entry["score"] += 1.0 / (RRF_K + rank)
    merged = [(nid, e["score"], e["node"]) for nid, e in fused.items()]
    return sorted(merged, key=lambda h: h[1], reverse=True)


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------
def preview(node: TextNode, limit: int = 60) -> str:
    text = node.get_content(metadata_mode=MetadataMode.NONE)
    text = " ".join(text.split())  # 压平换行,便于单行展示
    return text[:limit] + ("…" if len(text) > limit else "")


def print_results(title: str, hits: List[Hit]) -> None:
    print(f"\n===== {title} 前 {FINAL_TOP_N} 条 =====")
    for rank, (node_id, score, node) in enumerate(hits[:FINAL_TOP_N], start=1):
        source = node.metadata.get("file_path", "未知来源")
        print(f"{rank}. 分数={score:.4f}  来源={source}")
        print(f"   node_id={node_id}")
        print(f"   {preview(node)}")


# ---------------------------------------------------------------------------
# 生成: 混合检索前 5 条作为证据,DeepSeek 只据此回答并带 [编号] 引用
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "你是登录服务的资料问答助手。只能根据用户提供的编号证据 [1]-[5] 回答,"
    "不得使用证据之外的知识。每个结论后面必须标注依据的证据编号,如 [1] 或 [2][3]。"
    "如果证据不足以回答问题,直接回答\"根据现有证据无法确定\",不要编造。"
    "注意区分不同服务(如登录服务与支付服务)的规则,不要混用。"
)


def generate_answer(question: str, evidence_hits: List[Hit]) -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        sys.exit("错误: 未设置环境变量 DEEPSEEK_API_KEY,无法调用生成模型。")

    evidence_blocks = []
    for i, (_node_id, _score, node) in enumerate(evidence_hits, start=1):
        source = node.metadata.get("file_path", "未知来源")
        content = node.get_content(metadata_mode=MetadataMode.NONE)
        evidence_blocks.append(f"[{i}] 来源: {source}\n{content}")
    evidence_text = "\n\n".join(evidence_blocks)

    client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"证据:\n{evidence_text}\n\n问题: {question}",
            },
        ],
        temperature=0.2,
        extra_body={"thinking": {"type": "disabled"}},
    )
    return response.choices[0].message.content or ""


def print_citation_table(evidence_hits: List[Hit]) -> None:
    print("\n===== 引用对照表(编号 → 来源文件)=====")
    for i, (_node_id, _score, node) in enumerate(evidence_hits, start=1):
        print(f"[{i}] → {node.metadata.get('file_path', '未知来源')}")


# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="三路检索 + 带引用的 RAG 问答")
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION,
                        help=f"查询问题(默认: {DEFAULT_QUESTION})")
    args = parser.parse_args()
    question = args.question
    print(f"问题: {question}")

    vector_index, storage_context, bm25_bundle = load_indexes()

    vector_hits = vector_search(vector_index, question)
    bm25_hits = bm25_search(storage_context, bm25_bundle, question)
    hybrid_hits = rrf_fuse(vector_hits, bm25_hits)[:FINAL_TOP_N]

    print_results("向量检索", vector_hits)
    print_results("BM25 检索", bm25_hits)
    print_results(f"RRF 混合检索(k={RRF_K})", hybrid_hits)

    answer = generate_answer(question, hybrid_hits)
    print("\n===== 模型回答(deepseek)=====")
    print(answer)
    print_citation_table(hybrid_hits)


if __name__ == "__main__":
    main()