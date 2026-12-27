# S3-03：使用 LangChain 构建 Agent 循环

## 1. 学习目标

完成本节后，你应该能够：

- 解释 Agent（智能体）与单轮 Tool Calling（工具调用）的区别。
- 看懂 Agent 如何反复调用模型、执行工具并更新消息历史。
- 解释为什么每轮工具执行后，必须把 AIMessage 和 ToolMessage 一起交回模型。
- 理解一个 AIMessage 可以包含多个 tool_calls。
- 解释 Agent 的结束条件和最大工具调用轮次。
- 读懂本节 Agent 的执行结果、测试和 CLI 输出。

本节的重点不是增加更多工具，而是把第八节的一次工具调用闭环变成一个有边界的循环。

## 2. 前置知识

本节直接复用：

- S3-01：模型提出工具请求，应用程序执行工具，ToolMessage 回传模型。
- S3-02：两个 LangChain Tool、Pydantic args_schema、工具注册表和参数校验。
- S2-03：复用 build_chat_model() 和现有 .env 模型配置。

本节不连接真实数据库、不执行 SQL，也不新增 API Key。

## 3. 核心术语

| English | 中文 | 含义 |
|---|---|---|
| Agent Loop | 智能体循环 | 模型判断下一步、应用执行工具、模型读取结果并继续判断的循环 |
| Agent | 智能体 | 能在给定边界内动态决定下一步行动的模型驱动程序 |
| Tool Round | 工具调用轮次 | 一次模型响应中提出一个或多个工具调用，并由应用执行这些调用 |
| Termination Condition | 终止条件 | 决定 Agent 何时停止循环的条件 |
| Max Iterations | 最大迭代次数 | 限制 Agent 最多执行多少轮工具调用，避免无限循环 |
| Tool Registry | 工具注册表 | 应用程序维护的工具名称到工具对象的映射 |
| Final Synthesis | 最终归纳 | Agent 停止继续调用工具后，根据已有结果生成最终回答 |

## 4. 为什么第八节还不算完整 Agent？

第八节的执行过程是固定的一轮：

~~~text
用户问题
   |
   v
模型判断并提出工具调用
   |
   v
应用程序执行工具
   |
   v
ToolMessage 返回模型
   |
   v
模型生成最终回答
   |
   v
结束
~~~

问题在于：模型读完工具结果后，可能发现还缺少信息。

例如用户问：

“先查一下订单数的定义，再搜索销售相关指标，最后告诉我两者有什么区别。”

可能发生：

1. 模型先调用 lookup_metric_definition。
2. 读取结果后，模型发现还需要搜索相关指标。
3. 模型再次调用 search_metric_catalog。
4. 读取第二次工具结果后，模型才生成最终回答。

第八节的代码只执行一轮工具调用，第二次工具调用不会自动发生。Agent Loop 就是为了解决这个问题。

## 5. Agent Loop 的完整执行流程

~~~text
用户输入
   |
   v
构造 SystemMessage + HumanMessage
   |
   v
model.bind_tools(tools)
   |
   v
模型调用 invoke(messages)
   |
   v
得到 AIMessage
   |
   v
是否包含 tool_calls？
   |
   +------ 否 ------> 最终回答 -> 结束
   |
   +------ 是
          |
          v
     应用检查工具注册表
          |
          v
     校验参数并执行工具
          |
          v
     生成 ToolMessage
          |
          v
     将 AIMessage + ToolMessage
     追加到 messages 历史
          |
          v
     是否达到最大工具调用轮次？
          |
          +------ 否 ------> 再次调用模型
          |
          +------ 是 ------> 不再绑定工具
                             最终归纳已有结果
                             -> 结束
~~~

关键是循环中的 messages 会不断增加：

~~~text
第一次模型调用：
[SystemMessage, HumanMessage]

第一次工具执行后：
[SystemMessage, HumanMessage, AIMessage(tool_calls), ToolMessage]

第二次模型调用时：
模型会同时看到用户问题、上一次工具请求和工具结果。

第二次工具执行后：
[SystemMessage, HumanMessage,
 AIMessage(tool_calls), ToolMessage,
 AIMessage(tool_calls), ToolMessage]

后续轮次继续沿用完整历史。
~~~

如果不把之前的 AIMessage 和 ToolMessage 放回上下文，模型就不知道之前请求了什么工具、工具返回了什么结果。

## 6. 本节代码设计

新增文件：

- **projects/database-agent/app/lesson09.py**：Agent 循环、最大工具调用轮次、最终归纳和 CLI。
- **projects/database-agent/tests/test_lesson09.py**：覆盖多轮调用、多个工具、直接回答、最大轮次、未知工具和非法配置。
- **courses/week-03/S3-03-langchain-agent-loop.md**：本节讲义。

### 6.1 为什么没有直接使用 create_agent()？

