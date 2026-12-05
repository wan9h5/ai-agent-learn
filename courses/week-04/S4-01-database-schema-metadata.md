# S4-01 第十课：数据库 Schema 与元数据读取

## 目标
将第九课的 Agent 循环连接到真实 SQLite 测试数据库，仅获取结构，不读取业务数据，不执行模型生成的 SQL。

## 术语
Schema（数据库结构）、Metadata（元数据）、Introspection（内省）、Primary Key（主键）、Foreign Key（外键）。

## 原理
模型不知道实际表名和字段名。后端通过 sqlite_schema 和 pragma_table_info、pragma_foreign_key_list 获取元数据，序列化为 JSON，作为工具结果返回模型。SQLite 的类型为声明类型，nullable 表示 NOT NULL 声明的反面，并非所有主键的实际空值语义。

## 运行
在 projects/database-agent 下使用现有虚拟环境，无需新增依赖。
```powershell
python -m app.lesson10 init
python -m app.lesson10 schema
python -m app.lesson10 ask "订单表有哪些字段，如何关联客户表？"
python -m pytest tests/test_lesson10.py -q
```
前两条不需要模型 API Key；ask 沿用第六课配置。预期返回 customers、orders 两张表及关联。数据库不存在时只读连接失败而不是创建空库。

## 执行链路
init 创建测试库；read_schema 使用 mode=ro；build_schema_tool 通过闭包固定数据库路径；run_agent_loop 绑定工具、调用模型、执行工具、回传 ToolMessage、生成自然语言答案。

## 场景与限制
本节采用 Python 标准库 SQLite 便于离线教学，后续可换 MySQL INFORMATION_SCHEMA。仅暴露元数据工具，不提供 SQL 执行工具。生产仍需按用户授权过滤表和字段，限制元数据规模，隐藏敏感列。暂不包含视图、生成列、索引、数据库注释或 SQL 安全执行。

## Summary
真实数据库结构由后端读取，不由 LLM 编造。模型只看到工具定义和实际返回的元数据。

## 面试题
1. 为什么需要 Schema？避免生成不存在的表列，并了解关联。
2. Metadata 与业务数据区别？前者描述结构，后者是记录本身。
3. 为什么 mode=ro？在连接层禁止写入，并防止误建数据库。
4. 为什么路径不作为模型参数？资源范围由应用控制，不让模型选择任意文件。

## 练习与验收
新增 products 表后检查 schema 输出是否自动更新；测试缺失数据库、空库和正常元数据工具。下一节学习自然语言转 SQL。
