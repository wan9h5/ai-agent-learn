# S3-02：工具定义、参数 Schema 与结果返回

## 1. 学习目标

完成本节后，能够：

- 使用 LangChain 的 @tool 将普通 Python 函数封装为 Tool。
- 使用 Pydantic BaseModel 和 Field 显式定义工具参数 Schema。
- 区分 Python 类型注解、Pydantic 运行时校验和业务校验。
- 解释工具名称、描述、参数 Schema 和函数实现各自的作用。
- 定义多个工具并建立 Tool Registry。
- 执行工具、处理参数错误和运行异常，并将结果包装为 ToolMessage。
- 解释工具结果如何通过 tool_call_id 与模型请求对应。

本节只实现一轮工具调用，不实现持续 Agent 循环；循环、终止条件和最大迭代次数属于 S3-03。

## 2. 前置知识

- S2-02：Pydantic、Field、JSON Schema 和严格校验。
- S3-01：bind_tools、AIMessage.tool_calls、ToolMessage 和 tool_call_id。
- Python 函数、字典、异常处理和类型注解。

## 3. 核心术语

| English | 中文 | 含义 |
|---|---|---|
| Tool | 工具 | 应用程序允许模型请求使用的能力 |
| Tool Definition | 工具定义 | 工具名称、描述、参数规范和执行逻辑 |
| args_schema | 参数 Schema | 描述工具接受的输入结构 |
| Pydantic | 数据校验库 | 在运行时解析和校验参数 |
| Field | 字段定义 | 为参数增加描述和约束 |
| Tool Registry | 工具注册表 | 工具名称到工具对象的映射 |
| Tool Execution | 工具执行 | 应用程序调用 Python 工具函数 |
| Tool Result | 工具结果 | 工具执行后返回的数据 |
| ToolMessage | 工具消息 | 应用程序交还给模型的工具结果消息 |

## 4. 问题背景：工具不能只定义一个函数

数据库 Agent 需要不同能力：

- 查询一个指标的定义和计算口径。
- 根据关键词搜索可用指标。

这两项能力应该分别定义成工具。模型通过名称和描述判断何时使用哪个工具；应用程序则负责校验参数并真正执行函数。

本节仍使用项目内置指标目录，不连接真实数据库，不执行 SQL，也不返回真实订单数量。

## 5. 参数 Schema：模型提供什么，工具接受什么

### 5.1 显式定义 Pydantic Schema

本节在 app/lesson08.py 中定义：

~~~python
class MetricLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    metric: str = Field(
        min_length=1,
        description="要查询定义的指标名称，例如订单数、销售额；支持常见别名。",
    )
~~~

它描述工具需要一个名为 metric 的字符串参数，并拒绝额外字段。字段描述会进入工具的参数 Schema，帮助模型理解应该填写什么。

### 5.2 为什么函数形参又写一次类型？

~~~python
@tool(args_schema=MetricLookupInput)
def lookup_metric_definition(metric: str) -> str:
    ...
~~~

两处类型信息的职责不同：

- MetricLookupInput 是工具输入契约，并由 Pydantic 在运行时校验。
- metric: str 是 Python 函数的类型注解，主要用于开发工具、IDE 和静态类型检查。
- -> str 是函数预期返回类型的注解，本身不会自动进行运行时返回值校验。

Python 默认不会仅因为类型注解不匹配就拒绝执行。LangChain Tool 使用 args_schema 时，会在执行工具前解析和校验输入。

### 5.3 为什么显式定义 args_schema？

如果没有显式 args_schema，LangChain 通常可以从函数签名和类型注解自动推导参数 Schema。简单工具可以使用自动推导；当需要 Field 描述、严格类型、禁止额外字段或自定义校验时，显式 Pydantic Schema 更清晰、可控。

### 5.4 参数校验不等于业务校验

