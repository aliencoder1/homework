"""q2-hybrid-rag: 增量更新索引。

对比 corpus/ 与 corpus_v2/,只对内容变化的文件做"删旧节点 → 重新分块嵌入 → 插入新节点",
未变化文件的节点保持原 node_id、不重新嵌入;最后用节点库全部节点重建 BM25 覆盖 bm25.pkl。

运行: python update_index.py   (先运行过 build_index.py;本脚本不重建整库)
分块参数 / Embedding / jieba 分词全部复用 build_index.py,不另写一套。
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Dict, List, Set

from rank_bm25 import BM25Okapi

from llama_index.core import StorageContext, load_index_from_storage
from llama_index.core.schema import MetadataMode, TextNode

from build_index import (
    CORPUS_DIR,
    EMBED_MODEL_NAME,
    STORAGE_DIR,
    SUPPORTED_SUFFIXES,
    FastEmbedEmbedding,
    load_documents,
    make_splitter,
    tokenize_zh,
)

CORPUS_V2_DIR = Path("corpus_v2")


# ---------------------------------------------------------------------------
# 1. 对比两个语料目录,找出内容变化(新增/删除/字节不同)的文件
# ---------------------------------------------------------------------------
def find_changed_files() -> List[str]:
    def inventory(base: Path) -> Dict[str, Path]:
        return {
            p.relative_to(base).as_posix(): p
            for p in base.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
        }

    old, new = inventory(CORPUS_DIR), inventory(CORPUS_V2_DIR)
    changed = []
    for rel in sorted(set(old) | set(new)):
        if rel not in old or rel not in new:
            changed.append(rel)
        elif old[rel].read_bytes() != new[rel].read_bytes():
            changed.append(rel)
    return changed


# ---------------------------------------------------------------------------
def main() -> None:
    changed = find_changed_files()
    print("变化的文件:")
    for rel in changed:
        print(f"  - {rel}")
    if not changed:
        print("corpus/ 与 corpus_v2/ 内容一致,无需更新。")
        return

    # 2. 加载已建好的索引(加载语义:这里目录里已有索引文件)
    storage_context = StorageContext.from_defaults(persist_dir=str(STORAGE_DIR))
    index = load_index_from_storage(storage_context, embed_model=FastEmbedEmbedding())
    docstore = storage_context.docstore

    # 3. 找出变化文件对应的旧节点(file_path 以 corpus/ 开头),记录未变化节点以便校验
    changed_old_paths = {(CORPUS_DIR / rel).as_posix() for rel in changed}
    old_node_ids: List[str] = []
    untouched_node_ids: Set[str] = set()
    for node_id, node in docstore.docs.items():
        if node.metadata.get("file_path") in changed_old_paths:
            old_node_ids.append(node_id)
        else:
            untouched_node_ids.add(node_id)

    # 4. 删除旧节点:必须显式 delete_from_docstore=True。
    #    默认只删向量库,节点库 docstore 会残留旧节点,导致旧分块仍能经 BM25/docstore 退出不了检索
    if old_node_ids:
        index.delete_nodes(old_node_ids, delete_from_docstore=True)

    # 5. 只对变化文件重新分块 + 嵌入 + 插入;新节点 file_path 以 corpus_v2/ 开头
    changed_new_paths = {(CORPUS_V2_DIR / rel).as_posix() for rel in changed}
    changed_docs = [
        doc
        for doc in load_documents(CORPUS_V2_DIR)
        if doc.metadata["file_path"] in changed_new_paths
    ]
    new_nodes = make_splitter().get_nodes_from_documents(changed_docs, show_progress=False)
    index.insert_nodes(new_nodes)  # 只嵌入新节点,未变化节点不重新嵌入

    # 6. 持久化向量索引(覆盖 storage/ 旧文件)
    index.storage_context.persist(persist_dir=str(STORAGE_DIR))

    # 7. 用节点库里的全部节点重建 BM25,覆盖 bm25.pkl(与 build_index.py 同一格式)
    all_nodes: List[TextNode] = sorted(
        docstore.docs.values(),
        key=lambda n: (n.metadata.get("file_path", ""), n.node_id),
    )
    corpus_tokens = [
        tokenize_zh(node.get_content(metadata_mode=MetadataMode.NONE))
        for node in all_nodes
    ]
    bm25 = BM25Okapi(corpus_tokens)
    bm25_node_ids = [node.node_id for node in all_nodes]
    with (STORAGE_DIR / "bm25.pkl").open("wb") as f:
        pickle.dump(
            {
                "bm25": bm25,
                "node_ids": bm25_node_ids,
                "tokenizer": "jieba.lcut_for_search",
                "embed_model": EMBED_MODEL_NAME,
            },
            f,
        )

    # 8. 打印统计
    print(f"\n删除的旧 node_id 数量: {len(old_node_ids)}")
    print(f"新增的节点数量       : {len(new_nodes)}")
    print(f"更新后的节点总数     : {len(all_nodes)}")

    # 9. 一致性断言
    deleted = set(old_node_ids)
    docstore_ids = set(docstore.docs.keys())
    # SimpleVectorStore 的向量条目表(即向量库中实际存在的 node_id 集合)
    vector_ids = set(index.vector_store._data.embedding_dict.keys())
    bm25_ids = set(bm25_node_ids)

    assert not (deleted & docstore_ids), "被删除的 node_id 仍存在于节点库"
    assert not (deleted & vector_ids), "被删除的 node_id 仍存在于向量库"
    assert not (deleted & bm25_ids), "被删除的 node_id 仍存在于 BM25 编号表"
    assert docstore_ids == vector_ids == bm25_ids, (
        "节点库 / 向量库 / BM25 编号表的 node_id 集合不一致"
    )
    assert untouched_node_ids <= docstore_ids, "未变化文件的节点 node_id 发生了变动"
    assert {n.node_id for n in new_nodes} <= docstore_ids, "新节点未全部入库"
    print("断言通过:旧节点三处均已清除;节点库/向量库/BM25 的 node_id 集合完全一致;"
          "未变化节点保持原 node_id。")


if __name__ == "__main__":
    main()