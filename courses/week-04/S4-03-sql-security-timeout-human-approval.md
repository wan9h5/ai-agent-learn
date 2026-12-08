# S4-03 第十二课：只读权限、SQL 限制、超时和人工确认

## 1. 学习目标

在第十一课已经能够完成自然语言转 SQL 的基础上，为 Database Agent 加上真正由后端执行的安全边界：

1. 使用只读连接（Read-only Connection）限制数据库写入。
2. 使用表白名单（Table Allowlist）控制模型能读取哪些业务表。
3. 使用 SQL 校验（SQL Validation）和 SQLite Authorizer 限制可执行语句。
4. 使用查询超时（Query Timeout）中断过于耗时的 SQL。
5. 使用人工确认（Human Approval）决定是否执行模型提出的查询。
6. 将安全工具接入已有 Agent Loop，而不是重新实现 Agent。

本节完成后，第四周 Database Agent 的三节课形成完整闭环：读取 Schema -> 生成 SQL -> 权限检查 -> 人工确认 -> 执行查询 -> 返回结果。

## 2. 核心术语

| English | 中文 | 说明 |
|---|---|---|
| Read-only Connection | 只读连接 | 在数据库连接层禁止写入 |
| Least Privilege | 最小权限 | 只授予完成任务所需的最小数据访问范围 |
| Table Allowlist | 表白名单 | 后端明确指定允许访问的表 |
| SQL Validation | SQL 校验 | 执行前检查 SQL 是否符合应用策略 |
| SQLite Authorizer | SQLite 授权回调 | 在数据库执行层决定某项操作是否允许 |
| Query Timeout | 查询超时 | 超过执行时限后中断查询 |
| Progress Handler | 进度回调 | SQLite 定期回调，用于检查执行截止时间 |
| Human Approval | 人工确认 | SQL 执行前由用户或审核者明确批准 |
| Fail Closed | 默认拒绝 | 缺少安全配置时拒绝执行，而不是默认放行 |

## 3. 为什么第十一课的只读保护还不够？

第十一课已经具备基础保护：

- SQLite 通过 mode=ro 打开数据库。
- SQL 只接受 SELECT 或 WITH 开头。
- SQLite Authorizer 拒绝写操作、PRAGMA、ATTACH 等操作。
- 单次最多返回 100 行。

但工程上还需要考虑其他问题：

1. 只读不等于可以读取所有表。用户可能只被授权查看订单，却不应该读取用户隐私表。
2. SELECT 也可能非常耗时。复杂 JOIN、递归查询或大规模聚合都可能消耗大量 CPU。
3. 模型生成的 SQL 不一定符合业务意图。即使 SQL 是只读的，也可能读取敏感数据或产生高成本查询。
4. Prompt 不是权限系统。即使 System Prompt 写着“只能查询订单表”，也不能把它当成真正的安全约束。

因此，本节把安全检查放在后端和数据库执行层。

## 4. 安全架构与执行流程

~~~text
用户提出自然语言问题
          |
          v
       Agent / LLM
          |
          | 1. get_database_schema
          v
  后端仅返回白名单内的 Schema
          |
          v
       Agent / LLM
          |
          | 2. 生成 SELECT / WITH SQL
          v
 execute_approved_readonly_sql
          |
          v
     SQL 形态校验
          |
          v
   人工确认回调（y / n）
       |           |
     拒绝          批准
       |           |
       v           v
 返回 human_rejected  只读连接 mode=ro
                   |
                   v
              SQLite Authorizer
                   |
                   v
               表白名单
                   |
                   v
             Progress Handler
                   |
                   v
              查询超时检查
                   |
                   v
            行数限制与 JSON 化
                   |
                   v
                ToolMessage
                   |
                   v
               Agent / LLM
                   |
                   v
                最终回答
~~~

关键原则：LLM 只负责提出查询请求；应用后端负责决定请求能否执行。数据库连接和权限配置不交给模型。

## 5. 本节代码

### 文件结构

新增：

- app/lesson12.py：安全 SQL 执行器、表白名单、超时控制、人工确认回调、两个数据库工具和 Agent 入口。
- tests/test_lesson12.py：覆盖权限、SQL 限制、超时、人工拒绝、人工批准和 Agent 完整调用链。

复用：

- app/lesson09.py：Agent Loop。
- app/lesson10.py：真实 Schema 读取。
- app/lesson11.py：示例数据库初始化和 SQL 参数 Schema。

不需要新增第三方依赖，继续使用项目已有虚拟环境和 .env。

### 5.1 只读连接与最小权限

数据库连接仍然使用 SQLite URI：

~~~python
database_uri = db_path.expanduser().resolve().as_uri() + "?mode=ro"
conn = sqlite3.connect(database_uri, uri=True, timeout=0.0)
~~~

mode=ro 是连接层保护：数据库文件以只读方式打开，模型无法通过该连接写入数据。

