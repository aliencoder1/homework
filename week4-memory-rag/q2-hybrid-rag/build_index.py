"""q2-hybrid-rag: 读取 corpus/ 登录资料,分块后建立向量索引 + BM25 关键词索引。

运行: python build_index.py   (在项目根目录下执行)

依赖(均已安装): llama-index-core, fastembed, rank_bm25, jieba, pypdf, beautifulsoup4
- Embedding: fastembed 本地模型 BAAI/bge-small-zh-v1.5 (512 维),不调用在线接口。
- 两路索引共享同一批节点(相同 node_id):向量索引持久化到 storage/,
  BM25(jieba 分词 + rank_bm25)序列化到 storage/bm25.pkl。
- 可重复运行:每次从头重建两路索引,覆盖 storage/ 里的旧文件。
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, List, Sequence

import jieba
from bs4 import BeautifulSoup
from fastembed import TextEmbedding
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.bridge.pydantic import PrivateAttr
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import MetadataMode

# ---------------------------------------------------------------------------
# 配置(全部相对路径,无密钥)
# ---------------------------------------------------------------------------
CORPUS_DIR = Path("corpus")
STORAGE_DIR = Path("storage")
MODEL_CACHE_DIR = "models"  # fastembed 模型文件的本地缓存目录(相对路径)

EMBED_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
EMBED_DIM = 512

CHUNK_SIZE = 400  # 按字符数计(bge-small-zh 上限 512 token,中文约 1 字 = 1 token,留余量)
CHUNK_OVERLAP = 50

SUPPORTED_SUFFIXES = {".md", ".py", ".csv", ".html", ".pdf"}


# ---------------------------------------------------------------------------
# 1. 读取 corpus/(不修改任何原始文件)
# ---------------------------------------------------------------------------
def load_file(path: Path) -> str:
    """按扩展名把单个文件读成纯文本。"""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(f"[第{i}页]\n{text}")
        return "\n\n".join(pages)
    if suffix == ".html":
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)
    # .md / .py / .csv 直接按 UTF-8 文本读取(md 的 frontmatter、csv 的表格原样保留)
    return path.read_text(encoding="utf-8")


def load_documents(base_dir: Path = CORPUS_DIR) -> List[Document]:
    docs: List[Document] = []
    for path in sorted(base_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        text = load_file(path)
        if not text.strip():
            continue
        rel_path = path.as_posix()  # 形如 corpus/docs/faq.md 的相对路径(随 base_dir 变化)
        docs.append(
            Document(
                text=text,
                metadata={
                    "file_path": rel_path,
                    "file_name": path.name,
                    "file_type": path.suffix.lstrip(".").lower(),
                },
            )
        )
    return docs


# ---------------------------------------------------------------------------
# 2. fastembed 本地 Embedding 包装成 LlamaIndex BaseEmbedding
# ---------------------------------------------------------------------------
class FastEmbedEmbedding(BaseEmbedding):
    """用 fastembed 在本地跑 BAAI/bge-small-zh-v1.5,完全离线推理。"""

    _model: Any = PrivateAttr(default=None)

    def __init__(self, model_name: str = EMBED_MODEL_NAME, **kwargs: Any) -> None:
        super().__init__(model_name=model_name, embed_batch_size=32, **kwargs)
        # 首次运行会把模型权重下载到本地缓存目录,之后纯本地推理
        self._model = TextEmbedding(model_name=model_name, cache_dir=MODEL_CACHE_DIR)

    def _embed(self, texts: Sequence[str]) -> List[List[float]]:
        return [vec.tolist() for vec in self._model.embed(list(texts))]

    def _get_query_embedding(self, query: str) -> List[float]:
        return self._embed([query])[0]

    def _get_text_embedding(self, text: str) -> List[float]:
        return self._embed([text])[0]

    def _get_text_embeddings(self, texts: List[str]) -> List[List[float]]:
        return self._embed(texts)

    async def _aget_query_embedding(self, query: str) -> List[float]:
        return self._get_query_embedding(query)

    async def _aget_text_embedding(self, text: str) -> List[float]:
        return self._get_text_embedding(text)


# ---------------------------------------------------------------------------
# 分块器(唯一实现,update_index.py 也复用这一套参数)
# ---------------------------------------------------------------------------
def make_splitter() -> SentenceSplitter:
    return SentenceSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        tokenizer=list,  # 按字符切分,避免依赖 tiktoken,且保证不超模型 512 token 上限
    )


# ---------------------------------------------------------------------------
# 3. BM25(jieba 分词 + rank_bm25),与向量索引共用同一批节点
# ---------------------------------------------------------------------------
def tokenize_zh(text: str) -> List[str]:
    """jieba 搜索引擎模式分词,去掉空白 token。"""
    return [tok for tok in jieba.lcut_for_search(text) if tok.strip()]


def build_bm25(nodes) -> BM25Okapi:
    corpus_tokens = [
        tokenize_zh(node.get_content(metadata_mode=MetadataMode.NONE))
        for node in nodes
    ]
    return BM25Okapi(corpus_tokens)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    # 读取 + 分块(同一批节点,两路索引共享 node_id)
    docs = load_documents()
    splitter = make_splitter()
    nodes = splitter.get_nodes_from_documents(docs, show_progress=False)
    print(f"读取文件数: {len(docs)}")
    print(f"分块节点数: {len(nodes)}")

    # 路 1: 向量索引(fastembed 真实 Embedding),持久化到 storage/
    embed_model = FastEmbedEmbedding()
    # 注意:from_defaults(persist_dir=...) 是"从目录读取已有索引"的语义,
    # 首次建库目录为空会 FileNotFoundError。新建必须用空的 StorageContext,
    # 建完再 persist 落盘;persist 会覆盖同名旧文件,保证脚本可重复运行。
    storage_context = StorageContext.from_defaults()
    vector_index = VectorStoreIndex(
        nodes, embed_model=embed_model, storage_context=storage_context
    )
    vector_index.storage_context.persist(persist_dir=str(STORAGE_DIR))
    print(f"向量索引已保存到 {STORAGE_DIR}/ "
          "(docstore.json / index_store.json / vector_store.json / graph_store.json)")

    # 路 2: BM25 关键词索引,复用同一批 nodes 的 node_id
    bm25 = build_bm25(nodes)
    node_ids = [node.node_id for node in nodes]
    bm25_path = STORAGE_DIR / "bm25.pkl"
    with bm25_path.open("wb") as f:  # "wb" 覆盖旧文件,可重复运行
        pickle.dump(
            {
                "bm25": bm25,
                "node_ids": node_ids,  # 与 docstore.json 中的 node_id 一一对应
                "tokenizer": "jieba.lcut_for_search",
                "embed_model": EMBED_MODEL_NAME,
            },
            f,
        )
    print(f"BM25 索引已保存到 {bm25_path}(含 {len(node_ids)} 个 node_id)")

    # 校验两路索引节点一致
    assert len(bm25.doc_freqs) == len(nodes) == len(node_ids)

    # 输出一条带来源的分块样例
    sample = nodes[0]
    print("\n===== 分块样例 =====")
    print(f"node_id : {sample.node_id}")
    print(f"来源    : {sample.metadata['file_path']}")
    preview = sample.get_content(metadata_mode=MetadataMode.NONE)
    print(f"内容    : {preview[:200]}{'…' if len(preview) > 200 else ''}")


if __name__ == "__main__":
    main()