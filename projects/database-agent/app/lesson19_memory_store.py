"""第 19 课进阶：SQLite 长期记忆、向量召回和确定性写入策略。"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

DEFAULT_SEMANTIC_DB = Path(__file__).resolve().parents[1] / "data" / "memory" / "lesson19_advanced.sqlite3"
FIXED_KEYS = {
    "profile.occupation": "职业",
    "preference.metric": "关注的业务指标",
    "preference.answer_style": "回答风格偏好",
}
KEY_PREFIXES = {"tech": "技术栈", "learning": "学习目标", "project": "项目方向"}
WriteStatus = Literal["created", "duplicate", "conflict", "updated"]


class MemoryEmbeddings(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


@dataclass(frozen=True)
class MemoryRecord:
    key: str
    content: str
    updated_at: int
    expires_at: int | None


@dataclass(frozen=True)
class MemoryHit:
    memory: MemoryRecord
    score: float


@dataclass(frozen=True)
class MemoryWrite:
    key: str
    status: WriteStatus


def validate_key(key: str) -> str:
    """固定槽位 + 多主题槽位；不接受任意类别。"""
    if not isinstance(key, str):
        raise ValueError("记忆 key 必须是字符串。")
    if key in FIXED_KEYS:
        return key
    prefix, _, subject = key.partition(".")
    if prefix not in KEY_PREFIXES or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", subject):
        raise ValueError("无效记忆 key：必须是固定槽位或 tech/learning/project.<slug>。")
    return key


def validate_content(content: str) -> str:
    if not isinstance(content, str) or not 1 <= len(content.strip()) <= 200:
        raise ValueError("记忆内容必须为 1 至 200 个字符。")
    return content.strip()


def _normalized(content: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", content).casefold().split())


def _user(user_id: str) -> str:
    if not isinstance(user_id, str) or not 1 <= len(user_id.strip()) <= 128:
        raise ValueError("user_id 必须为 1 至 128 个字符。")
    return user_id.strip()


def _memory_text(key: str, content: str) -> str:
    label = FIXED_KEYS.get(key) or KEY_PREFIXES[key.split(".")[0]]
    return f"{label} ({key})：{content}"


def _unit_vector(vector: list[float]) -> list[float]:
    # 与第 14 课同原理：先转为单位向量，再计算点积。
    if not isinstance(vector, list) or not vector or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in vector
    ):
        raise ValueError("Embedding 必须为非空、有限数值向量。")
    length = math.hypot(*vector)
    if not math.isfinite(length) or length == 0:
        raise ValueError("Embedding 向量长度必须为有限正数。")
    return [v / length for v in vector]


def _write_status(old: MemoryRecord | None, content: str, replace: bool) -> WriteStatus:
    if old is None:
        return "created"
    if _normalized(old.content) == _normalized(content):
        return "duplicate"
    return "updated" if replace else "conflict"


class SemanticMemoryStore:
    """教学用 SQLite + 精确扫描；不依赖外部向量数据库。"""

    def __init__(self, db_path: str | Path = DEFAULT_SEMANTIC_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS semantic_memories (
                    user_id TEXT NOT NULL,
                    memory_key TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_model TEXT NOT NULL,
                    dimensions INTEGER NOT NULL,
                    vector_json TEXT NOT NULL,
                    updated_at INTEGER NOT NULL,
                    expires_at INTEGER,
                    PRIMARY KEY (user_id, memory_key)
                )
            """)

    def _active_rows(self, user_id: str, key: str | None = None) -> list[sqlite3.Row]:
        # 先在 SQL 层隔离用户、过滤过期记忆，再进行向量评分。
        sql = ("SELECT * FROM semantic_memories WHERE user_id = ? "
               "AND (expires_at IS NULL OR expires_at > ?)")
        params: tuple = (_user(user_id), int(time.time()))
        if key is not None:
            sql += " AND memory_key = ?"
            params += (validate_key(key),)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return conn.execute(sql + " ORDER BY memory_key", params).fetchall()

    @staticmethod
    def _record(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(row["memory_key"], row["content"], row["updated_at"], row["expires_at"])

    def get(self, user_id: str, key: str) -> MemoryRecord | None:
        rows = self._active_rows(user_id, key)
        return self._record(rows[0]) if rows else None

    def list(self, user_id: str) -> list[MemoryRecord]:
        return [self._record(row) for row in self._active_rows(user_id)]

    def put(
        self, user_id: str, key: str, content: str, embeddings: MemoryEmbeddings,
        *, replace: bool = False, ttl_days: int | None = None,
    ) -> MemoryWrite:
        user_id, key, content = _user(user_id), validate_key(key), validate_content(content)
        if type(replace) is not bool:
            raise ValueError("replace 必须为布尔值。")
        if ttl_days is not None and (type(ttl_days) is not int or not 1 <= ttl_days <= 3650):
            raise ValueError("ttl_days 必须为 1 至 3650 的整数，或 None。")

        # 去重/冲突检查在调用 Embedding 前完成；无变化不产生向量费用。
        status = _write_status(self.get(user_id, key), content, replace)
        if status in ("duplicate", "conflict"):
            return MemoryWrite(key, status)

        model_name = embeddings.model
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("Embedding 模型标识不能为空。")
        vectors = embeddings.embed_documents([_memory_text(key, content)])
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise ValueError("Embedding 必须返回一个文档向量。")
        vector = _unit_vector(vectors[0])

        # 网络请求在事务外；事务内重新读取，避免并发时盲目覆盖。
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            row = conn.execute(
                "SELECT * FROM semantic_memories WHERE user_id = ? AND memory_key = ? "
                "AND (expires_at IS NULL OR expires_at > ?)", (user_id, key, now)
            ).fetchone()
            status = _write_status(self._record(row) if row else None, content, replace)
            if status in ("duplicate", "conflict"):
                return MemoryWrite(key, status)

            incompatible = conn.execute(
                "SELECT 1 FROM semantic_memories WHERE user_id = ? "
                "AND (expires_at IS NULL OR expires_at > ?) "
                "AND (embedding_model != ? OR dimensions != ?) LIMIT 1",
                (user_id, now, model_name, len(vector)),
            ).fetchone()
            if incompatible:
                raise ValueError("当前用户存在不同模型或维度的有效记忆；请使用原配置或先清理并重建。")

            expires_at = None if ttl_days is None else now + ttl_days * 86400
            conn.execute("""
                INSERT INTO semantic_memories
                    (user_id, memory_key, content, embedding_model, dimensions,
                     vector_json, updated_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, memory_key) DO UPDATE SET
                    content=excluded.content, embedding_model=excluded.embedding_model,
                    dimensions=excluded.dimensions, vector_json=excluded.vector_json,
                    updated_at=excluded.updated_at, expires_at=excluded.expires_at
            """, (user_id, key, content, model_name, len(vector),
                  json.dumps(vector, allow_nan=False), now, expires_at))
        return MemoryWrite(key, status)

    def search(
        self, user_id: str, query: str, embeddings: MemoryEmbeddings,
        *, top_n: int = 3, min_score: float = 0.3,
    ) -> list[MemoryHit]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("记忆查询不能为空。")
        if type(top_n) is not int or not 1 <= top_n <= 20:
            raise ValueError("top_n 必须是 1 至 20 的整数。")
        if isinstance(min_score, bool) or not isinstance(min_score, (int, float)) or not -1 <= min_score <= 1:
            raise ValueError("min_score 必须在 -1 至 1 之间。")
        rows = self._active_rows(user_id)
        if not rows:
            return []
        if any(row["embedding_model"] != embeddings.model for row in rows):
            raise ValueError("查询模型与记忆中的 Embedding 模型不一致。")

        query_vector = _unit_vector(embeddings.embed_query(query.strip()))
        hits: list[MemoryHit] = []
        for row in rows:
            vector = _unit_vector(json.loads(row["vector_json"]))
            if len(vector) != row["dimensions"] or len(query_vector) != len(vector):
                raise ValueError("记忆向量维度不一致。")
            score = math.fsum(a * b for a, b in zip(query_vector, vector, strict=True))
            score = max(-1.0, min(1.0, score))
            if score >= min_score:
                hits.append(MemoryHit(self._record(row), score))
        hits.sort(key=lambda hit: (-hit.score, hit.memory.key))
        return hits[:top_n]

    def forget(self, user_id: str, key: str) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM semantic_memories WHERE user_id = ? AND memory_key = ?",
                (_user(user_id), validate_key(key)),
            )
            return cursor.rowcount > 0

    def forget_all(self, user_id: str) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute("DELETE FROM semantic_memories WHERE user_id = ?", (_user(user_id),))
            return cursor.rowcount

    def purge_expired(self, user_id: str) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM semantic_memories WHERE user_id = ? AND expires_at <= ?",
                (_user(user_id), int(time.time())),
            )
            return cursor.rowcount