表白名单由后端配置：

~~~python
DEFAULT_ALLOWED_TABLES = frozenset({"customers", "orders"})
~~~

这里使用 frozenset（不可变集合），避免运行期间意外修改允许访问的表。

get_database_schema 也会过滤 Schema，只向模型公开白名单内的表。即使模型猜出了 secrets 这样的表名，执行层仍会拒绝访问。

### 5.2 SQL 校验与 SQLite Authorizer

SQL 入口首先只接受 SELECT 或 WITH：

~~~python
if re.match(r"^(SELECT|WITH)\\b", normalized, flags=re.IGNORECASE) is None:
    raise ValueError("只允许 SELECT 或 WITH 查询。")
~~~

这只是第一道校验，不是完整安全边界。真正执行时还会设置 SQLite Authorizer：

- SQLITE_SELECT：允许 SELECT 操作。
- SQLITE_READ：只允许读取 main 数据库中白名单内的表。
- SQLITE_FUNCTION：允许普通查询函数，拒绝 load_extension、readfile、writefile。
- SQLITE_RECURSIVE：允许只读递归 CTE，但仍受超时约束。
- 其他操作：默认 SQLITE_DENY。

因此，WITH ... DELETE 不能因为以 WITH 开头就绕过限制；写操作最终仍会被 Authorizer 拒绝。

另外，Connection.execute() 一次只执行一条 SQL。多个 SQL 语句会被拒绝。

### 5.3 查询超时

本节使用 Connection.set_progress_handler()：

~~~python
deadline = time.monotonic() + timeout_seconds

conn.set_progress_handler(
    lambda: int(time.monotonic() >= deadline),
    1000,
)
~~~

SQLite 每执行一定数量的虚拟机指令，就会调用一次回调函数。回调返回 1 时，SQLite 中断当前 SQL。

注意两个 timeout 不一样：

- sqlite3.connect(timeout=...)：主要控制等待数据库锁的时间。
- set_progress_handler(...)：用于限制 SQL 本身的执行时间。

本节将锁等待时间设为 0，并使用单独的执行截止时间控制查询。默认单条查询最多执行 3 秒，允许通过参数调整，但不超过 30 秒。

### 5.4 返回行数上限

查询使用 fetchmany(max_rows + 1)：

- 只保留前 max_rows 条记录。
- 多读取一条，用于判断是否发生截断。
- 返回 truncated 和 max_rows，明确告诉模型数据是否完整。

这和第十一课的结果结构一致，只增加执行耗时和超时配置。

### 5.5 人工确认

工具构建函数接收一个后端回调：

~~~python
def build_safe_database_tools(
    db_path,
    *,
    confirm_query=None,
    allowed_tables=DEFAULT_ALLOWED_TABLES,
):
    ...
~~~

模型工具参数只有 SQL 字符串。数据库路径、允许访问的表、行数上限和超时时间都由后端闭包绑定。

执行 SQL 前：

1. 先校验 SQL 形态。
2. 检查是否配置了人工确认回调。
3. 将 SQL 交给回调。
4. 只有回调明确返回 True 才执行。
5. 返回 False 时生成 human_rejected 工具结果，不连接数据库执行该 SQL。

如果没有配置回调，工具返回 confirmation_required，默认拒绝执行。这就是 Fail Closed。

本节 CLI 使用 confirm_sql_in_terminal() 展示 SQL，并要求用户输入 y。未来接入 Web UI 或 API 时，应由前端审批流程提供回调；需要跨请求暂停和恢复时，可以在第六周 LangGraph 的 State、Checkpoint 和 Interrupt 机制上继续实现。

## 6. 运行步骤

在 projects/database-agent 目录下执行，继续使用原来的虚拟环境和 .env。

~~~powershell
# 1. 初始化或补齐示例数据
python -m app.lesson12 init

# 2. 查看后端允许访问的 Schema
python -m app.lesson12 schema

# 3. 手动执行 SQL：终端会先展示 SQL，输入 y 才执行
python -m app.lesson12 sql "SELECT COUNT(*) AS order_count FROM orders"

# 4. 运行 Agent：自然语言 -> Schema -> SQL -> 人工确认 -> 查询 -> 中文回答
python -m app.lesson12 ask "统计每个客户的订单数量和消费总额，金额按元展示。"

# 5. 调整执行时限和行数上限
python -m app.lesson12 ask "查询订单明细" --timeout-seconds 2 --max-rows 50

# 6. 离线测试
python -m pytest tests/test_lesson12.py -q
~~~

init、schema 不调用模型；sql 只执行本地查询，也不需要 API Key；ask 需要使用项目已有 .env。

在 ask 模式中，模型提出 SQL 后，终端会显示 SQL。输入 y 才会执行；输入其他内容则拒绝。若用户拒绝，模型会收到 human_rejected 的 ToolMessage，并据此组织最终回答。

