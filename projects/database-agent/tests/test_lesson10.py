import sqlite3
import json
import pytest
from app.lesson10 import create_demo_db, read_schema, build_schema_tool


def test_schema(tmp_path):
    path = tmp_path / "demo.db"
    create_demo_db(path)
    schema = read_schema(path)
    assert [t["table"] for t in schema] == ["customers", "orders"]
    assert schema[1]["foreign_keys"][0]["table"] == "customers"
    assert any(c["name"] == "amount_cents" for c in schema[1]["columns"])
    assert json.loads(build_schema_tool(path).invoke({})) == schema


def test_missing_db(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        read_schema(path)
    assert not path.exists()


def test_empty_db(tmp_path):
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()
    assert read_schema(path) == []
