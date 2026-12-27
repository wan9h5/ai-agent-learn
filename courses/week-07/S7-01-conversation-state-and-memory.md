# S7-01：对话状态、短期记忆与长期记忆

## 1. 学习目标与前置知识

- 区分消息、对话历史、单次任务 State、短期记忆、长期记忆与 RAG 知识库。
- 使用 `(user_id, session_id)` 管理有限长度的会话历史，通过 `user_id` 读取跨会话的偏好。
- 将长期记忆与近期上下文用于追问改写，并复用第 18 课混合图完成业务问答。
- 理解存储、检索、注入、写入、更新和遗忘各自的职责。

前置：第 2 课历史裁剪、第 6 课模型调用、第 8 课指标目录、第 18 课混合图。

## 2. 核心术语

| 英文 | 中文 | 本节职责 |
|---|---|---|
| Message History | 消息历史 | 已经发生的用户输入与助手回答 |
| Task State | 任务状态 | 单次图执行中的 query、decision、attempts、response、status |
| Short-term Memory | 短期记忆 | 当前会话的近期问答，供后续轮次参考 |
| Long-term Memory | 长期记忆 | 跨会话复用的、经用户明确保存的关注指标 |
| Session ID / User ID | 会话标识 / 用户标识 | 会话与用户数据隔离范围 |
| Memory Retrieval | 记忆检索 | 读取当前会话和当前用户相关内容 |
| Query Resolution | 问题补全 | 用已有上下文补全当前问题中的指代 |

## 3. 问题背景与设计选择

第 18 课每次 run_hybrid 都重新开始一次图执行。例如先问“订单数是什么”，再问“它的计算口径呢”，后一次调用只看到第二句话，无法可靠识别“它”。第 2 课已有进程内对话历史，本课将这一思路接到现有业务工作流，并增加跨会话、跨进程的明确记忆。

不把完整聊天记录全部复制到长期记忆，也不把上一次 graph 的 attempts/decision 直接交给下一次任务。完整历史存档、滚动上下文、业务状态和长期偏好是不同数据。此处用最多 3 个完整问答轮次演示短期记忆，用 SQLite 按用户主键保存一个经过指标目录验证的偏好；不做自动抽取、向量化记忆或任务恢复。

适用：同会话追问、跨会话复用明确偏好。不适用：跨服务共享会话、任意事实记忆、并发写入协调、严格 Token 控制或中断续跑。长期记忆定义取决于跨会话使用范围，不是简单按保存天数划分。

## 4. 整体执行链路

```mermaid
flowchart TD
    A[输入 user_id、session_id、query] --> B[run_memory_turn]
    B --> C[SessionHistory.get]
    B --> D[PreferenceStore.recall]
    C --> E[resolve_query]
    D --> E
    E --> F[run_hybrid：第18课 Graph]
    F --> G[读取有效 answer]
    G --> H[SessionHistory.append 完整轮次]
    H --> I[MemoryTurnResult]
    F -->|任务异常| J[传播异常，不写半轮历史]
    K[/remember、/forget/] --> L[PreferenceStore：SQLite]
```

短期记忆按 `(user_id, session_id)` 读取；长期偏好按 `user_id` 读取。模型只读取参考上下文，不能自行写入长期记忆。没有任何记忆时，resolve_query 原样返回当前输入；有记忆时多做一次结构化模型调用。第 18 课仍负责 action 决策和结果校验，RAG 路径仍复用第 17 课。

## 5. 可运行代码与配置

- `projects/database-agent/app/lesson19.py`：SessionHistory、PreferenceStore、ResolvedQuery、resolve_query、run_memory_turn 和交互 CLI。
- `projects/database-agent/tests/test_lesson19.py`：会话隔离、裁剪、真实 SQLite 持久化、更新/删除、上下文注入、真实混合图集成和边界测试。
- 已有 `requirements.in` 与 `.env` 无需变更，使用 Python 标准库 sqlite3，默认记忆文件 `data/memory/lesson19.sqlite3`（不纳入 Git）。

```powershell
cd projects/database-agent
python -m pip install -r requirements.in
python -m app.lesson19 --user-id alice --session-id s1
```

真实模型问答需要此前的 LLM 配置，RAG 还需要 Embedding 及第 13 课索引。控制命令不发起模型请求。CLI 中的用户 ID 仅是本地教学标识，不是身份认证；生产系统必须由服务端认证后确定 user_id。

## 6. 运行步骤与预期结果

在同一个 CLI 中依次输入：

```text
订单数是什么？
它的计算口径呢？
/history
/remember 销售额
/session s2
/recall
我关注的指标的计算口径是什么？
/history
/clear
/recall
/exit
```

第一问没有上下文时直接进入第 18 课；第二问预期被改写成“订单数的计算口径是什么？”；终端的 `[memory]` 输出可观察历史数量和 resolved_query。s2 的首次提问历史为 0，但仍有销售额偏好。`/clear` 清除当前会话历史而不会删除长期偏好。

重新运行 `python -m app.lesson19 --user-id alice --session-id s3`，`/recall` 仍预期返回销售额；`/history` 为空。运行另一用户 `--user-id bob`，其 `/recall` 应为空。`/forget` 删除当前用户的偏好，再次 `/recall` 应为空。以上问答是设计预期，具体改写和路由仍取决于模型。

## 7. 关键代码讲解（从入口追踪）

