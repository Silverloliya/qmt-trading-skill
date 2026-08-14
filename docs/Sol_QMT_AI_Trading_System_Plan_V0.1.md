# Sol + QMT AI 自动交易系统方案

> 版本：V0.1  
> 日期：2026-08-14  
> 目标：基于 MiniQMT / XtQuant 与 `qmt-trading-skill`，构建一套由 GPT-5.6 Sol 参与决策、具备独立风控、交易执行、持久化账本与 Web GUI 的个人 AI 交易系统。  
> 当前阶段：**先做模拟盘与人工确认，不直接进入无人值守实盘。**

---

## 1. 项目背景

我们的初始想法是：

> 在本地部署一个可以连接券商账户的交易平台，让 Sol 帮助盯盘、分析、决策，最终实现半自动乃至自动交易。

经过讨论后，方案收敛为：

- 不走网页爬虫、OCR、模拟鼠标点击同花顺这类脆弱链路；
- 优先使用 **MiniQMT / XtQuant / 券商官方量化接口**；
- 参考并复用 GitHub 项目 `atorber/qmt-trading-skill`；
- 不让 Sol 直接拥有券商下单权限；
- Sol 负责“判断与提出交易建议”；
- 独立 Risk Engine 负责硬风控；
- Execution Engine 负责真实订单生命周期；
- Database / Ledger 负责记录所有决策、订单、成交和结果；
- Web GUI 作为统一主驾驶舱；
- QMT / 券商客户端保留为最终人工接管入口。

核心思想：

> **Sol 是策略/研究员，不是券商驱动。**

---

# 2. 项目目标

## 2.1 第一阶段目标

先实现一套可长期运行的 **AI 辅助交易平台**：

1. 获取真实账户资金、持仓、订单和成交；
2. 获取实时/历史行情；
3. 自动计算常用行情指标；
4. 自动检测市场异动；
5. 触发 Sol 对标的和市场进行分析；
6. Sol 输出结构化交易提案；
7. Risk Engine 对提案做独立硬风控；
8. 人工确认后由 Execution Engine 下单；
9. 持久化记录完整过程；
10. Web GUI 展示账户、盈亏、行情、Sol 观点、风控和订单状态。

第一阶段明确不追求：

- 高频交易；
- 毫秒级策略；
- 复杂量化因子库；
- 完全无人值守；
- 直接让 LLM 操作账户；
- 预测“明天哪只股票必涨”。

## 2.2 中期目标

当模拟盘和小规模验证稳定后，逐步增加：

- 自动执行低风险策略；
- 更丰富的 Market Event；
- 行业/板块分析；
- 财报与公告分析；
- 多策略并存；
- 组合管理；
- 策略回测；
- Sol 交易能力量化评估；
- 自动复盘与日报。

## 2.3 最终目标

最终形成：

> **Market Engine + Sol Agent + Risk Engine + Execution Engine + Broker Bridge + Ledger + Web GUI**

组成的完整 AI Trading System。

---

# 3. 总体架构

```mermaid
flowchart TD
    EX[交易所 / 市场] --> BROKER[券商]
    BROKER --> QMT[MiniQMT / XtQuant]

    QMT --> BRIDGE[QMT Bridge]

    BRIDGE --> MARKET[Market Engine]
    BRIDGE --> PORT[Portfolio / Account Service]
    BRIDGE --> EXEC[Execution Engine]

    MARKET --> EVENT[Event Engine]
    EVENT --> SOL[GPT-5.6 Sol Agent]

    PORT --> SOL
    MARKET --> SOL
    SOL --> PROPOSAL[Trade Proposal]

    PROPOSAL --> RISK[Risk Engine]
    RISK -->|PASS| EXEC
    RISK -->|REJECT| DB[(Database / Ledger)]

    EXEC --> BRIDGE

    MARKET --> DB
    PORT --> DB
    SOL --> DB
    RISK --> DB
    EXEC --> DB

    DB --> GUI[Web GUI]
    MARKET --> GUI
    PORT --> GUI
```

---

# 4. 券商 / MiniQMT / XtQuant

这一层是系统与真实证券账户之间的入口。

主要负责：

- 查询资金；
- 查询持仓；
- 查询委托；
- 查询成交；
- 获取行情；
- 下单；
- 撤单；
- 接收交易回调。

可以理解为：

> **证券账户的程序控制接口。**

### 为什么不用同花顺 GUI 自动化

GUI 自动化容易受到：

- 窗口焦点变化；
- 弹窗；
- 控件变化；
- 客户端升级；
- 网络卡顿；
- 重复点击；
- 无法可靠确认订单真实状态；

