# 第 6 周：LangGraph

## 本周目标

围绕 LangGraph 完成 3 节课，并将成果接入持续演进的 Database Agent。

## 课程安排

### S6-01：State、Node、Edge

**实践任务：** 用状态、节点和边表达一个最小流程，并跟踪每一步的状态变化。

课程文档：[S6-01 State、Node、Edge](S6-01-state-node-edge.md)

代码：`projects/database-agent/app/lesson16.py`

本节使用线性 RAG 工作流，复用第 15 节 `run_rag()`，重点理解 State 的读写、Node 的职责、Edge 的执行连接，以及 compile() 和 invoke() 的区别。

### S6-02：条件路由、循环与终止条件

**实践任务：** 根据校验结果走不同分支，设置循环上限和终止条件。

课程文档：[S6-02 条件路由、循环与终止条件](S6-02-conditional-routing-loop-termination.md)

代码：`projects/database-agent/app/lesson17.py`

### S6-03：Workflow 与 Agent 的区别及混合架构

**实践任务：** 把确定性校验和模型决策放进同一个可控流程，比较两者职责。

课程文档：[S6-03 Workflow 与 Agent 的区别及混合架构](S6-03-workflow-agent-hybrid-architecture.md)

代码：`projects/database-agent/app/lesson18.py`

模型进行一次结构化行动选择；后端保留固定校验、执行和结果检查，复用第 8 课工具及第 17 课自适应 RAG。

## 本周验收


- 能说明 State、Node、Edge 的职责。
- 能沿着执行图解释节点的执行顺序和状态变化。
- 能解释 compile() 与 invoke() 的区别。
- 能口头解释本周核心架构决策。
- 能区分固定工作流、模型路由与多轮 Agent Loop，解释模型的行动如何受后端控制。
