# Database Agent 业务指标口径

本文档定义课程示例数据库中的基础业务指标。指标口径用于帮助 Agent 理解业务含义，不代表真实生产企业的统一标准。

## 订单数（Order Count）

定义：统计筛选范围内的订单数量。

计算口径：COUNT(DISTINCT orders.id)。

说明：示例数据库中每条 orders 记录代表一笔订单。使用 DISTINCT 可以明确统计对象是订单 ID，避免未来扩展到订单明细表后重复计数。

## 订单金额（Order Amount）

定义：统计筛选范围内订单金额的合计。

计算口径：SUM(orders.amount_cents)。

单位：数据库存储单位为分；如果结果以人民币元展示，应除以 100.0。

注意：不要把 amount_cents 直接标注为元。

## 客单价（Average Order Value）

定义：统计范围内平均每笔订单的金额。

计算口径：SUM(orders.amount_cents) / COUNT(DISTINCT orders.id)。

单位：如果希望以人民币元展示，整个结果需要除以 100.0。

注意：客单价的分母是订单数，不是客户数，也不是订单明细行数。

## 客户消费总额（Customer Spend）

定义：某个客户在筛选范围内的订单金额总和。

计算口径：按 orders.customer_id 分组，对 amount_cents 求和；需要关联 customers 表时，使用 orders.customer_id = customers.id。

单位：数据库结果以分表示；展示元时除以 100.0。

## 日期筛选

订单创建日期使用 orders.created_at，文本格式为 YYYY-MM-DD。

按日期范围统计时，应明确开始日期和结束日期，并确认结束日期是否包含在统计范围内。不要将创建日期描述为支付日期或发货日期。