等因素影响。

因此接口优先级：

> **MiniQMT / 官方 API > 正规量化接口 > GUI 自动化 > 爬虫/OCR**

---

# 5. `qmt-trading-skill` 的定位

不把 `qmt-trading-skill` 原样当完整交易系统使用。

更适合作为：

> **QMT Broker Adapter / Broker Bridge 基础设施。**

主要复用：

- QMT 连接；
- XtQuant 封装；
- 查询账户；
- 查询持仓；
- 查询成交；
- 下单/撤单；
- 行情接口；
- WebSocket；
- FastAPI Server；
- 部分 Dashboard；
- 部分 Agent Skill。

重点增强或重构：

- Risk Engine；
- Execution Engine；
- Order State Machine；
- 幂等与重复下单保护；
- Reconciliation；
- Database / Ledger；
- Market Event Engine；
- Sol Agent；
- Web GUI 首页与交易监控页面。

---

# 6. Market Engine

Market Engine 的职责不是“交易”，而是：

> **持续观察市场，把海量行情压缩成有意义的信息。**

输入：

- Tick；
- K 线；
- 买卖盘口；
- 成交量；
- 涨跌幅；
- 板块行情；
- 指数行情。

输出：

- 技术指标；
- 行情状态；
- 异动事件；
- 给 Sol 的结构化市场上下文。

## 6.1 为什么不能让 Sol 每秒看行情

例如：

```text
10:00:01  10.01
10:00:02  10.02
10:00:03  10.01
10:00:04  10.03
```

这种数据数量巨大，大多数没有分析价值，Python/C++ 更适合处理。

因此采用：

```mermaid
flowchart LR
    TICK[实时 Tick] --> ME[Market Engine]
    ME --> CALC[指标/统计]
    CALC --> DETECT[异动检测]
    DETECT -->|有意义事件| SOL[Sol Agent]
```

例如压缩成：

```text
股票 A：
5分钟涨幅 +2.2%
成交量为20日均量 3.4 倍
突破60日高点
所属板块同步走强
```

这种信息才发送给 Sol。

---

# 7. Event Engine

Event Engine 可以理解成 Market Engine 上面的“触发器”。

它负责：

> **什么时候值得叫 Sol 过来分析。**

第一版可支持：

### 价格事件
- 突破近期高点；
- 跌破关键位置；
- 短周期异常上涨/下跌；
- 涨停/跌停接近。

### 成交量事件
- 放量；
- 缩量；
- 成交量突然异常。

### 组合事件
- 持仓个股快速下跌；
- 单票亏损达到阈值；
- 行业集中风险异常。

### 市场事件
- 指数大幅波动；
- 某板块突然转强；
- 市场风险明显升高。

未来再加入：

- 公告；
- 财报；
- 新闻；
- 政策；
- 舆情。

---

# 8. Sol Agent

Sol Agent 是整个系统中的：

> **研究员 + 策略决策模块。**

Sol 不直接生成真实券商订单，而输出：

> `TradeProposal`

例如：

```json
{
  "symbol": "002XXX.SZ",
  "action": "BUY",
  "target_position": 0.05,
  "confidence": 0.74,
  "reason": [
    "板块共振",
    "放量突破",
    "基本面催化"
  ],
  "invalid_conditions": [
    "跌回突破位以下",
    "行业强度明显下降"
  ]
}
```

## 8.1 Sol 需要看的信息

- 当前行情；
- 技术指标；
- 行业表现；
- 当前持仓；
- 可用资金；
- 历史交易；
- 最新公告；
- 新闻；
- 基本面；
- 风险状态。

## 8.2 Sol 明确不能做的事

第一版中，Sol 不允许：

- 直接调用 QMT 下单；
- 获取 Broker Write Key；
- 绕过 Risk Engine；
- 自己修改风控阈值；
- 自己决定忽略 Risk Reject；
- 直接发起转账类操作。

---

# 9. Trade Proposal

这是整个架构的重要抽象。

Sol 输出的不是：

```text
BUY 500 股
```

而是：

```text
我建议：
BUY
目标仓位 5%
置信度 0.74
原因 xxx
失效条件 xxx
```

之后由系统根据：

- 总资产；
- 当前持仓；
- 市价；
- A 股交易单位；
- 风控；

计算真实订单。

核心价值：

> **把“策略决策”和“订单执行”解耦。**

---

# 10. Risk Engine

Risk Engine 是整个系统最重要的安全层之一。

它不判断股票“好不好”，只判断：

> **即使 Sol 想做，这件事允不允许做。**

## 10.1 第一版硬风控

### 仓位限制
- 单票最大仓位；
- 行业最大仓位；
- 总仓位上限。