| 校验层次 | 示例 | 责任 |
|---|---|---|
| 类型校验 | metric 是否为字符串 | Pydantic |
| 结构校验 | 是否缺少 metric、是否出现额外字段 | Pydantic |
| 字段约束 | 是否为空字符串或纯空白 | Pydantic Validator |
| 业务校验 | 指标是否存在于指标目录 | 工具函数 |
| 权限校验 | 当前用户是否允许读取某项资源 | 应用服务层 |

合法字符串不代表指标一定存在；Schema 校验不能代替业务规则和权限控制。

## 6. 两个工具的职责

### 6.1 lookup_metric_definition

输入：metric。

输出：指标定义、计算口径和来源表。未知指标返回明确的业务错误对象，例如 unsupported_metric。

### 6.2 search_metric_catalog

输入：keyword。

输出：匹配的指标列表。没有匹配项时返回空列表，而不是抛出异常。

两个工具职责不同：一个查询具体指标，一个搜索目录。

## 7. 工具注册与执行

### 7.1 工具集合和注册表

~~~python
DEFAULT_TOOLS = (
    lookup_metric_definition,
    search_metric_catalog,
)

DEFAULT_TOOL_REGISTRY = {
    selected_tool.name: selected_tool
    for selected_tool in DEFAULT_TOOLS
}
~~~

- DEFAULT_TOOLS 用于 bind_tools，让模型知道有哪些工具可选。
- DEFAULT_TOOL_REGISTRY 用于应用程序根据工具名称找到真实工具对象。
- bind_tools 不执行函数；真正执行发生在 selected_tool.invoke(args)。

### 7.2 工具结果如何返回

应用程序执行工具后，将结果包装成 ToolMessage：

~~~python
ToolMessage(
    content=tool_result,
    tool_call_id=tool_call_id,
    name=tool_name,
)
~~~

tool_call_id 必须与 AIMessage.tool_calls 中对应调用的 id 匹配。模型可能一次请求多个工具，所以每个工具结果都需要单独关联。

### 7.3 本节的异常处理

| 情况 | 处理方式 |
|---|---|
| 工具名称不在注册表 | 返回 unknown_tool |
| 参数不是对象 | 返回 invalid_arguments |
| Pydantic Schema 校验失败 | 返回字段级 invalid_arguments |
| 指标不存在 | 工具正常返回 unsupported_metric 业务结果 |
| 工具执行抛出异常 | 返回 tool_execution_failed，不泄露内部异常详情 |

参数校验失败与工具运行失败不是一回事。前者说明输入不符合契约，后者说明工具执行过程发生故障。

## 8. 文件结构

~~~text
projects/database-agent/
├── app/
│   └── lesson08.py
└── tests/
    └── test_lesson08.py

courses/
└── week-03/
    └── S3-02-tool-definition-schema-results.md
~~~

本节复用项目已有的 LangChain、Pydantic、模型配置和 .env，不新增依赖，不需要新增 API Key。

## 9. 运行步骤

在 projects/database-agent 目录执行。

### 9.1 查看工具参数 JSON Schema（不调用模型）

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson08 schema
~~~

预期：输出两个工具的参数 JSON Schema，包括字段名称、类型、描述和必填字段。

### 9.2 直接执行单个工具（不调用模型）

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson08 lookup "订单数"
.\.venv\Scripts\python.exe -m app.lesson08 search "订单"
~~~

预期：分别返回指标定义和匹配的指标列表。

### 9.3 通过真实模型选择工具

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson08 ask "订单数的定义和计算口径是什么？"
~~~

此命令使用项目现有 .env 中的模型配置，会产生真实模型请求和 Token 用量。模型可能选择工具，也可能直接回答；是否调用工具由模型根据问题和工具 Schema 判断。

## 10. 离线测试

在 projects/database-agent 目录执行：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson08.py
~~~

测试使用 FakeModel，不访问真实模型服务，不需要 API Key，也不产生 Token 费用。

覆盖范围：

