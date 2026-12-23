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

# 进阶版使用独立 SQLite 文件，避免与基础版只有 preferences 表的数据库混用。
# 从代码位置定位项目目录，默认路径不受当前终端工作目录影响。
DEFAULT_SEMANTIC_DB = Path(__file__).resolve().parents[1] / "data" / "memory" / "lesson19_advanced.sqlite3"
# 固定槽位：每个用户的职业、关注指标、回答风格各有一个稳定 key。值为人类可读的类别名称。
FIXED_KEYS = {
    "profile.occupation": "职业",
    "preference.metric": "关注的业务指标",
    "preference.answer_style": "回答风格偏好",
}
# 多主题槽位：允许如 tech.react、learning.langgraph；每个主题各占一个 key，而不是整个技术栈只能存一条。
KEY_PREFIXES = {"tech": "技术栈", "learning": "学习目标", "project": "项目方向"}
# 存储层正常返回的四种写入结果：新建、内容重复、同槽位冲突、显式更新。
# failed 不在这里：存储层异常会抛出，由进阶编排层 LearnOutcome 转换成 failed。Literal 是类型约定。
WriteStatus = Literal["created", "duplicate", "conflict", "updated"]


# Embedding 服务的接口约定（类似 TypeScript interface），存储层只依赖模型名和两个向量化方法。
# 实现者只需具有这些成员即可满足结构化类型约定，不必继承该 Protocol；测试可注入 FakeEmbeddings。
class MemoryEmbeddings(Protocol):
    model: str

    # 把一个或多个记忆文本转换为文档向量，输入每个字符串对应输出一个数值列表。此处仅声明接口，并未实现。
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    # 把当前检索问题转换成一个查询向量，供后续余弦相似度计算。
    def embed_query(self, text: str) -> list[float]: ...


@dataclass(frozen=True)
# 一条对外返回的长期记忆：槽位 key、内容、更新时间（Unix 秒）和可选过期时间。
# 不把内部向量及模型元数据交给业务问题改写模型；expires_at=None 表示不自动过期。
class MemoryRecord:
    key: str
    content: str
    updated_at: int
    expires_at: int | None


@dataclass(frozen=True)
# 语义召回结果：memory 是一条 MemoryRecord 实例，score 是查询向量与它的余弦相似度。
class MemoryHit:
    memory: MemoryRecord
    score: float


@dataclass(frozen=True)
# 一次正常写入操作的返回值：key 表示处理的记忆槽位，status 说明新建、重复、冲突或更新。
# 因此上层的 write.key / write.status 来自 store.put 返回的这个 dataclass 实例，而非 LLM。
class MemoryWrite:
    key: str
    status: WriteStatus


# 校验并返回符合规则的记忆槽位。固定 key 必须在 FIXED_KEYS 中；动态 key 必须是允许的类别及合法英文 slug。
# 非法类型、任意类别或错误格式直接抛出 ValueError，在调用 Embedding 和写数据库前阻止非法槽位。
def validate_key(key: str) -> str:
    """固定槽位 + 多主题槽位；不接受任意类别。"""
    if not isinstance(key, str):
        raise ValueError("记忆 key 必须是字符串。")
    if key in FIXED_KEYS:
        return key
    # partition 按第一个点拆成 (前缀, 分隔符, 主题)；_ 表示不使用分隔符。
    # 正则要求主题为 1～48 个小写字母、数字、下划线或连字符，且首字符必须是字母或数字。
    prefix, _, subject = key.partition(".")
    if prefix not in KEY_PREFIXES or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", subject):
        raise ValueError("无效记忆 key：必须是固定槽位或 tech/learning/project.<slug>。")
    return key


# 要求记忆内容为字符串，去掉两端空白后长度为 1～200 字符；返回清理后的内容。
# 限制单条大小和空内容，不表示已经验证内容真实或安全。
def validate_content(content: str) -> str:
    if not isinstance(content, str) or not 1 <= len(content.strip()) <= 200:
        raise ValueError("记忆内容必须为 1 至 200 个字符。")
    return content.strip()


