"""Offline tests: real SQLite with deterministic fake embeddings (also runnable via unittest)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.lesson19_memory_store import SemanticMemoryStore


class FakeEmbeddings:
    model = "fake-v1"

    def __init__(self):
        self.document_calls = 0
        self.query_calls = 0

    def embed_documents(self, texts):
        self.document_calls += 1
        return [[1.0, 0.0] if "销售额" in text or "React" in text else [0.0, 1.0]
                for text in texts]

    def embed_query(self, text):
        self.query_calls += 1
        return [1.0, 0.0]


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = SemanticMemoryStore(self.path)
        self.embedding = FakeEmbeddings()

    def test_persistence_and_user_isolation(self):
        self.store.put("alice", "preference.metric", "销售额", self.embedding)
        self.store.put("bob", "preference.metric", "订单数", self.embedding)
        fresh = SemanticMemoryStore(self.path)
        self.assertEqual(fresh.get("alice", "preference.metric").content, "销售额")
        self.assertEqual(fresh.get("bob", "preference.metric").content, "订单数")
        self.assertEqual(fresh.list("unknown"), [])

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

    def test_expiration_and_purge(self):
        with patch("app.lesson19_memory_store.time.time", return_value=1000):
            self.store.put("alice", "tech.react", "React", self.embedding, ttl_days=1)
        with patch("app.lesson19_memory_store.time.time", return_value=87400):
            self.assertIsNone(self.store.get("alice", "tech.react"))
            self.assertEqual(self.store.list("alice"), [])
            self.assertEqual(self.store.search("alice", "React", self.embedding), [])
            self.assertEqual(self.store.purge_expired("bob"), 0)
            self.assertEqual(self.store.purge_expired("alice"), 1)

    def test_forget_is_user_scoped(self):
        for user in ("alice", "bob"):
            self.store.put(user, "tech.react", "React", self.embedding)
        self.assertTrue(self.store.forget("alice", "tech.react"))
        self.assertFalse(self.store.forget("alice", "tech.react"))
        self.assertEqual(len(self.store.list("bob")), 1)
        self.assertEqual(self.store.forget_all("bob"), 1)
        self.assertEqual(self.store.list("bob"), [])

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

    def test_bad_vector_does_not_write(self):
        with patch.object(self.embedding, "embed_documents", return_value=[[0.0, 0.0]]):
            with self.assertRaises(ValueError):
                self.store.put("alice", "tech.react", "React", self.embedding)
        self.assertEqual(self.store.list("alice"), [])

    def test_invalid_key_or_blank_input(self):
        with self.assertRaises(ValueError):
            self.store.put("alice", "private.password", "example", self.embedding)
        with self.assertRaises(ValueError):
            self.store.put(" ", "tech.react", "React", self.embedding)
        with self.assertRaises(ValueError):
            self.store.put("alice", "tech.react", " ", self.embedding)
        self.assertEqual(self.embedding.document_calls, 0)


if __name__ == "__main__":
    unittest.main()
