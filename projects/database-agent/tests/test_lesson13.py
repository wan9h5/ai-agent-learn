import json

import pytest
from langchain_core.documents import Document

from app.lesson13 import (
    EmbeddingConfigurationError,
    embed_chunks,
    load_documents,
    save_embedding_records,
    split_documents,
    build_embeddings,
)


class FakeEmbeddings:
    """Deterministic embedding client; tests never call an external API."""

    def __init__(self, vectors=None):
        self.vectors = vectors
        self.received_texts = []

    def embed_documents(self, texts):
        self.received_texts = list(texts)
        if self.vectors is not None:
            return self.vectors
        return [
            [float(len(text)), float(index + 1)]
            for index, text in enumerate(texts)
        ]


def make_document(content="订单金额以分为单位。 " * 30):
    return Document(
        page_content=content,
        metadata={
            "source": "business_metrics.md",
            "document_id": "doc-test-001",
            "file_type": "md",
        },
    )


def test_load_documents_reads_markdown_and_text_and_preserves_source(tmp_path):
    (tmp_path / "nested").mkdir()
    (tmp_path / "data_dictionary.md").write_text(
        "# 数据字典\n订单金额单位为分。", encoding="utf-8"
    )
    (tmp_path / "nested" / "notes.txt").write_text(
        "订单数按订单 ID 统计。", encoding="utf-8"
    )
    (tmp_path / "ignored.csv").write_text("a,b\n1,2", encoding="utf-8")
    (tmp_path / "empty.md").write_text("   ", encoding="utf-8")

    documents = load_documents(tmp_path)

    assert len(documents) == 2
    assert documents[0].metadata["source"] == "data_dictionary.md"
    assert documents[0].metadata["file_type"] == "md"
    assert documents[1].metadata["source"] == "nested/notes.txt"
    assert documents[0].metadata["document_id"]


def test_load_documents_rejects_missing_or_empty_knowledge_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "missing")

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    (empty_dir / "empty.md").write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="没有可处理"):
        load_documents(empty_dir)


def test_split_documents_preserves_source_and_adds_chunk_metadata():
    chunks = split_documents(
        [make_document()],
        chunk_size=80,
        chunk_overlap=15,
    )

    assert len(chunks) > 1
    assert chunks[0].metadata["source"] == "business_metrics.md"
    assert chunks[0].metadata["chunk_index"] == 0
    assert chunks[0].metadata["chunk_id"] == "doc-test-001:0000"
    assert chunks[0].metadata["chunk_char_count"] == len(chunks[0].page_content)
    assert "start_index" in chunks[0].metadata


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (-1, 0),
        (100, -1),
        (100, 100),
        (True, 0),
        (100, True),
    ],
)
def test_split_documents_rejects_invalid_chunk_settings(chunk_size, chunk_overlap):
    with pytest.raises(ValueError):
        split_documents(
            [make_document()],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )


def test_embed_chunks_creates_one_vector_record_per_chunk_and_saves_jsonl(tmp_path):
    chunks = split_documents(
        [make_document()],
        chunk_size=80,
        chunk_overlap=15,
    )
    embeddings = FakeEmbeddings()

    records = embed_chunks(
        chunks,
        embeddings,
        embedding_model="fake-embedding-v1",
    )

    assert len(records) == len(chunks)
    assert len(embeddings.received_texts) == len(chunks)
    assert records[0]["embedding_model"] == "fake-embedding-v1"
    assert records[0]["embedding_dimensions"] == 2
    assert records[0]["metadata"]["source"] == "business_metrics.md"

    output_path = tmp_path / "nested" / "vectors.jsonl"
    save_embedding_records(records, output_path)

    lines = output_path.read_text(encoding="utf-8").splitlines()
    restored = [json.loads(line) for line in lines]

    assert len(restored) == len(records)
    assert restored[0]["id"] == records[0]["id"]
    assert restored[0]["embedding"] == records[0]["embedding"]