# 生成用于去重比较的规范化文本，不修改实际持久化的原内容。
# NFKC 统一部分兼容字符（如全角字母）；casefold 忽略大小写；split + join 合并空白。
def _normalized(content: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", content).casefold().split())


# 内部辅助函数，职责只是检查用户 ID 为 1～128 字符的非空字符串，再 strip 后返回。
# 下划线是模块内部使用的命名习惯，不是权限控制；真正身份认证应由应用入口实现。
def _user(user_id: str) -> str:
    if not isinstance(user_id, str) or not 1 <= len(user_id.strip()) <= 128:
        raise ValueError("user_id 必须为 1 至 128 个字符。")
    return user_id.strip()


# 构建实际发送给 Embedding 服务的文档文本，拼接类别名、槽位名和文本内容。
# 例如 tech.react + React → 技术栈 (tech.react)：React；给向量加入主题语义，不改变数据库中的原文内容。
def _memory_text(key: str, content: str) -> str:
    # 优先查固定槽位名称，否则根据点之前的前缀取动态类别名称；调用前已校验 key。
    label = FIXED_KEYS.get(key) or KEY_PREFIXES[key.split(".")[0]]
    return f"{label} ({key})：{content}"


# 将非空有限数值向量归一化到长度为 1；拒绝布尔值、NaN、无穷大和零向量。
# 归一化后两个向量的点积就是余弦相似度（参考第 14 课），验证同时防止无效向量进入数据库或评分流程。
def _unit_vector(vector: list[float]) -> list[float]:
    # 与第 14 课同原理：先转为单位向量，再计算点积。
    if not isinstance(vector, list) or not vector or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in vector
    ):
        raise ValueError("Embedding 必须为非空、有限数值向量。")
    # * 解包数值列表；hypot 计算欧几里得范数，即所有分量平方和的平方根。
    length = math.hypot(*vector)
    if not math.isfinite(length) or length == 0:
        raise ValueError("Embedding 向量长度必须为有限正数。")
    # 向量每个分量除以统一范数，保持方向不变，得到单位向量。
    return [v / length for v in vector]


# 纯业务判断函数：根据同一用户、同一槽位的旧记录、新内容和 replace 开关确定写入状态。
# 无旧记录 → created；规范化后内容相同 → duplicate；内容不同且允许覆盖 → updated；否则 conflict。
# 这里不发模型请求或执行 SQL，实际持久化由 put 负责。
def _write_status(old: MemoryRecord | None, content: str, replace: bool) -> WriteStatus:
    if old is None:
        return "created"
    if _normalized(old.content) == _normalized(content):
        return "duplicate"
    return "updated" if replace else "conflict"