当前项目依赖是 langchain-core 和 langchain-openai。本节先用 LangChain Core 的 bind_tools()、invoke()、AIMessage 和 ToolMessage 显式实现循环，而不是直接调用更高层的 create_agent()。

这样做是为了让你看清 Agent 内部究竟做了什么：

- 哪一步让模型知道可用工具。
- 哪一步由模型决定是否调用工具。
- 哪一步由 Python 真正执行工具。
- 哪一步把结果放回消息历史。
- 哪一步判断继续还是结束。

本节实现的是一个基于 LangChain Core 的最小 Agent 执行循环，不是重新实现模型或工具协议。后续学习 LangGraph 时，再把这种循环转换成显式的 State、Node、Edge 和条件路由。

### 6.2 最大工具调用轮次如何定义？

本节的 max_tool_iterations 限制的是“模型请求工具并由应用执行”的轮数，不是单个工具函数的数量。

例如：

- 一次 AIMessage 请求两个工具：算一轮。
- 下一次 AIMessage 又请求一个工具：再算一轮。
- 模型直接返回自然语言答案：结束，不再执行工具。
- 达到最大轮次：不再向模型绑定工具，只允许进行一次最终归纳。

达到上限后的最终归纳调用不会绑定工具，因此不能继续产生新的工具执行。这样既能让用户获得已有结果，也能阻止 Agent 无限循环。

## 7. 关键代码解析

### 7.1 绑定工具，不代表执行工具

~~~python
model_with_tools = model.bind_tools(list(selected_tools))
~~~

这一步仍然只是把工具定义提供给模型。模型可以选择工具，也可以直接回答。

### 7.2 循环调用模型

~~~python
for decision_index in range(1, max_tool_iterations + 1):
    ai_message = model_with_tools.invoke(messages)

    if not ai_message.tool_calls:
        # 没有工具请求，说明模型决定结束。
        return result

    tool_messages = execute_tool_calls(ai_message, tool_registry)
    messages.extend(tool_messages)
~~~

每次调用模型后，都要判断 AIMessage 是否包含 tool_calls：

- 有：应用程序执行工具，追加 ToolMessage，然后进入下一轮。
- 没有：模型已经给出最终回答，Agent 结束。

### 7.3 多个工具调用如何处理？

一个 AIMessage 可以同时包含多个工具调用。execute_tool_calls() 会逐个检查工具名称、参数和工具对象，并为每个请求生成 ToolMessage。

每个 ToolMessage 都通过 tool_call_id 对应原来的工具请求。多个工具调用属于同一个 Tool Round。

### 7.4 为什么需要最大轮次？

模型可能反复请求工具，例如：

- 工具结果一直不能满足模型。
- 模型重复请求同一个工具。
- 工具返回错误后，模型不断尝试。
- Prompt 或工具描述不清楚，模型无法判断任务已经完成。

没有上限就可能持续产生模型请求、Token 费用和工具执行成本。

最大轮次是应用程序的硬边界，不应只依赖 System Prompt 告诉模型“不要无限调用”。

### 7.5 达到上限后为什么还会调用一次模型？

达到最大工具调用轮次后，代码会用未绑定工具的原始模型做一次 Final Synthesis。

这次调用只能根据现有消息归纳结果，不能再执行工具。它不计入工具调用轮次，但会产生一次额外模型请求。

如果这个未绑定工具的模型仍然返回 tool_calls，程序会拒绝执行，并返回“没有最终回答”的状态。

## 8. 文件结构与依赖

~~~text
projects/database-agent/
├── app/
│   ├── lesson06.py
│   ├── lesson08.py
│   └── lesson09.py
└── tests/
    ├── test_lesson08.py
    └── test_lesson09.py

courses/week-03/
├── S3-01-function-calling.md
├── S3-02-tool-definition-schema-results.md
└── S3-03-langchain-agent-loop.md
~~~

本节复用项目现有依赖和 .env，不需要新增依赖，也不需要重新配置 API Key。

## 9. 运行步骤

在 projects/database-agent 目录执行。

### 9.1 查看工具参数 Schema（不调用模型）

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 schema
~~~

### 9.2 离线执行工具（不调用模型）

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 lookup "订单数"
.\.venv\Scripts\python.exe -m app.lesson09 search "销售"
~~~

### 9.3 运行 Agent

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 ask "先解释订单数的定义，再搜索销售相关指标，并总结两者的区别。"
~~~

设置最大工具调用轮次：

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 ask "查询订单数并搜索销售指标" --max-iterations 3
~~~

ask 会读取原有 .env 并调用真实模型，产生 Token 用量。模型实际选择几个工具、是否需要多轮调用，由模型根据问题和工具 Schema 决定。

## 10. 离线测试

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson09.py
~~~

测试使用 FakeModel，不访问真实模型服务，不需要 API Key，也不会产生 Token 费用。