def test_embed_chunks_rejects_wrong_vector_count():
    chunks = split_documents([make_document()], chunk_size=80, chunk_overlap=15)
    embeddings = FakeEmbeddings(vectors=[[0.1, 0.2]])

    with pytest.raises(ValueError, match="数量不匹配"):
        embed_chunks(
            chunks,
            embeddings,
            embedding_model="fake-embedding-v1",
        )


@pytest.mark.parametrize(
    "vectors",
    [
        [[]],
        [[0.1, float("nan")]],
    ],
)
def test_embed_chunks_rejects_invalid_vector_values(vectors):
    chunks = split_documents([make_document()], chunk_size=500, chunk_overlap=20)
    embeddings = FakeEmbeddings(vectors=vectors)

    with pytest.raises(ValueError):
        embed_chunks(
            chunks,
            embeddings,
            embedding_model="fake-embedding-v1",
        )


def test_embed_chunks_rejects_inconsistent_vector_dimensions():
    chunks = split_documents([make_document()], chunk_size=80, chunk_overlap=15)
    vectors = [[0.1, 0.2] for _ in chunks]
    vectors[-1] = [0.1, 0.2, 0.3]
    embeddings = FakeEmbeddings(vectors=vectors)

    with pytest.raises(ValueError, match="维度不一致"):
        embed_chunks(
            chunks,
            embeddings,
            embedding_model="fake-embedding-v1",
        )


def test_embed_chunks_requires_a_model_name():
    chunks = split_documents([make_document()], chunk_size=500, chunk_overlap=20)

    with pytest.raises(ValueError, match="非空字符串"):
        embed_chunks(chunks, FakeEmbeddings(), embedding_model="  ")


def test_save_embedding_records_rejects_empty_records(tmp_path):
    with pytest.raises(ValueError, match="没有可保存"):
        save_embedding_records([], tmp_path / "vectors.jsonl")


def test_build_embeddings_uses_siliconflow_settings(monkeypatch):
    captured = {}

    class FakeOpenAIEmbeddings:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-siliconflow-key")
    monkeypatch.setenv("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1")
    monkeypatch.setenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    monkeypatch.setenv("EMBEDDING_TIMEOUT_SECONDS", "25")
    monkeypatch.setattr(
        "app.lesson13.OpenAIEmbeddings",
        FakeOpenAIEmbeddings,
    )

    client = build_embeddings()

    assert isinstance(client, FakeOpenAIEmbeddings)
    assert captured["api_key"] == "test-siliconflow-key"
    assert captured["base_url"] == "https://api.siliconflow.cn/v1"
    assert captured["model"] == "BAAI/bge-m3"
    assert captured["request_timeout"] == 25.0
    assert captured["max_retries"] == 0
    assert captured["chunk_size"] == 32


def test_build_embeddings_rejects_missing_siliconflow_key(monkeypatch):
    monkeypatch.setenv("SILICONFLOW_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1")
    monkeypatch.setenv("EMBEDDING_MODEL", "BAAI/bge-m3")

    # A chat-model key must never be silently reused for the embedding provider.
    monkeypatch.setenv("LLM_API_KEY", "chat-model-key-must-not-be-used")

    with pytest.raises(EmbeddingConfigurationError, match="SILICONFLOW_API_KEY"):
        build_embeddings()


def test_list_and_ingest_after_removing_last_document(tmp_path, monkeypatch, capsys):
    from app import lesson13

    source = tmp_path / "knowledge"
    source.mkdir()
    document = source / "note.md"
    document.write_text("订单数。", encoding="utf-8")
    index = tmp_path / "index.jsonl"

    assert lesson13.main(["list", "--source-dir", str(source)]) == 0
    assert json.loads(capsys.readouterr().out)[0]["source"] == "note.md"
    index.write_text("old index data\n", encoding="utf-8")
    document.unlink()
    # 空目录重建无需向量服务，并必须移除已经删除文档的旧索引。
    monkeypatch.setattr(lesson13, "build_embeddings", lambda *a: pytest.fail("不应调用 Embedding"))
    assert lesson13.main(["ingest", "--source-dir", str(source), "--output", str(index)]) == 0
    assert json.loads(capsys.readouterr().out)["document_count"] == 0
    assert index.read_text(encoding="utf-8") == ""
