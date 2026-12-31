import json
import subprocess
import sys

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import ValidationError

from app import lesson21
from app.lesson21 import (
    TaskPlan,
    build_task_graph,
    create_todo,
    list_todos,
    main,
    pending_interrupts,
)


def config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def test_pause_then_approve_after_reopen(tmp_path):
    db = tmp_path / "tasks.sqlite3"
    cfg = config("approve")
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        result = graph.invoke({"direct_title": "完成接口文档"}, cfg, durability="sync")
        snapshot = graph.get_state(cfg)
        assert snapshot.next == ("review_task",)
        assert snapshot.values["status"] == "pending_review"
        assert "approved" not in snapshot.values
        assert result["__interrupt__"][0].value["plan"]["title"] == "完成接口文档"
        assert pending_interrupts(snapshot)[0]["task_id"] == snapshot.values["task_id"]
        assert list_todos(db) == []
        task_id = snapshot.values["task_id"]

    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        graph.invoke(Command(resume=True), cfg, durability="sync")
        snapshot = graph.get_state(cfg)
        assert not snapshot.next
        assert snapshot.values["approved"] is True
        assert snapshot.values["status"] == "completed"
        assert len(list_todos(db)) == 1
        assert list_todos(db)[0]["task_id"] == task_id
        assert snapshot.values["result"] == list_todos(db)[0]
        assert any(item.values.get("status") == "approved" for item in graph.get_state_history(cfg))


def test_reject_has_no_business_write_and_isolates_threads(tmp_path):
    db = tmp_path / "tasks.sqlite3"
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        graph.invoke({"direct_title": "拒绝这个"}, config("a"), durability="sync")
        graph.invoke({"direct_title": "保留这个"}, config("b"), durability="sync")
        graph.invoke(Command(resume=False), config("a"), durability="sync")
        state = graph.get_state(config("a"))
        assert not state.next
        assert state.values["approved"] is False
        assert state.values["status"] == "rejected"
        assert "result" not in state.values
        assert graph.get_state(config("b")).next == ("review_task",)
        assert list_todos(db) == []


def test_model_plan_path_and_clarification(tmp_path, monkeypatch):
    db = tmp_path / "tasks.sqlite3"
    calls = []

    def fake_plan(query):
        calls.append(query)
        if query == "删除文件":
            return TaskPlan(action="clarify", title="")
        return TaskPlan(action="create_todo", title="编写测试")

    monkeypatch.setattr(lesson21, "extract_task_plan", fake_plan)
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        graph.invoke({"query": "帮我创建编写测试的待办"}, config("a"), durability="sync")
        assert graph.get_state(config("a")).next == ("review_task",)
        graph.invoke(Command(resume=True), config("a"), durability="sync")
        assert calls == ["帮我创建编写测试的待办"]  # 恢复不重复规划
        graph.invoke({"query": "删除文件"}, config("b"), durability="sync")
        snapshot = graph.get_state(config("b"))
        assert not snapshot.next
        assert snapshot.values["status"] == "needs_clarification"
        assert len(list_todos(db)) == 1


def test_retry_after_business_commit_does_not_duplicate(tmp_path, monkeypatch):
    db = tmp_path / "tasks.sqlite3"
    cfg = config("retry")
    original = lesson21.create_todo

    def commit_then_fail(*args):
        original(*args)
        raise RuntimeError("模拟 SQLite 已提交但节点还未返回时发生故障")

    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        graph.invoke({"direct_title": "生成报告"}, cfg, durability="sync")
        monkeypatch.setattr(lesson21, "create_todo", commit_then_fail)
        with pytest.raises(RuntimeError, match="模拟"):
            graph.invoke(Command(resume=True), cfg, durability="sync")
        snapshot = graph.get_state(cfg)
        assert snapshot.next == ("execute_task",)
        assert snapshot.values["approved"] is True
        assert len(list_todos(db)) == 1
        before = list_todos(db)[0]

    monkeypatch.setattr(lesson21, "create_todo", original)
    assert main(["--db", str(db), "--thread-id", "retry", "retry"]) == 0
    assert list_todos(db) == [before]
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        assert graph.get_state(cfg).values["status"] == "completed"


def test_idempotency_rejects_conflicting_title(tmp_path):
    db = tmp_path / "tasks.sqlite3"
    lesson21.initialize_todos(db)
    first = create_todo(db, "fixed-id", "原始标题")
    assert create_todo(db, "fixed-id", "原始标题") == first
    with pytest.raises(ValueError, match="不同标题"):
        create_todo(db, "fixed-id", "替换标题")
    assert list_todos(db) == [first]


def test_invalid_resume_cannot_approve(tmp_path):
    db = tmp_path / "tasks.sqlite3"
    cfg = config("invalid")
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_task_graph(saver, db)
        graph.invoke({"direct_title": "实验"}, cfg, durability="sync")
        with pytest.raises(ValueError, match="布尔值"):
            graph.invoke(Command(resume="false"), cfg, durability="sync")
    assert list_todos(db) == []


@pytest.mark.parametrize("action,title", [
    ("create_todo", " "),
    ("create_todo", "a" * 201),
    ("clarify", "非空标题"),
    ("delete_file", "文件"),
])
def test_invalid_structured_plan(action, title):
    with pytest.raises(ValidationError):
        TaskPlan(action=action, title=title)


def test_cli_cross_process_and_lifecycle(tmp_path):
    db = tmp_path / "tasks.sqlite3"
    options = ["--db", str(db), "--thread-id", "cli"]
    prefix = [sys.executable, "-m", "app.lesson21", *options]

    def run(*args):
        return subprocess.run([*prefix, *args], capture_output=True, text=True, encoding="utf-8")

    assert run("approve").returncode != 0
    started = run("start", "提交课程", "--title")
    assert started.returncode == 0, started.stderr
    assert "pending_review" in started.stdout
    assert run("start", "再次创建", "--title").returncode != 0
    assert json.loads(run("list").stdout) == []
    inspected = run("inspect")
    assert "review_task" in inspected.stdout
    executed = run("approve")
    assert executed.returncode == 0, executed.stderr
    assert "completed" in executed.stdout
    assert len(json.loads(run("list").stdout)) == 1
    assert run("approve").returncode != 0
    assert run("retry").returncode != 0
    assert run("history").returncode == 0