# 长期记忆存储、检索与删除的统一入口；存储结构化文本及向量，并在 Python 中做精确向量扫描。
# 这是小规模教学实现，数据库内的用户隔离和向量相似度是两件事；不是专业向量数据库索引。
class SemanticMemoryStore:
    """教学用 SQLite + 精确扫描；不依赖外部向量数据库。"""

    # 创建数据库目录以及 semantic_memories 表（如果表不存在）；重复实例化不清空历史。
    # with closing 管理连接关闭，with conn 管理事务提交和回滚。联合主键 (user_id, memory_key) 确保同一用户同一槽位至多一行。
    # 表中保存文本、Embedding 模型标识/维度、JSON 向量、更新时间和可选到期时间。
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

    # 内部查询函数：按指定用户获取当前有效（未过期或无过期时间）的 SQLite 原始行。
    # 传 key 时做精确槽位过滤，不传则列出该用户的全部有效记忆；按 key 排序保证基础顺序稳定。
    # conn.row_factory = sqlite3.Row 让结果行可按字段名访问，如 row["content"]，而不只按数字下标访问。
    def _active_rows(self, user_id: str, key: str | None = None) -> list[sqlite3.Row]:
        # 先在 SQL 层隔离用户、过滤过期记忆，再进行向量评分。
        sql = ("SELECT * FROM semantic_memories WHERE user_id = ? "
               "AND (expires_at IS NULL OR expires_at > ?)")
        # 统一用 Unix 秒比较到期时间，并使用 SQL 参数绑定而非拼接用户输入；到期时间等于当前时刻时就视为过期。
        params: tuple = (_user(user_id), int(time.time()))
        if key is not None:
            sql += " AND memory_key = ?"
            params += (validate_key(key),)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return conn.execute(sql + " ORDER BY memory_key", params).fetchall()

    @staticmethod
    # 内部转换函数：将数据库行转换为业务层 MemoryRecord，隐藏 vector_json 等存储细节。
    # staticmethod 不需要 self，可直接根据传进来的 row 构造记录。
    def _record(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(row["memory_key"], row["content"], row["updated_at"], row["expires_at"])

    # 按用户 ID + key 精确读取一条有效记忆（无模型或 Embedding 请求）；没有记录或记忆过期时返回 None。
    def get(self, user_id: str, key: str) -> MemoryRecord | None:
        rows = self._active_rows(user_id, key)
        return self._record(rows[0]) if rows else None

    # 列出用户的全部有效记忆，将每条 SQLite Row 转成 MemoryRecord；同一用户跨会话共享长期记忆。
    def list(self, user_id: str) -> list[MemoryRecord]:
        return [self._record(row) for row in self._active_rows(user_id)]

    # 写入一条长期记忆：校验参数 → 检查重复/冲突 → 生成文档向量 → 事务内再次检查 → 插入或更新。
    # user_id/key/content 表示归属、槽位和内容；embeddings 是向量服务；replace 默认 False 防止静默覆盖；ttl_days 可选有效天数。
    # 正常返回 MemoryWrite；参数、Embedding 或数据库出错时抛出异常给调用层。
    def put(
        self, user_id: str, key: str, content: str, embeddings: MemoryEmbeddings,
        *, replace: bool = False, ttl_days: int | None = None,
    ) -> MemoryWrite:
        # 先做纯本地校验，非法输入不应消耗外部 Embedding 请求或开始数据库写入。replace/ttl_days 也在随后严格校验。
        user_id, key, content = _user(user_id), validate_key(key), validate_content(content)
        if type(replace) is not bool:
            raise ValueError("replace 必须为布尔值。")
        if ttl_days is not None and (type(ttl_days) is not int or not 1 <= ttl_days <= 3650):
            raise ValueError("ttl_days 必须为 1 至 3650 的整数，或 None。")

        # 去重/冲突检查在调用 Embedding 前完成；无变化不产生向量费用。
        status = _write_status(self.get(user_id, key), content, replace)
        if status in ("duplicate", "conflict"):
            return MemoryWrite(key, status)

        # 取模型标识作为向量元数据；即便两个模型维度相同，也不保证处在可比较的向量空间。
        model_name = embeddings.model
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("Embedding 模型标识不能为空。")
        # 这里发起 Embedding 调用：一次只向量化一条记忆的文档文本，因此要求外层结果是长度为 1 的列表。
        vectors = embeddings.embed_documents([_memory_text(key, content)])
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise ValueError("Embedding 必须返回一个文档向量。")
        # 取唯一文档向量并归一化；无效向量会在写入事务之前被拒绝。
        vector = _unit_vector(vectors[0])

        # 网络请求在事务外；事务内重新读取，避免并发时盲目覆盖。
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            # 先获得 SQLite 写事务，避免两个写入者在读到相同旧状态后都直接覆盖；网络请求不占用此事务。
            conn.execute("BEGIN IMMEDIATE")
            # 在事务内取当前时间和最新记录，重新判断是否已被其他请求写入或更新；过期记录按不存在处理。
            now = int(time.time())
            row = conn.execute(
                "SELECT * FROM semantic_memories WHERE user_id = ? AND memory_key = ? "
                "AND (expires_at IS NULL OR expires_at > ?)", (user_id, key, now)
            ).fetchone()
            status = _write_status(self._record(row) if row else None, content, replace)
            if status in ("duplicate", "conflict"):
                return MemoryWrite(key, status)

            # 保证当前用户的有效记忆使用同一 Embedding 模型和维度，否则不能直接进行点积比较。
            # 配置变化需要继续用原模型或先清理/重建记忆。
            incompatible = conn.execute(
                "SELECT 1 FROM semantic_memories WHERE user_id = ? "
                "AND (expires_at IS NULL OR expires_at > ?) "
                "AND (embedding_model != ? OR dimensions != ?) LIMIT 1",
                (user_id, now, model_name, len(vector)),
            ).fetchone()
            if incompatible:
                raise ValueError("当前用户存在不同模型或维度的有效记忆；请使用原配置或先清理并重建。")

            # 将有效天数换算为秒并加到写入时间；None 表示无限期。duplicate/conflict 已提前返回，不会刷新该记录的 TTL。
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

    # 语义检索入口：输入当前用户和 query，返回按相关度排序的 MemoryHit 列表。
    # 先限定该用户、过滤过期，再用同一 Embedding 模型生成查询向量，逐条计算余弦相似度，按 min_score 过滤及 top_n 截断。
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
        # 复用 SQL 查询先做用户隔离和过期过滤；没有有效记忆就返回空列表，省去查询向量 API 调用。
        rows = self._active_rows(user_id)
        if not rows:
            return []
        if any(row["embedding_model"] != embeddings.model for row in rows):
            raise ValueError("查询模型与记忆中的 Embedding 模型不一致。")

        # 对当前问题（不是历史问答或已经改写的内容）生成并归一化查询向量。
        query_vector = _unit_vector(embeddings.embed_query(query.strip()))
        hits: list[MemoryHit] = []
        for row in rows:
            # 数据库中的向量存成 JSON 字符串，json.loads 将其恢复为列表；归一化并校验数值和维度。
            vector = _unit_vector(json.loads(row["vector_json"]))
            if len(vector) != row["dimensions"] or len(query_vector) != len(vector):
                raise ValueError("记忆向量维度不一致。")
            # zip 将两个向量对应维度配对；strict=True 不允许静默截断不同长度向量。
            # math.fsum 将分量乘积求和，即单位向量的点积/余弦相似度，随后限制在 [-1, 1] 修正浮点误差。
            score = math.fsum(a * b for a, b in zip(query_vector, vector, strict=True))
            score = max(-1.0, min(1.0, score))
            # 仅保留达到相关性阈值的记忆；score 越大方向越接近，但不是事实准确率或置信度。
            if score >= min_score:
                hits.append(MemoryHit(self._record(row), score))
        # 默认升序排序，负分数使高分排前；同分按 key 排序保证结果稳定。
        hits.sort(key=lambda hit: (-hit.score, hit.memory.key))
        # 只保留排名靠前的 top_n 条；实际合格记忆数量不足时返回已有条数。
        return hits[:top_n]

    # 精确删除指定用户的一个记忆槽位（包括仍存在的过期记录），不需要模型请求。
    # cursor.rowcount 是受影响行数，返回是否实际删除一行。
    def forget(self, user_id: str, key: str) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM semantic_memories WHERE user_id = ? AND memory_key = ?",
                (_user(user_id), validate_key(key)),
            )
            return cursor.rowcount > 0

    # 删除指定用户的所有长期记忆（包括过期数据），返回删除条数；不会删除其他用户或短期历史。
    def forget_all(self, user_id: str) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute("DELETE FROM semantic_memories WHERE user_id = ?", (_user(user_id),))
            return cursor.rowcount

    # 物理清理指定用户已到期的数据库行，返回删除数量。
    # 未设置到期时间的记录为 SQL NULL，不满足 <= 条件；正常 get/list/search 本来就会忽略过期行。
    def purge_expired(self, user_id: str) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM semantic_memories WHERE user_id = ? AND expires_at <= ?",
                (_user(user_id), int(time.time())),
            )
            return cursor.rowcount
