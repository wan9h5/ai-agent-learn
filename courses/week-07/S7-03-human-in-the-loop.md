# S7-03（第 21 课）：Human-in-the-loop、暂停、审核与继续

## 学习目标与前置知识

掌握动态中断 interrupt()、人工决策 Command(resume=...)、批准/拒绝路由，以及真实写操作在恢复时的最小幂等保护。在第 20 课 Checkpoint 的基础上，首次实现一个任务型场景：把用户请求转换为本地待办计划，等待人工审批，然后真正写入 SQLite。

复用第 3～5 课结构化输出、第 6 课模型调用与重试、第 16～18 课 State/Node/Edge 与条件路由、第 20 课 SqliteSaver。第 19 课记忆不需要参与这一条任务执行链路；现有数据库问答主线不变。不是复杂 Planner、任务队列、多 Agent 或通用写 SQL。

## 21.1 术语与背景

| English | 中文 | 工程职责 |
|---|---|---|
| Human-in-the-loop (HITL) | 人在回路中 | 重要决策由人作出，自动流程负责其余步骤 |
| Dynamic interrupt | 动态中断 | 在节点内部暂停，向调用方返回审核信息 |
| Resume command | 恢复命令 | 将外部审核值交给当前中断，恢复执行 |
| Side effect | 副作用 | 持久化数据、调用外部服务等实际状态改变 |
| Idempotency | 幂等性 | 相同任务重复执行仍只产生一条业务记录 |
| Audit | 审核记录 | 检查点中保存计划、批准值、执行状态与结果 |

用户：“帮我创建一个完成接口文档的待办。”模型不直接修改数据库，也无法代替人批准。应用必须先展示实际计划，批准后才允许写业务表，拒绝就结束。必要的鉴权必须由应用完成，不能仅依靠 Prompt。

## 21.2 完整执行链路

代码：[`app/lesson21.py`](../../projects/database-agent/app/lesson21.py)。先读 main、build_task_graph 的完整函数，再按节点执行顺序逐步拆解。

```mermaid
flowchart TD
  S([START]) --> P[plan_task: 结构化计划]
  P -->|不明确或不支持| E([END])
  P -->|创建待办| R[review_task: interrupt]
  R --> H[检查点 + 人工审核]
  H -->|Command resume True| X[execute_task: SQLite 写入]
  H -->|Command resume False| N[reject_task: 取消]
  X --> E
  N --> E
```

图中 H 是外部交互，不是 LangGraph 节点。实际图有四个节点和两个条件路由，框架自动保存检查点。首次 start 调用在 review_task 中断并返回，不阻塞 Python 进程等待用户。inspect 不执行节点。approve/reject 使用相同数据库文件、同一 thread_id 和新编译的图恢复。

## 21.3 生成结构化计划

TaskPlan 是 Pydantic 模型，action 只接受 create_todo 或 clarify，title 经过长度和空值校验。extract_task_plan() 使用第 6 课的 build_chat_model()、invoke_with_retry() 和已学的 with_structured_output()。模型只决策是否可以形成这一种计划及标题，无权选择直接写入、添加工具或自行审批。

plan_task() 接收 State。普通入口传 query，LLM 生成 TaskPlan 实例；--title 入口传 direct_title，用于无模型的离线演示。这两个入口生成同一种计划，不重复校验已成功解析的模型实例；model_dump() 只为将计划保存为普通字典。create_todo 计划生成独立 task_id，和 plan 一起在审核前保存；clarify 直接进入 END，无审批或写入。

## 21.4 interrupt() 动态中断

先读完整 review_task()。第一次调用 interrupt(payload) 会暂停，payload 包含提示、task_id 和待审批计划。默认 invoke 接口的结果是 State 字典，动态中断通过 result["__interrupt__"] 暴露；中断对象的 value 是提供的 payload。inspect 读取 snapshot.tasks 中的 interrupts，不是仅凭 next 判断动态中断。

此时 approved 变量尚未赋值，节点未返回 approved；其前序节点已完成并保存，status 为 pending_review。SQLite Checkpoint 记录下一步与相关执行信息；和第 20 课 interrupt_before 静态断点不同，本节从业务节点内部发起中断，且传入具体审核数据。

## 21.5 Command 与人工输入

批准：graph.invoke(Command(resume=True), config, durability="sync")。
拒绝：graph.invoke(Command(resume=False), config, durability="sync")。

恢复时 LangGraph 从 review_task 的开头重跑，此次 interrupt() 返回外部布尔值。注意不要在 interrupt() 之前产生不可重复的副作用；恢复也不意味着重跑所有已经完成的节点。review_task 返回 approved 和 status；route_review 只读取 State、选择 execute 或 reject，不再请求 LLM。严格检查 Boolean，字符串 "false" 不能被当成批准；CLI 本身只允许 approve/reject 两种合法命令。应用入口必须验证任务当前确实处于动态中断；错误的或完成的 thread_id 不允许人工恢复。

## 21.6 真实写入、审核记录与幂等

execute_task() 再次确认批准状态和操作种类，这是副作用之前的业务授权边界，而不是重复结构校验。create_todo() 使用参数化 SQL 真实写入 lesson21_todos 表；reject_task() 只结束状态，不写待办。

业务表与 Checkpoint 表为了本地教学保存在同一个 SQLite 文件中，但它们不是同一张表，也不是一个原子事务。Checkpoint 记录图运行状态和审核结果，lesson21_todos 记录真实待办。SqliteSaver 不会替应用写待办。task_id 是计划节点产生的稳定业务幂等键，与 thread_id 和 checkpoint_id 不是同一个概念；主键约束与 ON CONFLICT DO NOTHING 确保重复执行相同 ID 不创建第二条记录。同 ID 不同标题则拒绝，不能覆盖旧记录。