## 7. 关键执行链路

~~~text
main()
  |
  +-- build_chat_model()
  |
  +-- run_database_agent()
        |
        +-- build_safe_database_tools()
        |     |
        |     +-- get_database_schema()
        |     |     +-- read_schema()
        |     |     +-- filter allowed_tables
        |     |
        |     +-- execute_approved_readonly_sql(sql)
        |           +-- _normalize_sql()
        |           +-- confirm_query(sql)
        |           +-- execute_safe_readonly_query()
        |                 +-- SQLite mode=ro
        |                 +-- SQLite Authorizer
        |                 +-- Progress Handler
        |                 +-- fetchmany(max_rows + 1)
        |                 +-- JSON result
        |
        +-- run_agent_loop()
              +-- AIMessage: Tool Call
              +-- 后端工具执行
              +-- ToolMessage
              +-- AIMessage: 最终回答
~~~

这节没有重新实现 Agent Loop。我们仍然复用第九课的 run_agent_loop，只是把传入的工具换成带安全控制的数据库工具。

## 8. 测试与异常场景

test_lesson12.py 覆盖：

- 正常 SELECT、JOIN、聚合和结果序列化。
- 返回行数上限与截断标记。
- INSERT、UPDATE、DELETE、DDL、PRAGMA、ATTACH、DETACH 拒绝。
- WITH 中包含写操作时仍然拒绝。
- 访问白名单以外的表或 sqlite_schema 时拒绝。
- 危险 SQL 函数被拒绝。
- 多条 SQL 语句被拒绝。
- 数据库不存在时不自动创建。
- 复杂查询超过时限后被中断。
- 无 Schema、无人工确认、用户拒绝、用户批准等分支。
- Agent 从 Schema 工具到 SQL 工具再到最终回答的完整链路。

## 9. 项目实践与边界

当前是教学用 SQLite 实现。真实生产系统还应考虑：

1. 数据库账号本身只授予必要的 SELECT 权限，而不是只依赖应用层代码。
2. 按用户身份动态计算表、行和列权限。
3. 对敏感字段进行脱敏，不把不必要的个人数据交给模型。
4. 记录用户、SQL、审批人、执行耗时、结果行数和拒绝原因，形成审计日志。
5. 限制并发、连接池、结果字节数和查询计划成本。
6. 对高风险查询采用持久化审批状态，而不是让 HTTP 请求一直等待人工输入。

SQLite Authorizer 是数据库执行层的一道保护；生产环境仍要使用数据库自身的账号权限和网络隔离。不能把本节的示例当作完整的生产级 SQL 防火墙。

## 10. Summary

- 只读连接限制数据库写入。
- 表白名单限制模型可以访问的业务数据范围。
- SQL 前缀检查只是初步过滤，SQLite Authorizer 才是在执行层检查操作权限。
- Progress Handler 可以在查询超过截止时间后中断 SQL。
- 行数限制控制返回规模，但不等于限制查询本身的计算成本。
- 人工确认由后端回调执行；没有回调时默认拒绝。
- Prompt 负责引导模型，后端和数据库权限才是真正的安全边界。
- 第十至十二课已经组成一个具备 Schema 读取、自然语言转 SQL、结果处理和基础安全控制的 Database Agent。

## 11. 面试题与参考答案

### 1. 为什么只使用 Prompt 告诉模型“只能查询订单表”是不够的？

Prompt 是模型的行为引导，不是强制权限。模型可能误解要求，也可能受到 Prompt Injection 影响。必须在后端校验 SQL，并在数据库执行层使用权限控制。

### 2. mode=ro 和 SQLite Authorizer 有什么区别？

mode=ro 在连接层禁止数据库写入；Authorizer 在 SQL 操作层判断具体动作是否允许，并进一步限制读取哪些表。两者解决不同层次的问题。

### 3. 为什么 SELECT 也需要超时和权限控制？

SELECT 可能读取敏感数据，也可能因为笛卡尔积、递归查询或复杂聚合消耗大量资源。只读不代表无风险。

### 4. set_progress_handler() 如何实现查询超时？

SQLite 执行 SQL 时会定期调用进度回调。回调检查单调时钟是否超过 deadline，超过后返回非零值，SQLite 中断当前查询。

### 5. 人工确认为什么应该放在工具执行前，而不是让模型自己判断？

模型可以提出查询，但不应该自己批准自己的请求。审批必须由应用程序中的用户或授权审核者完成；审批通过后，后端才允许执行。

## 12. 本周验收

能够讲清楚以下链路即可：

用户问题 -> Agent 读取 Schema -> LLM 生成 SQL -> 后端 SQL 校验 -> 人工确认 -> 只读连接与 Authorizer -> 超时和行数限制 -> ToolMessage -> 最终回答。

第四周 Database Agent 完成。下一周进入第五周 RAG：文档解析、切分、Embedding、向量检索、重排序和来源引用。