覆盖范围：

- 多轮工具调用以及完整消息历史。
- 一轮中同时调用多个工具。
- 模型不需要工具时直接回答。
- 达到最大工具调用轮次后停止，并使用未绑定工具的模型归纳。
- 最终归纳意外返回 tool_calls 时拒绝执行。
- 未注册工具返回受控错误，模型仍可继续处理。
- 最大轮次为 0、负数、布尔值或非整数时拒绝执行。
- 空问题、空工具列表和非 AIMessage 模型响应。

## 11. 本节边界与常见误区

1. Agent 不等于“调用一次 LLM”。它包含模型判断、工具执行、消息更新和循环控制。
2. Agent 也不等于“无限循环”。最大工具调用轮次必须由应用程序限制。
3. bind_tools() 只提供工具定义，不会执行 Python 函数。
4. AIMessage.tool_calls 是模型提出的请求，ToolMessage 是应用执行后的结果。
5. 多个 tool_calls 可以出现在同一个 AIMessage 中，它们属于同一轮。
6. 工具执行失败后，错误 ToolMessage 可以交给模型决定如何解释或继续；但不能让模型无限重试。
7. 本节是显式的 LangChain Core Agent Loop，不是 LangGraph 工作流；后续 LangGraph 会学习如何显式管理状态和路由。
8. 本节工具仍然只读取内置指标目录，不连接真实数据库，也不执行 SQL。

### 补充：手写循环与高级 Agent 封装的边界

本课保留手写循环，以理解 messages、工具调用和终止条件。LangChain 的高级 Agent 封装（如 create_agent）可以组织类似的循环，减少通用编排代码，但不能代替业务工具授权、失败处理、任务边界或评测。综合项目可根据实际需要选用，不增加本节实现。

max_tool_iterations 限制的是调用轮数，不是工具总次数：模型一轮可以请求多个工具，达到轮数上限后还可能多一次不带工具的总结模型调用。真实应用按风险和成本另设总调用次数、任务时限或 Token 预算；入门示例不同时加入所有限制。

## 12. Summary（本节总结）

- S3-01 讲清单轮 Tool Calling 的执行机制。
- S3-02 讲清工具定义、参数 Schema、注册表和结果返回。
- S3-03 将单轮闭环放进循环，使模型可以根据工具结果继续选择下一步。
- 每轮模型调用都读取完整消息历史。
- 没有 tool_calls 表示模型决定结束。
- 一个 AIMessage 可以请求多个工具；它们算同一轮。
- 最大工具调用轮次是防止无限循环、成本失控和重复执行的硬边界。
- 达到上限后，只进行一次不带工具的最终归纳，不再执行新工具。

## 13. 面试题与参考答案

### Q1：单轮 Tool Calling 和 Agent Loop 有什么区别？

参考答案：单轮 Tool Calling 只执行一次模型请求工具、应用执行、结果回传和模型回答。Agent Loop 会把工具结果重新放入上下文，再次调用模型，直到模型不再请求工具或达到最大轮次。

### Q2：为什么每轮都要把 AIMessage 和 ToolMessage 追加到消息历史？

参考答案：AIMessage 记录模型请求了什么工具，ToolMessage 记录应用实际执行的结果。下一轮模型需要同时看到请求和结果，才能判断是否继续、是否换工具或是否已经完成任务。

### Q3：一个 AIMessage 包含三个 tool_calls，算三轮迭代吗？

参考答案：不算。它们属于同一次模型决策和同一个工具调用轮次。应用可以在这一轮中逐个执行三个工具，并将三个 ToolMessage 一起回传。

### Q4：为什么不能只通过 Prompt 限制 Agent 的循环次数？

参考答案：Prompt 是给模型的行为指导，不是应用程序的硬约束。模型可能忽略指令或反复请求工具。最大轮次必须由 Python 循环或工作流运行时强制限制。

### Q5：达到最大轮次后，为什么还可以再调用一次模型？

参考答案：本节允许一次不绑定工具的最终归纳调用，让模型基于已有结果回答用户。它不能继续执行工具，因此不会扩大工具调用轮次。代价是额外一次模型请求；生产系统还应结合总 Deadline、Token 预算和成本上限。

## 14. 动手练习与验收标准

- 能画出 Agent Loop 的完整执行流程。
- 能解释每轮 messages 如何变化。
- 能区分工具调用轮次、单个 tool_call 数量和最终归纳调用。
- 能指出最大轮次在哪一层强制执行。
- 能解释为什么最终归纳时不再绑定工具。
- 能运行本节 CLI 和离线测试，并说明模型直接回答、调用一个工具、多轮调用和达到上限四种情况。

完成本节后，第三周 Tool Calling + LangChain Agent 的代码主线就完成了。下一周进入 Database Agent：读取真实数据库 Schema，并在只读权限下逐步实现自然语言查询。
