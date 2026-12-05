"""S4-01: inspect SQLite schema and expose metadata as an Agent tool."""
import argparse
import json
import sqlite3
from pathlib import Path

from langchain_core.tools import tool
from app.lesson06 import build_chat_model
from app.lesson09 import run_agent_loop


def read_schema(db_path: Path) -> list[dict]:
    """Inspect ordinary tables without reading business rows."""
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        tables = conn.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [
            {
                "table": name,
                "columns": [
                    {"name": row[0], "type": row[1],
                     "nullable": not bool(row[2]), "primary_key_position": row[3]}
                    for row in conn.execute(
                        'SELECT name, type, "notnull", pk FROM pragma_table_info(?)',
                        (name,),
                    )
                ],
                "foreign_keys": [
                    {"table": row[2], "from": row[3], "to": row[4]}
                    for row in conn.execute("SELECT * FROM pragma_foreign_key_list(?)", (name,))
                ],
            }
            for (name,) in tables
        ]
    finally:
        conn.close()


def create_demo_db(path: Path) -> None:
    """Create a local teaching database, never overwrite existing tables."""
    conn = sqlite3.connect(path)
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL REFERENCES customers(id),
            amount_cents INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
    finally:
        conn.close()


def build_schema_tool(db_path: Path):
    @tool
    def get_database_schema() -> str:
        """Read table names, columns, declared types and foreign keys from the demo database. No business rows."""
        return json.dumps(read_schema(db_path), ensure_ascii=False)

    return get_database_schema


def main() -> None:
    parser = argparse.ArgumentParser(description="S4-01 database metadata")
    parser.add_argument("mode", choices=["init", "schema", "ask"])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--db", type=Path, default=Path("lesson10-demo.db"))
    args = parser.parse_args()
    if args.mode == "init":
        create_demo_db(args.db)
    elif args.mode == "schema":
        print(json.dumps(read_schema(args.db), ensure_ascii=False, indent=2))
    else:
        if not args.question or not args.question.strip():
            parser.error("ask requires a question")
        result = run_agent_loop(
            build_chat_model(),
            "只解释数据库结构，不执行 SQL 查询。必要时调用结构工具。用户问题：" + args.question,
            tools=(build_schema_tool(args.db),),
        )
        print(result.answer)


if __name__ == "__main__":
    main()