- 两个工具是否绑定显式 Pydantic Schema。
- JSON Schema 的字段类型、描述和必填约束。
- 指标定义、别名、未知指标和关键词搜索。
- 缺失参数、错误类型、空白参数和额外字段。
- 多个工具调用与 tool_call_id 对应关系。
- 非法参数、未知工具和工具执行异常。
- 工具结果回传模型，以及无需工具时直接回答。

## 11. 常见误区

1. Python 的 str 类型注解不等于运行时校验。
2. args_schema 描述输入，不描述工具的业务返回结果。
3. 参数格式正确不代表业务对象一定存在。
4. bind_tools 只把工具定义提供给模型，不会替应用执行工具。
5. ToolMessage 由应用程序/工具执行框架在工具执行后创建，不是模型生成的最终答案。
6. ToolMessage 先进入消息上下文，模型再次处理后才可能形成自然语言回答。
7. 本节只有一轮工具调用；不要把它和 S3-03 的 Agent 循环混为一谈。

### 工程边界补充（第 8 课）

Schema 是输入数据契约，不是鉴权、业务正确性或工具执行成功的保证。工具返回 JSON 是便于程序处理的内部协议，最终用户通常应收到自然语言、表格或任务状态，不必直接阅读原始 ToolMessage。只把授权后的工具注册给模型，并在真正执行时再次检查权限；读取工具和会修改数据的工具应区别对待，后者在第 21 课演示审核。

## 12. Summary（本节总结）

- @tool 将普通 Python 函数封装成 LangChain Tool。
- args_schema 可以显式绑定 Pydantic 模型；简单场景也可以由函数签名自动推导。
- Pydantic 负责输入结构和类型校验，工具函数负责业务逻辑。
- 工具名称和描述帮助模型选择工具，参数描述帮助模型构造输入。
- Tool Registry 让应用程序通过名称找到被授权的工具。
- 工具执行结果通过 ToolMessage 和 tool_call_id 回传模型。
- 参数错误、业务错误和执行异常需要分别处理。

## 13. 面试题与参考答案

### Q1：args_schema 和 Python 函数参数类型注解有什么区别？

参考答案：类型注解主要提供开发期类型信息，Python 默认不会强制运行时检查。args_schema 通过 Pydantic 定义工具输入契约，LangChain 执行工具前会据此校验参数。

### Q2：不写 args_schema，LangChain 是否还能知道参数类型？

参考答案：通常可以。LangChain 能根据函数签名、类型注解和 Docstring 自动推导工具 Schema。显式 Schema 适合需要字段描述、严格约束、禁止额外字段和自定义校验的情况。

### Q3：参数通过 Pydantic 校验，是否意味着工具一定能成功？

参考答案：不是。Pydantic 只能检查输入结构和类型。业务对象是否存在、用户是否有权限、外部服务是否可用，都需要业务代码进一步检查。

### Q4：为什么工具执行结果要包装成 ToolMessage？

参考答案：ToolMessage 将执行结果作为工具角色消息放入模型上下文，并通过 tool_call_id 与模型先前的工具调用请求关联，使模型能够读取结果并继续组织回答。

### Q5：如何区分参数错误、业务错误和工具执行错误？

参考答案：参数错误表示输入不符合 Schema；业务错误表示参数格式合法但业务对象不存在或不满足规则；工具执行错误表示函数执行期间发生异常。三者应使用不同错误码和处理策略。

## 14. 动手练习与验收标准

- 能指出两个工具各自的用途和参数 Schema。
- 能解释 args_schema 与函数类型注解为什么不是重复的运行时机制。
- 能区分 Pydantic 参数校验和业务校验。
- 能解释工具注册表、invoke 和 ToolMessage 的职责。
- 能运行 schema、lookup、search 三个离线命令。
- 能运行本节 pytest，并解释非法参数和工具异常的测试结果。

完成本节后进入 S3-03：使用 LangChain 构建 Agent 循环。
