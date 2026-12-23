"""Offline tests: real SQLite with deterministic fake embeddings (also runnable via unittest)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.lesson19_memory_store import SemanticMemoryStore


# 离线向量服务替身：固定模型名称和向量方向，测试无需网络或 API Key，并能统计实际向量化次数。
class FakeEmbeddings:
    model = "fake-v1"

    # 初始化文档与查询向量生成次数，用于断言重复/冲突及无记录查询不产生额外调用。
    def __init__(self):
        self.document_calls = 0
        self.query_calls = 0

    # 模拟文档向量：包含销售额或 React 的文本返回 [1, 0]，其他文本返回 [0, 1]；每次调用递增计数。
    def embed_documents(self, texts):
        self.document_calls += 1
        return [[1.0, 0.0] if "销售额" in text or "React" in text else [0.0, 1.0]
                for text in texts]

    # 模拟查询向量，始终返回 [1, 0]，方便确定相同方向得 1、正交方向得 0。
    def embed_query(self, text):
        self.query_calls += 1
        return [1.0, 0.0]


# 使用真实 SQLite 和可控的假向量服务验证存储层；每个方法独立执行。
class MemoryStoreTests(unittest.TestCase):
    # 每个测试开始前创建临时目录、数据库和假向量服务；addCleanup 注册资源清理，避免不同测试共享数据。
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = SemanticMemoryStore(self.path)
        self.embedding = FakeEmbeddings()

    # 验证联合主键的用户隔离与数据库持久化；重新创建 store 仍可读取每个用户自己的记忆。
    def test_persistence_and_user_isolation(self):
        self.store.put("alice", "preference.metric", "销售额", self.embedding)
        self.store.put("bob", "preference.metric", "订单数", self.embedding)
        fresh = SemanticMemoryStore(self.path)
        self.assertEqual(fresh.get("alice", "preference.metric").content, "销售额")
        self.assertEqual(fresh.get("bob", "preference.metric").content, "订单数")
        self.assertEqual(fresh.list("unknown"), [])

    # 验证新建、规范化去重、冲突不覆盖、replace=True 显式更新四种状态；同时检查去重/冲突不调用文档 Embedding。
    def test_duplicate_conflict_and_explicit_update(self):
        self.assertEqual(self.store.put("alice", "tech.react", "React", self.embedding).status, "created")
        self.assertEqual(self.store.put("alice", "tech.react", " react ", self.embedding).status, "duplicate")
        self.assertEqual(self.store.put("alice", "tech.react", "React Native", self.embedding).status, "conflict")
        self.assertEqual(self.embedding.document_calls, 1)
        self.assertEqual(self.store.get("alice", "tech.react").content, "React")
        self.assertEqual(self.store.put(
            "alice", "tech.react", "React Native", self.embedding, replace=True
        ).status, "updated")
        self.assertEqual(self.store.get("alice", "tech.react").content, "React Native")
        self.assertEqual(self.embedding.document_calls, 2)

    # 验证语义评分、阈值过滤、top_n 截断、同分按 key 排序和用户隔离；无记忆时应跳过查询向量调用。
    def test_search_threshold_top_n_and_scope(self):
        self.store.put("alice", "tech.react", "React", self.embedding)
        self.store.put("alice", "learning.langgraph", "LangGraph", self.embedding)
        self.store.put("alice", "preference.metric", "销售额", self.embedding)
        self.store.put("bob", "tech.react", "React", self.embedding)
        hits = self.store.search("alice", "React", self.embedding, min_score=0.8, top_n=1)
        self.assertEqual([hit.memory.key for hit in hits], ["preference.metric"])
        self.assertEqual(hits[0].score, 1.0)
        self.assertEqual(len(self.store.search("alice", "React", self.embedding, min_score=0.8)), 2)
        self.assertEqual(len(self.store.search("bob", "React", self.embedding, min_score=0.8)), 1)
        before = self.embedding.query_calls
        self.assertEqual(self.store.search("unknown", "React", self.embedding), [])
        self.assertEqual(before, self.embedding.query_calls)

    # 通过 patch 固定时间，在记忆刚好到期时验证精确读取、列表和搜索都忽略记录；物理清理仅作用于指定用户。
    def test_expiration_and_purge(self):
        with patch("app.lesson19_memory_store.time.time", return_value=1000):
            self.store.put("alice", "tech.react", "React", self.embedding, ttl_days=1)
        with patch("app.lesson19_memory_store.time.time", return_value=87400):
            self.assertIsNone(self.store.get("alice", "tech.react"))
            self.assertEqual(self.store.list("alice"), [])
            self.assertEqual(self.store.search("alice", "React", self.embedding), [])
            self.assertEqual(self.store.purge_expired("bob"), 0)
            self.assertEqual(self.store.purge_expired("alice"), 1)

    # 验证单槽位删除返回是否删除成功，重复删除返回 False；批量删除仅限目标用户。
    def test_forget_is_user_scoped(self):
        for user in ("alice", "bob"):
            self.store.put(user, "tech.react", "React", self.embedding)
        self.assertTrue(self.store.forget("alice", "tech.react"))
        self.assertFalse(self.store.forget("alice", "tech.react"))
        self.assertEqual(len(self.store.list("bob")), 1)
        self.assertEqual(self.store.forget_all("bob"), 1)
        self.assertEqual(self.store.list("bob"), [])

    # 模拟模型名和查询向量维度不匹配，验证搜索及写入拒绝不兼容向量，并保留之前成功写入的数据。
    def test_model_or_dimension_mismatch(self):
        self.store.put("alice", "tech.react", "React", self.embedding)
        wrong = FakeEmbeddings()
        wrong.model = "different"
        with self.assertRaises(ValueError):
            self.store.search("alice", "React", wrong)
        with self.assertRaises(ValueError):
            self.store.put("alice", "learning.langgraph", "LangGraph", wrong)
        with patch.object(self.embedding, "embed_query", return_value=[1.0]):
            with self.assertRaises(ValueError):
                self.store.search("alice", "React", self.embedding)
        self.assertEqual(len(self.store.list("alice")), 1)

    # 用零向量模拟无效 Embedding：归一化必须报错，数据库不能出现无效记忆。
    def test_bad_vector_does_not_write(self):
        with patch.object(self.embedding, "embed_documents", return_value=[[0.0, 0.0]]):
            with self.assertRaises(ValueError):
                self.store.put("alice", "tech.react", "React", self.embedding)
        self.assertEqual(self.store.list("alice"), [])

    # 验证未允许的槽位、空用户 ID、空内容均在 Embedding 调用前被拒绝。
    def test_invalid_key_or_blank_input(self):
        with self.assertRaises(ValueError):
            self.store.put("alice", "private.password", "example", self.embedding)
        with self.assertRaises(ValueError):
            self.store.put(" ", "tech.react", "React", self.embedding)
        with self.assertRaises(ValueError):
            self.store.put("alice", "tech.react", " ", self.embedding)
        self.assertEqual(self.embedding.document_calls, 0)


# 独立运行本测试文件时启动 unittest；也可由测试框架统一发现和运行。
if __name__ == "__main__":
    unittest.main()
