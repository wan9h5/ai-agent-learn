# Database Agent 示例数据库数据字典

本文件是课程 RAG 知识库的第一份样例文档，用于说明数据库结构和字段含义。

## customers：客户表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER | 客户唯一标识，主键 |
| name | TEXT | 客户姓名 |

每条 customers 记录代表一个客户。

## orders：订单表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER | 订单唯一标识，主键 |
| customer_id | INTEGER | 客户标识，关联 customers.id |
| amount_cents | INTEGER | 订单金额，单位为分 |
| created_at | TEXT | 订单创建日期，格式为 YYYY-MM-DD |

每条 orders 记录代表一笔订单。orders.customer_id 关联 customers.id。

## 字段口径

- amount_cents 存储整数分，不是元。
- 展示人民币元时，使用 amount_cents / 100.0。
- created_at 是订单创建日期，不等同于支付日期或发货日期。
- customers.id 和 orders.id 是不同业务实体各自的唯一标识。
- 查询客户订单时，应通过 orders.customer_id = customers.id 关联两张表。