### 金额限制
- 单笔最大金额；
- 单日最大买入金额。

### 亏损限制
- 单日最大亏损；
- 最大回撤；
- 单票最大亏损。

### 交易行为限制
- 禁止重复订单；
- 禁止非交易时间下单；
- 禁止 stale quote；
- 禁止明显异常价格；
- 禁止无效股票代码；
- 禁止超出可卖数量；
- 禁止超出可用资金。

### Kill Switch

任何时候用户可以：

```text
停止所有新开仓
停止所有自动交易
只允许撤单
```

## 10.2 为什么 Sol 不能自己做风控

因为：

> **决策者不能同时是最终风险裁决者。**

例如：

```text
Sol：
这次机会极好，我要 50% 仓位。

Risk：
单票上限 10%，拒绝。
```

Risk Engine 必须是确定性代码。

---

# 11. Execution Engine

Risk Engine 通过以后，才进入 Execution Engine。

它负责：

> **把“允许买”真正变成可靠的券商订单。**

职责包括：

- 计算订单数量；
- 限价/市价策略；
- 拆单；
- 下单；
- 撤单；
- 等待成交；
- 部分成交处理；
- 超时处理；
- 订单状态恢复；
- 避免重复下单。

---

# 12. Order State Machine

订单不能只分：

```text
成功 / 失败
```

需要完整生命周期：

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> SUBMITTING
    SUBMITTING --> ACKNOWLEDGED
    SUBMITTING --> UNKNOWN
    ACKNOWLEDGED --> PARTIAL_FILLED
    ACKNOWLEDGED --> FILLED
    ACKNOWLEDGED --> CANCEL_PENDING
    PARTIAL_FILLED --> FILLED
    PARTIAL_FILLED --> CANCEL_PENDING
    CANCEL_PENDING --> CANCELLED
    UNKNOWN --> RECONCILING
    RECONCILING --> ACKNOWLEDGED
    RECONCILING --> FILLED
    RECONCILING --> CANCELLED
```

特别重要：

> **HTTP 超时不代表下单失败。**

如果：

```text
程序发送买入
↓
网络断了
↓
没收到返回
```

此时不能直接重发，必须先向券商查询刚才订单是否成功。

---

# 13. Idempotency

每一个交易请求必须有唯一：

```text
client_order_id
```

例如：

```text
sol-20260814-103501-00023
```

这样即使上层重复请求，也不会重复下同一张订单。

这是防止：

```text
本来想买500股
网络异常
程序重试
最终买成1000股
```

的关键机制。

---

# 14. Reconciliation

Reconciliation 可以理解成：

> **拿我们系统的账和券商的真实账进行对账。**

触发场景：

- 程序启动；
- QMT 重连；
- 网络恢复；
- 异常退出恢复；
- 定期检查。

核对：

- 资金；
- 持仓；
- 未完成订单；
- 当日成交；
- 本地 Ledger。

只有确认一致后，系统才能进入：

```text
READY
```

否则保持：

```text
SAFE / READ_ONLY
```

禁止新开仓。

---

# 15. Database / Ledger

数据库不替代券商。

券商仍然是：

> **账户事实源。**

数据库负责保存我们自己的完整历史。

## 15.1 第一版建议存储

### Market Snapshot
记录 Sol 决策时看到的行情。

### AI Decision
```text
时间
股票
action
confidence
reason
invalid_conditions
```

### Risk Decision
```text
PASS / REJECT
触发了哪些规则
```

### Order
```text
client_order_id
broker_order_id
股票
数量
价格
状态
```

### Trade
```text
实际成交价
实际成交量
成交时间
```

### Daily PnL
```text
每日资产
每日利润
每日收益率
```

## 15.2 第一版数据库建议

第一阶段：

> **SQLite**

原因：

- 单机；
- 简单；
- 开发快；
- 足够做模拟盘。

后续复杂后再迁移：

> PostgreSQL

---

# 16. Web GUI

GUI 是：

> **统一 Visualization + Control Panel。**

它不是 Market Engine，也不是 Broker。

## 16.1 Dashboard

建议展示：

```text
总资产
今日盈亏
今日收益率
累计收益
当前仓位
可用现金
净值曲线
```

## 16.2 Positions

展示：

```text
股票
持股数量
成本
当前价格
持仓市值
浮动盈亏
今日盈亏
仓位占比
Sol 当前观点
```

## 16.3 Sol Decisions

展示：

```text
最近触发的 Market Event
Sol 分析摘要
Trade Proposal
Confidence
判断理由
失效条件
```

## 16.4 Risk

展示：

```text
当前总仓位
单票风险
行业集中度
今日亏损
最大回撤
最近 Reject
Kill Switch
```

## 16.5 Orders

展示：

```text
订单 ID
股票
方向
数量
价格
状态
成交量
成交均价
失败原因
```

## 16.6 Daily PnL

例如：

```text
日期       当日收益      收益率
08-10      +512         +0.51%
08-11      -233         -0.23%
08-12      +821         +0.82%
```

并展示：

- 日收益曲线；
- 累计收益曲线；
- 最大回撤；
- 胜率；
- 盈亏比。

---

# 17. 同花顺 / QMT 客户端的角色

仍然保留。

但角色变成：

> **备用驾驶舱。**

正常：

```text
用户
↓
我们的 Web GUI
↓
AI Trading System
↓
QMT
```

系统异常：

```text
用户
↓
QMT / 券商客户端
↓
人工查看
人工撤单
人工平仓
```

最终人工接管能力必须始终存在。

---

# 18. 推荐代码结构

```text
sol-qmt-trader/
│
├── broker/
│   ├── qmt_client.py
│   ├── account_service.py
│   └── broker_models.py
│
├── market/
│   ├── market_engine.py
│   ├── event_engine.py
│   ├── indicators.py
│   └── market_models.py
│
├── agent/
│   ├── sol_agent.py
│   ├── prompts.py
│   ├── proposal.py
│   └── context_builder.py
│
├── risk/
│   ├── risk_engine.py
│   ├── rules/
│   │   ├── position_limit.py
│   │   ├── daily_loss.py
│   │   ├── price_guard.py
│   │   ├── duplicate_order.py
│   │   └── kill_switch.py
│   └── risk_models.py
│
├── execution/
│   ├── execution_engine.py
│   ├── order_manager.py
│   ├── order_state_machine.py
│   ├── reconciliation.py
│   └── execution_models.py
│
├── portfolio/
│   ├── portfolio_manager.py
│   ├── pnl.py
│   └── position.py
│
├── storage/
│   ├── database.py
│   ├── repositories/
│   └── models/
│
├── web/
│   ├── api/
│   └── dashboard/
│
├── config/
│   ├── trading.yaml
│   ├── risk.yaml
│   └── agent.yaml
│
├── tests/
└── main.py
```

---

# 19. 与 `qmt-trading-skill` 的关系

建议：

```text
qmt-trading-skill
        ↓
