# 第 7 周：Memory 与人工审核

## 本周目标
围绕“Memory 与人工审核”完成 3 节课，并将成果接入持续演进的项目。

## 课程安排

### S7-01：对话状态、短期记忆与长期记忆

**实践任务：** 比较对话历史、任务状态和长期记忆，避免将它们混为一谈。

课程文档：[S7-01 对话状态、短期记忆与长期记忆](S7-01-conversation-state-and-memory.md)

代码：`projects/database-agent/app/lesson19.py`。复用第 18 课图，增加会话隔离和用户偏好持久化。

进阶选学（19.6–19.9）：[LLM 自动记忆提取、语义检索、去重/冲突/更新与遗忘](S7-01-advanced-memory.md)。代码：`lesson19_memory_store.py`、`lesson19_advanced.py`；不改变第 20 课安排。

**本节必须包含：** 术语中英对照、原理解释、可运行代码、执行链路、项目集成、测试、Summary 和 3–5 道面试题。

### S7-02：Checkpoint、持久化与恢复

**实践任务：** 保存执行状态，模拟服务中断后恢复任务。

课程文档：[S7-02 Checkpoint、持久化与恢复](S7-02-checkpoint-persistence-recovery.md)。代码：`projects/database-agent/app/lesson20.py`；SQLite 持久化、静态断点、快照和历史查询及跨进程恢复。

**本节必须包含：** 术语中英对照、原理解释、可运行代码、执行链路、项目集成、测试、Summary 和 3–5 道面试题。

### S7-03：Human-in-the-loop、暂停、审核与继续

**实践任务：** 从简单任务计划开始，在写入本地 SQLite 待办任务前暂停，等待批准或拒绝，批准后真正创建记录，拒绝则不写入业务表；使用第 20 课 Checkpoint 恢复并做最小重复执行保护。

课程文档：[S7-03 Human-in-the-loop、暂停、审核与继续](S7-03-human-in-the-loop.md)。代码：`projects/database-agent/app/lesson21.py`。支持真实 LLM 自然语言计划和无需模型的 `--title` 演示入口。

**本节必须包含：** 术语中英对照、原理解释、可运行代码、执行链路、项目集成、测试、Summary 和 3–5 道面试题。

## 本周验收
- 三节课的代码均能按文档运行。
- 至少完成一项异常场景测试。
- 更新项目 README 与学习进度。
- 能口头解释本周核心架构决策。
