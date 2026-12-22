# S7-02（第 20 课）：Checkpoint、持久化与恢复

## 学习目标与前置知识

复习第 16 课 State、Node、Edge，第 18 课固定图与工具调用，第 19 课 Memory。将业务指标查询图编译成带 Checkpointer 的图，分三个独立进程启动、查看、恢复。实际保存 SQLite 检查点，不依赖 LLM 请求、Embedding 或 API Key；复用第 8 课真实指标目录工具。

本节仅使用静态断点模拟服务退出，不涉及批准、拒绝或动态 interrupt；第 21 课再讲 Human-in-the-loop。

## 20.1 为什么需要 Checkpoint

- State（状态）：节点之间共享的业务数据。
- Checkpoint（检查点）：LangGraph 在执行过程中保存的状态和恢复所需的执行信息。
- Checkpointer（检查点保存器）：负责保存和读取检查点的组件。
- Thread（执行线程）：一组关联的检查点，使用 thread_id 标识，不是 Python 操作系统线程，也不是登录身份。
- StateSnapshot（状态快照）：get_state 返回的可查看状态及运行信息，包含 values、next、config、created_at、metadata、tasks 等。
- Persistence（持久化）：使用 SQLite 文件而非进程内存，进程退出后仍能恢复。
- Recovery（恢复）：根据已有检查点继续尚未完成的图执行，而不是重新提交用户输入。

第 19 课保存用户记忆与对话历史；第 20 课保存工作流执行进度。两者可配合，但不要求用长期记忆恢复任务。

## 20.2 完整示例和调用链

文件：[`app/lesson20.py`](../../projects/database-agent/app/lesson20.py)。从 main() 入口沿调用顺序阅读；不重新实现第 8 课工具。

```mermaid
flowchart TD
  START([START]) --> L[lookup_metric]
  L --> S[(SQLite checkpoint)]
  S --> B[静态断点后退出进程]
  B --> R[相同 thread_id + invoke None]
  R --> F[format_answer]
  F --> E([END])
  F --> C[(新的 checkpoint)]
```

上图是运行观察图，不是实际图节点定义；实际图只有 lookup_metric 和 format_answer 两个业务节点。Checkpoint 由 LangGraph 自动保存，不是业务节点。

## 20.3 图结构与 Checkpointer

先展示完整 build_checkpoint_graph()，再讲 CheckpointState 和两个节点。State 中仅保留 metric、tool_result、answer。第 8 课工具返回 JSON 字符串，查询节点直接存入 State；整理节点解析一次，不做重复转换和校验。

builder.compile(checkpointer=checkpointer, interrupt_before=["format_answer"]) 的两个参数：
- checkpointer 绑定保存器。没有它，普通图在进程结束后不能仅凭 thread_id 恢复。
- interrupt_before 设置静态断点，在 format_answer 前停止。仅用于演示可恢复执行（并非人工审批）。

SQLiteSaver 正确类名为 SqliteSaver。from_conn_string 是上下文管理器，退出 with 释放数据库连接；每次进程重新创建图与连接，不需要保存 Python 运行对象。实际数据库文件独立于业务数据库。

## 20.4 thread_id 与 StateSnapshot

入口构造 config = {"configurable": {"thread_id": thread_id}}，传给 invoke、get_state、get_state_history。该标识在创建、查看和恢复时保持相同。一个新的 thread_id 对应新的任务；示例拒绝对已有任务重复 start，避免把新输入误交给已存在的执行状态。真实服务还必须校验用户身份、任务归属、并发访问，thread_id 不是权限。

get_state(config) 读取此 thread_id 最新状态快照，不执行节点。重点：
- snapshot.values：当前业务 State。
- snapshot.next：下一步待执行的节点名元组；本例暂停时为 ("format_answer",)，结束时为空。
- snapshot.config["configurable"]["checkpoint_id"]：当前检查点 ID。同一个 thread_id 可能有多个 checkpoint_id。
- snapshot.created_at：无已有快照时为 None；用于判断任务是否存在。

CLI 将元组 next 输出为 JSON 数组。不要把整个 StateSnapshot 和业务 State 混为一谈。get_state_history 返回历史快照（最新在前），初始输入和中间步骤也会有快照；不是只在显式暂停时才写入。

## 20.5 保存与恢复入口