Fork / Reference
        ↓
提取 QMT Bridge
        ↓
我们的 Broker Layer
```

保留：

- `XtTraderManager`
- QMT callback
- FastAPI API
- WebSocket
- 行情接口
- 账户接口
- 交易接口

重点改：

1. Risk 必须进入 Broker write path；
2. 行情和交易并发域拆开；
3. 引入 Order State Machine；
4. 引入 `client_order_id`；
5. 增加 Reconciliation；
6. 增加 Ledger；
7. Agent 不再直接拿 Broker write 权限；
8. Web GUI 重新规划。

---

# 20. 开发阶段规划

## Phase 0：理解与验证 QMT

目标：

> 证明券商链路可靠。

完成：

- 安装 MiniQMT；
- XtQuant 可连接；
- 查询资产；
- 查询持仓；
- 查询订单；
- 获取实时行情；
- 测试环境/极小金额人工下单；
- 撤单；
- 接收成交 callback。

验收：

> 不依赖 AI，QMT 交易链路单独稳定。

## Phase 1：只读 Dashboard

实现：

- Web GUI；
- 资产；
- 持仓；
- 实时行情；
- 今日 PnL；
- 历史 PnL；
- 订单；
- 成交；
- SQLite。

此阶段：

> **完全不允许自动下单。**

## Phase 2：Market Engine + Event Engine

实现：

- 行情订阅；
- K 线；
- 指标计算；
- 放量检测；
- 突破检测；
- 持仓异常检测；
- Event 持久化。

验收：

> 程序可以自动发现值得关注的市场事件。

## Phase 3：Sol Agent

实现：

- OpenAI API；
- Market Context；
- Account Context；
- Structured Output；
- TradeProposal；
- 决策存档。

此阶段：

```text
Sol → 建议
用户 → 决定是否交易
```

## Phase 4：Risk Engine

实现：

- 总仓位；
- 单票仓位；
- 单笔金额；
- 单日亏损；
- 最大回撤；
- stale quote；
- price guard；
- duplicate guard；
- Kill Switch。

此阶段仍然：

> 用户最终确认。

## Phase 5：Execution Engine

实现：

- Order FSM；
- `client_order_id`；
- 下单；
- 撤单；
- 部分成交；
- UNKNOWN；
- Reconciliation；
- Ledger。

工作流：

```text
Sol
↓
Risk
↓
Execution Preview
↓
用户确认
↓
真实订单
```

## Phase 6：模拟自动交易

```text
Market Event
↓
Sol
↓
Risk
↓
Execution
↓
模拟账户
```

连续运行数周，重点统计：

- 胜率；
- 盈亏比；
- 最大回撤；
- Sharpe；
- 平均持仓时间；
- 不同 confidence 的实际效果；
- Risk 拦截贡献；
- Execution 滑点。

## Phase 7：极小资金半自动实盘

```text
Sol Proposal
↓
Risk PASS
↓
Web GUI 确认
↓
用户点击确认
↓
Execution
↓
QMT
```

## Phase 8：有限自动实盘

只有经过长期验证后才考虑：

- 限定股票池；
- 限定最大金额；
- 限定最大仓位；
- 限定策略；
- 限定自动交易时段；
- 强制 Kill Switch；
- 自动交易。

不直接进入“全市场、无限制、无人值守”。

---

# 21. 第一版 GUI 规划

第一版只做 6 个页面：

1. **Dashboard**
2. **Market**
3. **Positions**
4. **Sol Decisions**
5. **Orders**
6. **Risk**

---

# 22. 第一版技术栈建议

## Broker
- MiniQMT
- XtQuant
- `qmt-trading-skill` / QMT Bridge

## Backend
- Python
- FastAPI
- asyncio

## Database
- SQLite

## GUI
初期：
- Streamlit

后续：
- FastAPI + React/Vue

## AI
- OpenAI Responses API
- GPT-5.6 Sol
- Structured Output / Function Calling

---

# 23. 最重要的设计原则

## 原则 1：Sol 不能直接下单

```text
Sol
↓
Trade Proposal
↓
Risk
↓
Execution
```

## 原则 2：Risk 必须是硬代码

不能：

```text
请 AI 自觉控制风险
```

必须类似：

```python
if position_ratio > MAX_POSITION:
    reject()