1. `main()` 创建两个生命周期不同的存储对象并进入循环；演示 `/session` 修改会话范围、`/remember` 和 `/forget` 显式控制长期记忆。
2. `run_memory_turn()`：校验标识与查询；读取当前会话的历史和用户偏好；调用 resolve_query；执行 run_hybrid；只有得到合法回答后才 append；返回包含独立任务状态的 MemoryTurnResult。
3. `ConversationTurn` 与 `SessionHistory`：以完整轮次作为最小保存单位；get 返回 tuple，避免调用者直接修改容器；append 通过 `turns[-keep_turns:]` 控制长度；clear 只清当前键。
4. `PreferenceStore`：构造函数创建表；remember 复用指标别名和目录，参数化 INSERT/UPSERT 更新同一用户；recall 使用 WHERE user_id；forget 删除当前用户记录。SQLite 是长期记忆的持久化后端，不等同于记忆选择机制。
5. `resolve_query()`：无历史、无偏好时原样返回；否则将两类数据和当前问题组装为 JSON 参考数据，以 SystemMessage 约束改写职责，并由第 6 课 invoke_with_retry 调用；ResolvedQuery 校验结构、非空，不能保证语义一定正确。
6. `run_hybrid()`：原有图仍处理一个完整问题，没有将上一轮业务 attempts/status/response 带进下一轮。只有本轮 answer 写回历史，task_state 单独返回。

设计反例：如果使用 `history = []` 全局共享，不同用户可能互相看到历史；如果把每次输入都存为长期事实，临时意图、错误信息及敏感内容会被不当地保留；如果数据库里已有偏好但没有 recall/inject，模型并不会自动知道这条偏好。

## 8. 项目实践与工程边界

本节不修改 lesson18.py。记忆层是业务图的外部编排层，负责为每次图执行准备独立问题；应用可以选择更复杂的上下文注入或检索策略。SQLite 查询使用绑定参数；本例每个用户只有一个偏好，更新为最新显式选择，并可删除。历史仅在单进程中保留，单用户多会话的键隔离不是生产级鉴权；会话总数、并发、敏感数据管理、Token 预算仍需进一步设计。模型参考历史时可能改写错误，不能把提示词当安全控制；第 18 课本身不会执行真实 SQL 或写操作。

## 9. 测试与常见故障

```powershell
python -m pytest -q tests/test_lesson19.py
```

覆盖：用户与会话隔离、完整轮次裁剪、SQLite 重开后读写/删除、非法偏好不覆盖、首次跳过改写、历史与偏好进入模型、真实混合图指标路径、任务失败不追加、非法结构化输出阻止下游执行、空输入与参数校验。无需真实密钥。

- 换会话后无法承接上一个会话：这是短期记忆的隔离设计。
- 重启后 /history 为空而 /recall 仍有偏好：内存与 SQLite 生命周期不同。
- 模型改写了不应修改的内容：查看 resolved_query，调整改写策略；后端校验仍需独立存在。
- 记忆数据库无法写入：检查本地目录与文件权限，不要把数据库文件提交到 Git。

## 10. 动手练习与验收

1. 用 `--keep-turns 1` 观察两轮以上对话后 `/history` 的变化；验收：只保留最近一个完整问答。
2. 同一个用户切换会话、另一个用户重新启动，再查看历史与偏好；验收：同用户跨会话偏好可复用，跨用户不共享。
3. 用 `/remember 营收`、`/remember 订单数`、`/forget` 验证写入、更新和遗忘；验收：别名规范化为销售额，更新不新增重复用户记录。

## 11. Summary

- 对话历史是数据；短期记忆是围绕当前会话保存、取回并使用近期相关数据的机制。
- 任务 State 关注一次执行的进度，与跨轮对话记忆的生命周期不同。
- 长期记忆跨会话复用某些被筛选的信息，而非完整历史的另一份拷贝。
- 模型只知道本次传入的上下文；持久化、检索和注入是三个不同环节。
- 下一课 S7-02 学习 Checkpoint、持久化和图执行恢复；本节未实现恢复未完成任务。

## 12. 面试题与参考答案

1. **短期和长期记忆区别？** 看数据使用范围和生命周期：本课近期历史按用户和会话隔离，长期偏好按用户读取，可跨会话和进程；不是天数的区别。
2. **把数据存入 SQLite 就有了模型记忆吗？** 还没有。后端要 recall 相关信息，再把它传给模型；如果本轮没有提供它，模型并不会自动访问数据库。
3. **为什么不把第 18 课所有 State 保存并用于下一轮？** 每轮可能是一个全新任务，旧 action、attempts、response 会污染新流程。跨轮复用上下文，单次任务状态独立。若要恢复同一个未完成任务，需要下一课的 Checkpoint。
4. **如何避免用户记忆泄露？** 本地示例按用户和会话参数化查找，生产需使用鉴权后的用户身份和访问控制，避免信任调用者填写的 user_id。长期记忆还应支持明确写入、更新、删除和数据最小化。
5. **短期记忆是否等于 context window？** 前者在应用侧管理历史；后者是本次模型请求可处理的 Token 容量。即使保存很多轮次，也只能选择适合的内容传入；本例按轮次裁剪，不是精确 Token 控制。

参考：[LangChain Memory 的概念说明](https://docs.langchain.com/oss/python/concepts/memory)、[LangGraph Memory](https://docs.langchain.com/oss/python/langgraph/add-memory)。官方实现通过 State/Checkpointer 与 Store 管理记忆；本节先手写最小应用层存储，下一节才讲 Checkpointer。

## 本节进阶（19.6–19.9，选学）

基础实现完成后继续学习[长期记忆自动提取、语义检索与治理](S7-01-advanced-memory.md)。新增独立可运行模块，覆盖 LLM 候选提取、原文证据校验、Embedding 召回、槽位去重、冲突与显式更新、删除和 TTL。完成两部分再进入 S7-02 Checkpoint。


基础版的固定指标和 `/remember` 是隔离持久化机制的教学约定，不是通用产品交互；进阶版用普通问答自动记忆演示真实触发方式。两版均直接使用结构化实例，保留业务校验。