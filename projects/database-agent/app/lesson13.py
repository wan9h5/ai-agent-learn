"""S5-01: load knowledge documents, split them, and create embeddings."""

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Protocol

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge_base"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "rag" / "lesson13_embeddings.jsonl"
SUPPORTED_EXTENSIONS = frozenset({".md", ".txt"})
DEFAULT_CHUNK_SIZE = 500
DEFAULT_CHUNK_OVERLAP = 80


class DocumentEmbeddingClient(Protocol):
    """The small interface needed by this lesson and by offline tests."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        ...


class EmbeddingConfigurationError(RuntimeError):
    """Raised when the embedding API cannot be configured safely."""


def _document_id(source: str, content: str) -> str:
    """Create a stable ID; changing the source path or content changes the ID."""
    digest = hashlib.sha256(f"{source}\0{content}".encode("utf-8")).hexdigest()
    return digest[:20]


def load_documents(source_dir: Path, *, allow_empty: bool = False) -> list[Document]:
    """Load UTF-8 Markdown/text files as LangChain Document objects.

    Each Document keeps the original relative path and a stable document ID.
    PDF/DOCX parsing is intentionally left for a later extension.
    """
    source_root = source_dir.expanduser().resolve()
    if not source_root.exists():
        raise FileNotFoundError(f"知识目录不存在：{source_root}")
    if not source_root.is_dir():
        raise NotADirectoryError(f"知识来源必须是目录：{source_root}")

    source_files = sorted(
        path
        for path in source_root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    documents: list[Document] = []
    for path in source_files:
        try:
            content = path.read_text(encoding="utf-8").strip()
        except UnicodeDecodeError:
            raise ValueError(f"文件不是有效的 UTF-8 文本：{path}") from None

        # Empty files do not provide useful retrieval knowledge.
        if not content:
            continue

        source = path.relative_to(source_root).as_posix()
        documents.append(
            Document(
                page_content=content,
                metadata={
                    "source": source,
                    "document_id": _document_id(source, content),
                    "file_type": path.suffix.lower().lstrip("."),
                },
            )
        )

    if not documents and not allow_empty:
        raise ValueError(
            f"目录中没有可处理的非空 Markdown 或 TXT 文件：{source_root}"
        )

    return documents


def split_documents(
    documents: list[Document],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Document]:
    """Split source documents while preserving and extending their metadata."""
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError("chunk_size 必须是正整数。")
    if (
        isinstance(chunk_overlap, bool)
        or not isinstance(chunk_overlap, int)
        or chunk_overlap < 0
        or chunk_overlap >= chunk_size
    ):
        raise ValueError("chunk_overlap 必须是非负整数，且小于 chunk_size。")
    if not documents:
        raise ValueError("没有可切分的文档。")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        # Include Chinese punctuation so chunks are less likely to split mid-sentence.
        separators=[
            "\n\n",
            "\n",
            "。",
            "！",
            "？",
            "；",
            "，",
            "、",
            " ",
            "",
        ],
        add_start_index=True,
    )

    chunks = splitter.split_documents(documents)
    chunk_indexes: dict[str, int] = {}

    for chunk in chunks:
        document_id = str(chunk.metadata["document_id"])
        chunk_index = chunk_indexes.get(document_id, 0)
        chunk_indexes[document_id] = chunk_index + 1

        # A chunk ID is stable for the same document version and chunk order.
        chunk.metadata["chunk_index"] = chunk_index
        chunk.metadata["chunk_id"] = f"{document_id}:{chunk_index:04d}"
        chunk.metadata["chunk_char_count"] = len(chunk.page_content)

    if not chunks:
        raise ValueError("文档切分后没有生成任何文本块。")

    return chunks


def embed_chunks(
    chunks: list[Document],
    embeddings: DocumentEmbeddingClient,
    *,
    embedding_model: str,
) -> list[dict[str, Any]]:
    """Generate one vector per chunk and return portable JSON-ready records."""
    if not chunks:
        raise ValueError("没有可生成向量的文本块。")
    if not isinstance(embedding_model, str) or not embedding_model.strip():
        raise ValueError("embedding_model 必须是非空字符串。")

    texts = [chunk.page_content for chunk in chunks]
    vectors = embeddings.embed_documents(texts)

    if len(vectors) != len(chunks):
        raise ValueError(
            f"Embedding 数量不匹配：文本块 {len(chunks)} 个，向量 {len(vectors)} 个。"
        )

    expected_dimension: int | None = None
    records: list[dict[str, Any]] = []

    for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
        if not isinstance(vector, (list, tuple)) or not vector:
            raise ValueError(f"第 {index + 1} 个 Embedding 不是有效的非空向量。")

        if expected_dimension is None:
            expected_dimension = len(vector)
        elif len(vector) != expected_dimension:
            raise ValueError("Embedding 向量维度不一致。")

        normalized_vector: list[float] = []
        for value in vector:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError("Embedding 向量只能包含有限的数字。")
            normalized_vector.append(float(value))

        records.append(
            {
                "id": chunk.metadata["chunk_id"],
                "content": chunk.page_content,
                "metadata": dict(chunk.metadata),
                "embedding_model": embedding_model.strip(),
                "embedding_dimensions": expected_dimension,
                "embedding": normalized_vector,
            }
        )

    return records


def save_embedding_records(
    records: list[dict[str, Any]],
    output_path: Path,
    *,
    allow_empty: bool = False,
) -> None:
    """Write JSONL atomically so a failed run does not corrupt the previous file."""
    if not records and not allow_empty:
        raise ValueError("没有可保存的 Embedding 记录。")

    destination = output_path.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False))
                handle.write("\n")

        # os.replace is atomic when source and destination are on the same filesystem.
        os.replace(temporary_path, destination)
    except Exception:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
        raise


def build_embeddings(model_name: str | None = None) -> OpenAIEmbeddings:
    """Build the OpenAI-compatible embedding client from local environment values."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    # Keep the Embedding credential separate from the chat-model credential.
    api_key = os.getenv("SILICONFLOW_API_KEY", "").strip()
    base_url = (
        os.getenv("EMBEDDING_BASE_URL", "").strip()
        or "https://api.siliconflow.cn/v1"
    )
    resolved_model = (
        model_name
        or os.getenv("EMBEDDING_MODEL", "").strip()
        or "BAAI/bge-m3"
    )
    timeout_text = os.getenv(
        "EMBEDDING_TIMEOUT_SECONDS",
        os.getenv("LLM_TIMEOUT_SECONDS", "60"),
    )

    if not api_key or api_key == "replace-with-your-siliconflow-api-key":
        raise EmbeddingConfigurationError(
            "请在本地 .env 中配置 SILICONFLOW_API_KEY（不要把密钥写入源码或提交到 Git）。"
        )

    try:
        request_timeout = float(timeout_text)
    except ValueError:
        raise EmbeddingConfigurationError(
            "EMBEDDING_TIMEOUT_SECONDS 必须是正数。"
        ) from None

    if not math.isfinite(request_timeout) or request_timeout <= 0:
        raise EmbeddingConfigurationError(
            "EMBEDDING_TIMEOUT_SECONDS 必须是正数。"
        )

    return OpenAIEmbeddings(
        model=resolved_model,
        api_key=api_key,
        base_url=base_url,
        request_timeout=request_timeout,
        max_retries=0,
        # OpenAI-compatible providers may not support the SDK's tokenization path.
        check_embedding_ctx_length=False,
        encoding_format="float",
        # Keep each request moderate; this is the number of texts per API batch.
        chunk_size=32,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="S5-01：加载知识文档、文本切分并生成 Embedding"
    )
    parser.add_argument(
        "mode",
        choices=["list", "preview", "ingest"],
        help="list 查看文档；preview 预览切分；ingest 重建整个向量索引",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_KNOWLEDGE_DIR,
        help="Markdown/TXT 知识文档目录",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Embedding JSONL 输出路径",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"每个文本块的最大字符数，默认 {DEFAULT_CHUNK_SIZE}",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=DEFAULT_CHUNK_OVERLAP,
        help=f"相邻文本块的目标重叠字符数，默认 {DEFAULT_CHUNK_OVERLAP}",
    )
    parser.add_argument(
        "--embedding-model",
        default=None,
        help="覆盖 .env 中的 EMBEDDING_MODEL",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        documents = load_documents(
            args.source_dir, allow_empty=args.mode in ("list", "ingest")
        )
        if args.mode == "list":
            print(json.dumps([doc.metadata for doc in documents], ensure_ascii=False, indent=2))
            return 0
        if not documents:
            # 最后一份文档删除后重建为空索引，不保留旧文档的向量。
            save_embedding_records([], args.output, allow_empty=True)
            print(json.dumps({"status": "completed", "document_count": 0, "chunk_count": 0},
                             ensure_ascii=False))
            return 0

        chunks = split_documents(
            documents,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )

        if args.mode == "preview":
            preview = [
                {
                    "source": chunk.metadata["source"],
                    "chunk_id": chunk.metadata["chunk_id"],
                    "chunk_index": chunk.metadata["chunk_index"],
                    "chunk_char_count": chunk.metadata["chunk_char_count"],
                    "preview": chunk.page_content[:200],
                }
                for chunk in chunks[:5]
            ]
            print(
                json.dumps(
                    {
                        "status": "preview",
                        "document_count": len(documents),
                        "chunk_count": len(chunks),
                        "chunk_size": args.chunk_size,
                        "chunk_overlap": args.chunk_overlap,
                        "first_chunks": preview,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        # Load .env before resolving the model name; otherwise a custom
        # EMBEDDING_MODEL in .env would be ignored by the CLI.
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        embedding_model = (
            args.embedding_model
            or os.getenv("EMBEDDING_MODEL", "").strip()
            or "BAAI/bge-m3"
        )
        embedding_client = build_embeddings(embedding_model)
        records = embed_chunks(
            chunks,
            embedding_client,
            embedding_model=embedding_model,
        )
        save_embedding_records(records, args.output)

        print(
            json.dumps(
                {
                    "status": "completed",
                    "document_count": len(documents),
                    "chunk_count": len(chunks),
                    "embedding_model": embedding_model,
                    "embedding_dimensions": records[0]["embedding_dimensions"],
                    "output_path": str(args.output.expanduser().resolve()),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    except EmbeddingConfigurationError as exc:
        print(f"Embedding 配置错误：{exc}", file=sys.stderr)
        return 1
    except (FileNotFoundError, NotADirectoryError, ValueError, OSError) as exc:
        print(f"文档处理失败：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # Do not print request headers or credentials from provider exceptions.
        print(
            f"Embedding 服务调用失败（{type(exc).__name__}）。"
            "请检查模型名称、API Key、Embedding API 地址和供应商兼容性。",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
