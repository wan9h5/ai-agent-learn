# 第 3 周：Tool Calling 与 LangChain Agent

## 本周目标
围绕“Tool Calling 与 LangChain Agent”完成 3 节课，并将成果接入持续演进的项目。

## 课程安排

### S3-01：Function Calling / Tool Calling 的执行机制
<badge>代码已提交，待本地验收</badge>

**课程文档：** [S3-01-function-calling.md](./S3-01-function-calling.md)

**新增代码：**
- \`projects/database-agent/app/lesson07.py\`
- \`projects/database-agent/tests/test_lesson07.py\`

**实践任务：** 追踪模型提出工具调用请求、应用执行工具、结果返回模型的完整过程。

**本节范围：** 单轮工具调用闭环；不实现 Agent 循环。工具使用内置指标目录，不连接真实数据库。

### S3-02：工具定义、参数 Schema 与结果返回
<badge>代码与讲义已同步，待本地验收</badge>

**课程文档：** [S3-02-tool-definition-schema-results.md](./S3-02-tool-definition-schema-results.md)

**新增代码：**
- \`projects/database-agent/app/lesson08.py\`
- \`projects/database-agent/tests/test_lesson08.py\`

**实践任务：** 定义至少两个职责清晰的工具，使用 Pydantic args_schema 校验参数，区分参数错误、业务错误和工具执行异常，并将结果包装成 ToolMessage。

**本节范围：** 工具定义、显式参数 Schema、工具注册与单轮结果回传；不实现持续 Agent 循环。

### S3-03：使用 LangChain 构建 Agent 循环

**实践任务：** 构建能选择工具、读取结果并结束任务的 Agent，加入最大迭代次数。


### S3-03：使用 LangChain 构建 Agent 循环
<badge>代码与讲义已提交，待本地验收</badge>

**课程文档：** [S3-03-langchain-agent-loop.md](./S3-03-langchain-agent-loop.md)

**新增代码：**
- `projects/database-agent/app/lesson09.py`
- `projects/database-agent/tests/test_lesson09.py`

**实践任务：** 将单轮工具调用扩展为多轮 Agent Loop，完整保留 AIMessage 与 ToolMessage 历史，设置最大工具调用轮次，并在达到上限后进行不带工具的最终归纳。

**本节范围：** 基于 LangChain Core 显式实现 Agent 循环；不使用高层 create_agent() 封装，不连接真实数据库，不执行 SQL。

## 本周验收

- 三节课的代码均能按文档运行。
- 至少完成一项异常场景测试。
- 更新项目 README 与学习进度。
- 能口头解释本周核心架构决策。