durability="sync" 提供同步检查点持久化，不能保证 SQLite 业务事务和图检查点同时提交。如果业务已提交但节点尚未完成就发生故障，恢复可能再次调用写入。retry 只允许已批准且下一节点为 execute_task 的任务，通过 invoke(None, config) 重试；它不能替代未完成的人工审核。

history 可查看历史快照中的批准与状态，用于本地观察；这不是生产级合规审计日志。thread_id 不代表身份，CLI 不实现多人身份验证、并发审批或多实例部署。

## 21.7 运行示例（真实 SQLite、无需模型）

在 projects/database-agent 下，使用现有 Python 3.12 虚拟环境，无需新增依赖。默认数据库 data/checkpoints/lesson21.sqlite3 已被 .gitignore 排除；也可在子命令前通过 --db 指定独立演示文件。

```powershell
python -m pip install -r requirements.in
python -m app.lesson21 --thread-id todo-001 start "完成项目的接口文档" --title
python -m app.lesson21 --thread-id todo-001 inspect
python -m app.lesson21 list
python -m app.lesson21 --thread-id todo-001 approve
python -m app.lesson21 list
python -m app.lesson21 --thread-id todo-001 history
```

在新的示例数据库中，start 后看到 pending_review、next 为 ["review_task"]，interrupts 显示计划，没有 approved，也没有 result；list 为 []。approve 在另一进程读取同一检查点，review_task 再次执行，随后 execute_task 真正写入；status 为 completed，next 为 []，list 出现一条包含 task_id、title、created_at（SQLite UTC 时间）的记录。再次 approve 会报错，不会新增记录。

拒绝分支：

```powershell
python -m app.lesson21 --thread-id todo-002 start "取消这个演示待办" --title
python -m app.lesson21 --thread-id todo-002 reject
python -m app.lesson21 list
```

结果 status 为 rejected，数据库仍只有之前批准的记录。再次运行 start 时使用新的 thread_id。实际系统不应通过新 thread_id 绕过授权或任意修改已批准的计划。

## 21.8 自然语言入口、配置与边界

如需调用真实 LLM，复用项目现有 .env（由 .env.example 配置 LLM_API_KEY、LLM_MODEL、LLM_BASE_URL），并确保模型支持严格 JSON Schema 输出；不要提交密钥。

```powershell
python -m app.lesson21 --thread-id todo-003 start "帮我创建一条学习 LangGraph 的待办"
python -m app.lesson21 --thread-id todo-003 inspect
python -m app.lesson21 --thread-id todo-003 approve
```

模型调用发生在 plan_task，审核和恢复不重复调用模型。对于不清晰的请求，模型可返回 clarify 并结束。本节不集成到第 18/19 课的业务问答入口，也不实现任意 SQL、真实外部邮件或生产级权限。结构化计划仍需要人工核对内容。

常见问题：
- 找不到 thread_id：检查 --db 文件和 ID 是否与 start 一致。
- 任务没有待审核的动态中断：先 inspect；已完成或澄清结束的任务不能再次审批。
- 模型配置不完整：检查 .env；仅学习 HITL 可使用 --title。
- 写入失败：检查本地数据库目录权限、锁和磁盘；若状态仍为 approved 且 next 为 execute_task，才使用 retry。

```powershell
python -m app.lesson21 --thread-id todo-003 retry
python -m pytest -q tests/test_lesson21.py
```

自动化覆盖跨进程批准、拒绝、线程隔离、模拟模型计划、澄清、非法审核输入、重复任务 ID、已经写入后的故障重试。课堂用 CLI/print 演示真实链路，不逐行讲测试代码。

## Summary

LLM 提出计划，应用校验，LangGraph 编排状态与中断，人工给出决定，确定性节点控制副作用。动态中断使用 interrupt() + Command(resume=...)；静态恢复或已批准节点错误后的继续执行可以使用 invoke(None)。检查点解决流程恢复，而数据库唯一约束解决相同业务任务重复写入。

## 面试问题与参考答案

1. **静态与动态中断有什么区别？** 静态断点由 compile 的参数决定，适合开发调试；动态 interrupt 在节点内部发起，可返回审核信息并通过 Command 接收外部输入。
2. **为什么审核暂停时不能直接调用原始输入重新开始？** 会发起新的执行并可能重做已经完成的步骤。应基于同一 thread_id 的检查点恢复指定中断。
3. **interrupt 恢复时从哪里执行？** 包含中断的节点从头重跑，命中 interrupt 后接收 resume 值；之前已完成的计划节点不需要再次运行。
4. **为什么 Checkpoint 仍需要幂等键？** 业务写入和检查点保存通常并非同一个原子事务；故障恢复可能使写入节点重跑。稳定 task_id 配合唯一约束使同一个计划重复尝试仍只有一条记录。
5. **人工审核如何保证安全？** 模型只能提出计划；真实审批必须校验身份、任务归属、当前状态和批准内容。执行层再强制检查权限，不接受模型伪造批准，不仅依赖 Prompt。

## 动手练习与验收

用两个不同 thread_id 分别批准和拒绝；在新进程中 inspect、approve/reject；确认审批前无待办新增、批准后只新增一条、拒绝后没有新增、已完成任务不能重复审批。解释 thread_id、checkpoint_id、task_id 的不同职责。验收后进入第 22 课 MCP。

参考：[LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)、[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)。
