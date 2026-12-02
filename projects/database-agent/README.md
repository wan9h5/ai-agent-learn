# Database Agent：持续演进的课程项目

当前阶段：**S1-01 至 S2-03 已完成；S3-01 至 S3-03 的代码和课程文档已加入，等待本地运行验收。**

项目目前提供真实模型调用、多轮历史、流式输出、结构化查询意图、Prompt Template、Pydantic 校验、有限重试、模型适配，以及基于 LangChain Core 的 Agent 循环演示。当前尚未连接真实数据库，也没有执行 SQL。

## S3-01：Function Calling / Tool Calling

课程文档：[S3-01 Function Calling / Tool Calling 执行机制](../../courses/week-03/S3-01-function-calling.md)

新增文件：
- \`app/lesson07.py\`：定义指标查询工具、绑定工具、解析模型工具调用请求、通过白名单执行工具、构造 ToolMessage 并将结果交还模型。
- \`tests/test_lesson07.py\`：覆盖工具结果、未知工具、tool_call_id 关联、完整工具调用链、直接回答和空输入。

运行示例：

~~~powershell
.\\.venv\\Scripts\\python.exe -m app.lesson07 "查询订单数的定义和计算口径"
~~~

离线测试：

~~~powershell
.\\.venv\\Scripts\\python.exe -m pytest -q tests/test_lesson07.py
~~~

本节工具查询项目内置指标目录，不连接数据库或执行 SQL。当前实现只演示一轮工具调用；Agent 循环和终止条件安排在 S3-03。

## S3-02：工具定义、参数 Schema 与结果返回

课程文档：[S3-02 工具定义、参数 Schema 与结果返回](../../courses/week-03/S3-02-tool-definition-schema-results.md)

新增文件：
- \`app/lesson08.py\`：使用两个职责不同的工具演示显式 Pydantic args_schema、工具注册表、参数校验、业务结果、工具异常和 ToolMessage 回传。
- \`tests/test_lesson08.py\`：覆盖 Schema、正常工具结果、别名、未知指标、搜索、非法参数、未知工具、工具异常、多工具调用和模型结果回传。

运行示例：

~~~powershell
.\\.venv\\Scripts\\python.exe -m app.lesson08 schema
.\\.venv\\Scripts\\python.exe -m app.lesson08 lookup "订单数"
.\\.venv\\Scripts\\python.exe -m app.lesson08 search "订单"
.\\.venv\\Scripts\\python.exe -m app.lesson08 ask "订单数的定义和计算口径是什么？"
~~~

离线测试：

~~~powershell
.\\.venv\\Scripts\\python.exe -m pytest -q tests/test_lesson08.py
~~~

schema、lookup 和 search 命令不调用模型；ask 命令使用已有 .env 配置并产生真实模型请求。测试使用 FakeModel，不需要 API Key。

本节仍使用内置指标目录，不连接真实数据库，不执行 SQL；只实现一轮工具调用，不包含持续 Agent 循环。


## S3-03：使用 LangChain 构建 Agent 循环

课程文档：[S3-03 使用 LangChain 构建 Agent 循环](../../courses/week-03/S3-03-langchain-agent-loop.md)

新增文件：
- `app/lesson09.py`：复用第八节的工具和注册表，加入多轮 Agent Loop、完整消息历史、最大工具调用轮次和不带工具的最终归纳。
- `tests/test_lesson09.py`：覆盖多轮工具调用、单轮多个工具、直接回答、最大轮次、未知工具、非法配置和最终归纳边界。

运行示例：

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 schema
.\.venv\Scripts\python.exe -m app.lesson09 ask "先解释订单数的定义，再搜索销售相关指标，并总结两者的区别。"
.\.venv\Scripts\python.exe -m app.lesson09 ask "查询订单数并搜索销售指标" --max-iterations 3
~~~

离线测试：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson09.py
~~~

本节复用原有 .env 和模型配置，不新增依赖。最大轮次限制的是模型请求工具的轮数；达到上限后，最多再进行一次不绑定工具的最终归纳。本节仍不连接真实数据库，也不执行 SQL。

---
