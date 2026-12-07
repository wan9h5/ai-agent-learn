# S4-02 第十一课：自然语言转 SQL 与结果处理

## 本节目标

在第十课读取数据库 Schema 的基础上，让 Database Agent 能够：

1. 理解用户的自然语言查询需求。
2. 先读取真实数据库结构，再生成 SQL。
3. 调用后端 SQL 工具执行查询。
4. 将列名、记录、行数和截断状态整理为结构化结果。
5. 根据真实查询结果生成中文回答。

本节不是让 LLM 直接连接数据库。LLM 负责提出 SQL，应用后端负责校验、执行并返回结果。

## 术语

| 英文术语 | 中文含义 |
|---|---|
| Text-to-SQL / NL2SQL | 自然语言转 SQL |
| SQL Generation | SQL 生成 |
| Query Execution | 查询执行 |
| Query Result | 查询结果 |
| Result Serialization | 结果序列化 |
| Read-only Connection | 只读连接 |
| SQLite Authorizer | SQLite 操作授权回调 |
| Row Limit | 返回行数上限 |

## 原理与执行链路

~~~text
用户：统计每个客户的订单数量和消费总额
                    |
                    v
             Agent / LLM
                    |
                    | Tool Call: get_database_schema
                    v
           后端读取真实 Schema
                    |
                    | ToolMessage: 表、字段、外键
                    v
             Agent / LLM
                    |
                    | 根据 Schema 生成 SQL
                    | Tool Call: execute_readonly_sql
                    v
            后端 SQL 工具
                    |
                    | 只读连接 + SQL 执行
                    v
              SQLite 数据库
                    |
                    | columns / rows / row_count
                    v
                ToolMessage
                    |
                    v
             Agent / LLM
                    |
                    v
             中文自然语言回答
~~~

关键点：

- 模型并不知道真实数据库结构，所以先调用 get_database_schema。
- Schema 通过 ToolMessage 返回模型，模型据此生成 SQL。
- SQL 通过 execute_readonly_sql 工具再次交给后端；模型本身没有数据库连接。
- 后端返回 JSON 结果，模型再将结果解释给用户。
- SQL 执行失败时，错误也会作为工具结果回传，Agent 可以据此修正查询。

## 代码结构

新增：

- app/lesson11.py：示例数据库初始化、只读 SQL 执行、两个数据库工具、Agent 入口和 CLI。
- tests/test_lesson11.py：查询结果、空结果、行数限制、非法 SQL、只读授权、Schema 前置条件及 Agent 调用链测试。

### 两个工具

| 工具 | 职责 | 是否读取业务记录 |
|---|---|---|
| get_database_schema | 获取表、列、类型和外键 | 否 |
| execute_readonly_sql | 执行模型生成的只读 SQL | 是 |

build_database_tools(db_path) 通过闭包绑定数据库路径，模型的工具参数里没有 db_path。同一个闭包还保存 schema_loaded 状态，要求先读取 Schema，后执行 SQL。

这与第十课的闭包设计一脉相承：资源路径由后端固定，不交给模型决定。

### 查询结果结构

SQL 工具返回类似下面的 JSON：

~~~json
{
  "ok": true,
  "sql": "SELECT name, COUNT(*) AS order_count FROM customers ...",
  "columns": ["name", "order_count"],
  "rows": [
    {"name": "Alice", "order_count": 2},
    {"name": "Bob", "order_count": 2}
  ],
  "row_count": 2,
  "truncated": false,
  "max_rows": 100
}
~~~

- columns：结果列名。
- rows：按列名组织的记录。
- row_count：本次实际返回的记录数。
- truncated：是否因为行数上限而截断。
- max_rows：本次查询允许返回的最大记录数。

如果没有匹配记录，columns 仍会保留，rows 是空数组，row_count 为 0。

## 本节的只读边界

虽然第十二课会专门学习 SQL 安全策略，但本节不能把模型生成的 SQL 当成可信输入直接执行。因此这里先建立最小只读边界：

1. SQLite 使用 mode=ro 打开已有数据库，不会因路径不存在而自动创建数据库。
2. 只接受以 SELECT 或 WITH 开头的查询。
3. 通过 sqlite3.Connection.set_authorizer() 只允许读取相关操作，拒绝写操作、PRAGMA、ATTACH 等其他操作。
4. Connection.execute() 只执行一条 SQL 语句。
5. 默认最多返回 100 行，避免把过大的结果直接塞进上下文。

这些是教学示例的基础保护，不代表完整生产级 SQL 安全方案。下一节会进一步学习 SQL 白名单/限制、查询超时、权限隔离和人工确认。

## 运行

在 projects/database-agent 目录下，继续使用现有虚拟环境和 .env，无需新增依赖。

~~~powershell
# 1. 初始化示例数据库及数据
python -m app.lesson11 init

# 2. 离线查看数据库结构
python -m app.lesson11 schema

# 3. 不调用模型，手动执行一条只读 SQL
python -m app.lesson11 sql "SELECT name, amount_cents FROM orders"

# 4. 调用 Agent：自然语言 -> Schema -> SQL -> 结果 -> 中文回答
python -m app.lesson11 ask "统计每个客户的订单数量和消费总额，金额按元展示。"

# 5. 离线测试
python -m pytest tests/test_lesson11.py -q
~~~

init、schema、sql 不需要模型 API Key；只有 ask 会调用模型，沿用项目已有 .env 配置。

## Summary

- 第十课让 Agent 知道数据库里有什么表和字段。
- 第十一课让 Agent 根据 Schema 生成 SQL，并通过工具执行查询。
- SQL 是模型提出的请求，不是模型直接执行的操作。
- 后端把结果序列化成结构化数据，再通过 ToolMessage 交给模型。
- 模型最终回答必须以真实工具结果为依据。
- 数据库路径仍由闭包绑定，模型不能指定任意数据库文件。

## 面试题

### 1. Text-to-SQL 的基本流程是什么？

先读取数据库 Schema，再让模型根据用户问题和真实结构生成 SQL；后端执行查询并返回结构化结果，模型最后负责解释结果。

### 2. 为什么不能让 LLM 直接连接数据库？

模型输出不可信。数据库连接、权限、SQL 执行和结果范围必须由后端控制，否则模型可能访问不该访问的数据或执行危险操作。

### 3. 为什么 SQL 结果要先转换成 JSON？

JSON 可以稳定表达列名、记录、行数和错误信息，便于 ToolMessage 回传，也便于模型和其他程序继续处理。

### 4. 为什么要限制返回行数？

避免一次查询返回过多记录，造成内存、Token 和响应成本增加；同时让模型聚焦于可处理的数据范围。

### 5. mode=ro 和 SQLite Authorizer 分别解决什么问题？

mode=ro 在数据库连接层禁止写入；Authorizer 在 SQL 操作层进一步限制允许执行的动作。两者是不同层次的保护。

## 本节验收

能够读懂以下调用链即可：

main() -> run_database_agent() -> run_agent_loop() -> get_database_schema() -> execute_readonly_sql() -> execute_readonly_query() -> ToolMessage -> 模型最终回答。

下一节：S4-03 只读权限、SQL 限制、超时和人工确认。