```

## 原则 3：券商是账户事实源

最终：

```text
资金
持仓
订单
成交
```

以券商/QMT为准。

## 原则 4：数据库记录“我们自己的事实”

包括：

- Sol 看到了什么；
- Sol 为什么判断；
- Risk 为什么放行/拒绝；
- Execution 做了什么；
- 最后结果如何。

## 原则 5：行情与交易执行解耦

行情慢不能阻塞：

- SELL；
- CANCEL；
- Kill Switch。

## 原则 6：网络超时不等于下单失败

出现 UNKNOWN：

> 必须向 Broker 对账。

## 原则 7：GUI 永远不是最终安全入口

任何时候都应可以：

> 打开 QMT / 券商客户端人工接管。

---

# 24. 我们真正要研究的问题

这个项目最终不只是“自动下单”。

真正值得研究的是：

### 1. Sol 有没有选股 Alpha
是否优于：
- 随机；
- 指数；
- 简单技术策略。

### 2. Sol 哪些判断最可靠
例如：
- 财报；
- 突破；
- 板块轮动；
- 新闻；
- 趋势；
- 反转。

### 3. Confidence 是否有效
例如 `confidence=0.9` 的交易是否真的比 `0.6` 更可靠。

### 4. Risk Engine 到底救了多少次账户

### 5. Execution 对最终收益影响多大

---

# 25. 当前结论

基于目前对 `qmt-trading-skill` 的初步代码审查：

> **这个项目值得作为起点。**

但不建议：

```text
clone
↓
接 Sol
↓
直接真钱全自动
```

推荐：

```text
Fork qmt-trading-skill
↓
保留 QMT Bridge
↓
补 Market/Event Engine
↓
接 Sol Agent
↓
增加独立 Risk Engine
↓
重做 Execution Engine
↓
增加 Database/Ledger
↓
重构 Web GUI
↓
模拟盘
↓
人工确认实盘
↓
有限自动化
```

---

# 26. 下一步

当前最合理的推进顺序：

## Step 1
正式确定 `qmt-trading-skill` 是否作为底座。

## Step 2
对当前仓库做代码级模块映射：

```text
哪些文件保留
哪些文件重构
哪些文件删除
哪些模块新增
```

## Step 3
完成 V1 系统目录和接口设计。

## Step 4
优先打通：

```text
QMT
↓
查询资产
↓
查询持仓
↓
实时行情
↓
Web GUI
```

## Step 5
再接：

```text
Market Event
↓
Sol
↓
TradeProposal
```

这是整个项目风险最低、学习价值最高、也最容易逐步验证的推进方式。
