import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from app.lesson20 import build_checkpoint_graph, main


def test_checkpoint_survives_reopen(tmp_path):
    db = tmp_path / "checkpoint.sqlite3"
    config = {"configurable": {"thread_id": "task-1"}}
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_checkpoint_graph(saver)
        graph.invoke({"metric": "订单数"}, config, durability="sync")
        snapshot = graph.get_state(config)
        assert snapshot.next == ("format_answer",)
        assert "COUNT(orders.id)" in snapshot.values["tool_result"]
        assert "answer" not in snapshot.values
        checkpoint_id = snapshot.config["configurable"]["checkpoint_id"]

    # A fresh connection and compiled graph simulate restarting the service.
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_checkpoint_graph(saver)
        assert graph.get_state(config).config["configurable"]["checkpoint_id"] == checkpoint_id
        graph.invoke(None, config, durability="sync")
        snapshot = graph.get_state(config)
        assert not snapshot.next
        assert "COUNT(orders.id)" in snapshot.values["answer"]
        history = list(graph.get_state_history(config))
        assert history[0].values == snapshot.values
        assert any(item.next == ("format_answer",) for item in history)


def test_threads_are_isolated(tmp_path):
    db = str(tmp_path / "checkpoint.sqlite3")
    first = {"configurable": {"thread_id": "a"}}
    second = {"configurable": {"thread_id": "b"}}
    with SqliteSaver.from_conn_string(db) as saver:
        graph = build_checkpoint_graph(saver)
        graph.invoke({"metric": "订单数"}, first, durability="sync")
        assert graph.get_state(second).created_at is None
        graph.invoke({"metric": "销售额"}, second, durability="sync")
        graph.invoke(None, first, durability="sync")
        assert graph.get_state(first).values["metric"] == "订单数"
        assert graph.get_state(second).values["metric"] == "销售额"
        assert graph.get_state(second).next == ("format_answer",)


def test_cli_start_inspect_resume_history(tmp_path, capsys):
    options = ["--db", str(tmp_path / "checkpoint.sqlite3"), "--thread-id", "demo"]
    assert main([*options, "start", "订单数"]) == 0
    assert "[lookup_metric]" in capsys.readouterr().out
    assert main([*options, "inspect"]) == 0
    assert '"format_answer"' in capsys.readouterr().out
    assert main([*options, "resume"]) == 0
    output = capsys.readouterr().out
    assert "[lookup_metric]" not in output
    assert "[format_answer]" in output
    assert '"answer"' in output
    assert main([*options, "history"]) == 0
    assert "checkpoint_id" in capsys.readouterr().out


def test_cli_rejects_invalid_lifecycle(tmp_path):
    options = ["--db", str(tmp_path / "checkpoint.sqlite3"), "--thread-id", "demo"]
    with pytest.raises(SystemExit):
        main([*options, "resume"])
    main([*options, "start", "销售额"])
    with pytest.raises(SystemExit):
        main([*options, "start", "订单数"])
    main([*options, "resume"])
    with pytest.raises(SystemExit):
        main([*options, "resume"])


def test_unknown_metric(tmp_path, capsys):
    options = ["--db", str(tmp_path / "checkpoint.sqlite3"), "--thread-id", "unknown"]
    main([*options, "start", "未知指标"])
    main([*options, "resume"])
    assert "当前指标目录中没有该指标" in capsys.readouterr().out