首次运行 graph.invoke({"metric": "订单数"}, config, durability="sync")。查询后到达静态断点，保存已完成的 State 和待执行信息。退出 with，连接关闭，进程结束。

第二次运行 graph.invoke(None, config, durability="sync")，用相同 SQLite 文件、相同 thread_id、新建的相同图。None 表示此静态断点示例中不提交新的业务输入，而从已有状态继续。resume 前检查任务存在且 snapshot.next 非空，拒绝恢复已完成任务。durability="sync" 让检查点写入在下个执行步骤之前完成，适合本节清楚观察持久化；不要误认为它把外部副作用也变成了原子操作。

Checkpoint 不是 Python 函数调用栈的任意行存档。节点若执行中途异常，可能重新执行节点。真实写数据库、发邮件、支付等副作用需额外幂等键/事务/去重；本节只读取指标定义、整理字符串，不产生外部业务写操作。恢复后的图定义和 State 兼容性也需要管理。

## 20.6 实际运行

在 projects/database-agent 下：
```powershell
python -m pip install -r requirements.in
python -m app.lesson20 --thread-id task-001 start 订单数
python -m app.lesson20 --thread-id task-001 inspect
python -m app.lesson20 --thread-id task-001 resume
python -m app.lesson20 --thread-id task-001 history
```

默认数据库 data/checkpoints/lesson20.sqlite3，已排除 Git。可通过 --db 指定其他 SQLite 文件；参数放在 start 等子命令之前。再次演示使用不同 thread_id。

预期：start 打印 [lookup_metric]，输出 next 为 ["format_answer"]，values 有 metric 和 tool_result，无 answer。inspect 不执行节点，checkpoint_id 不变。resume 只打印 [format_answer]，新快照 next 为 []，values 新增 answer。history 显示最近到最早的检查点。

不需要修改 .env 或真实数据库。测试：python -m pytest -q tests/test_lesson20.py。离线验证跨连接恢复、不同 thread_id 隔离、CLI 生命周期、未知指标；课堂只演示真实运行，不讲 test 文件。

## 持久化后端比较

| 后端 | 进程重启 | 适用 |
|---|---|---|
| InMemorySaver | 丢失 | 进程内实验或测试 |
| SqliteSaver | 文件保留则可恢复 | 本地、小型教学/原型 |
| PostgresSaver | 独立数据库保存 | 多实例生产部署 |

生产环境还要管理权限、并发、数据保留/清理、加密和迁移。Checkpoint 存储不等于用户长期记忆的语义检索。

## Summary

State 是业务数据；Checkpointer 是存取机制；Checkpoint 是实际持久化记录；StateSnapshot 是读取结果；thread_id 定位执行线程；checkpoint_id 定位具体检查点；invoke(None, config) 在本节静态断点下继续执行。下一课使用动态 interrupt 与 Command(resume=...) 处理真实人工审核。

## 面试题与口语化参考答案

1. **为什么不能只保存 State？** State 只表示当前数据，不说明下一步执行到哪里。LangGraph 的检查点还带有恢复需要的运行信息，因此可以让框架继续尚未执行的节点。
2. **thread_id 与 checkpoint_id 有什么差别？** thread_id 像存档槽，一个任务有多个存档版本；checkpoint_id 像具体的一次存档。只传 thread_id 通常读取该执行线程最新检查点。
3. **为什么用 SQLite 而不是 InMemorySaver？** 内存保存器只能在进程活着的时候记住状态；SQLite 将数据保存到文件，重新创建保存器后还可以读取，适合本地跨进程恢复。
4. **恢复时为什么传 None 而不是原问题？** None 表示不提交新输入，使用已经保存的任务状态继续；重新提交原输入可能触发新的工作流步骤。
5. **有检查点就能保证副作用不重复吗？** 不能。如果节点完成外部操作后在检查点写入前崩溃，恢复可能重跑。写入操作需要幂等、事务、去重等业务保障。

## 知识地图

State/Node/Edge（16–18） → Checkpointer 与 thread_id → 保存 SQLite → get_state / get_state_history → invoke(None) 恢复 → 动态人工审核（21）。Memory（19）是另一条用户上下文管理链路。

参考官方文档：[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)、[Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)、[SQLite package](https://pypi.org/project/langgraph-checkpoint-sqlite/3.2.0/)。
