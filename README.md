# 🤖 SmartVoyage — 基于 A2A + MCP 的多智能体旅行助手系统

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.x-FF4B4B.svg)](https://streamlit.io/)
[![LangChain](https://img.shields.io/badge/LangChain-0.3+-green.svg)](https://www.langchain.com/)
[![A2A](https://img.shields.io/badge/Protocol-A2A-orange.svg)](https://github.com/google/A2A)
[![MCP](https://img.shields.io/badge/Protocol-MCP-purple.svg)](https://modelcontextprotocol.io/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1.svg)](https://www.mysql.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

SmartVoyage 是一个基于 **A2A（Agent-to-Agent）** 协议与 **MCP（Model Context Protocol）** 的多智能体协作旅行助手系统。用户通过自然语言交互，即可完成天气查询、票务查询（火车票/机票/演唱会票）、票务预定、景点推荐等旅行相关服务。

> 💡 本项目所有 LLM 均通过 API Key 调用（通义千问 DashScope），无需本地下载模型。

---

## 🏗 架构总览

```
┌───────────────────────────────────────────────────────────────┐
│                    用户交互层 (Presentation)                    │
│          app.py (Streamlit Web UI)  │  main.py (CLI)           │
├───────────────────────────────────────────────────────────────┤
│                    意图识别层 (Intent Router)                   │
│            main_prompts.py — SmartVoyagePrompts               │
│          • LLM 意图识别  • 查询改写  • 追问生成                  │
├──────────────────┬──────────────────┬─────────────────────────┤
│  天气查询 Agent   │  票务查询 Agent   │   票务预定 Agent          │
│  WeatherQuery    │  TicketQuery     │   TicketOrder           │
│  :5005           │  :5006           │   :5007                 │
├──────────────────┼──────────────────┼─────────────────────────┤
│   A2A Server 层   │   A2A Server 层   │   A2A Server 层         │
│  LLM → SQL生成   │  LLM → SQL生成   │  A2A查余票 → MCP订票     │
│  → MCP调用       │  → MCP调用        │                         │
├──────────────────┼──────────────────┼─────────────────────────┤
│  MCP Weather     │  MCP Ticket      │   MCP Order              │
│  :8002           │  :8001           │   :8003                  │
│  query_weather() │  query_tickets() │   order_train/flight/    │
│                  │                  │   concert()              │
├──────────────────┼──────────────────┼─────────────────────────┤
│   MySQL: weather │   MySQL: train/  │   (模拟 API)              │
│   _data          │   flight/concert │                          │
│                  │   _tickets       │                          │
└──────────────────┴──────────────────┴─────────────────────────┘

外部数据源：和风天气 API (QWeather) —— spider_weather.py 定时爬取
```

### 服务端口分配

| 服务 | 端口 | 协议 | 职责 |
|:---|:---:|:---:|:---|
| WeatherQueryAssistant | 5005 | A2A | 天气查询：LLM 生成 SQL → MCP 执行 → 格式化返回 |
| TicketQueryAssistant | 5006 | A2A | 票务查询：LLM 识别票务类型 → 生成 SQL → MCP 执行 |
| TicketOrderAssistant | 5007 | A2A | 票务预定：A2A 调票务 Agent 查余票 → MCP 执行预定 |
| TicketTools (MCP) | 8001 | MCP | 票务数据库 SELECT 工具 |
| WeatherTools (MCP) | 8002 | MCP | 天气数据库 SELECT 工具 |
| OrderTools (MCP) | 8003 | MCP | 票务预定模拟工具 |

---

## 🔄 数据流

### 天气查询流程

```
用户: "北京今天天气怎么样"
        │
        ▼
  ┌──────────────┐
  │  意图识别 LLM  │ → intents=["weather"], query="今天北京天气如何"
  └──────┬───────┘
         ▼
  ┌──────────────────────────┐
  │  WeatherQueryAssistant   │  A2A Server (:5005)
  │  ↓ LLM 生成 SQL          │
  │  SELECT ... FROM         │
  │  weather_data WHERE      │
  │  city='北京' AND         │
  │  fx_date='2025-07-30'    │
  │  ↓ MCP Client → :8002   │
  └──────┬───────────────────┘
         ▼
  ┌──────────────────┐
  │  WeatherTools MCP  │  :8002 → MySQL → JSON
  │  query_weather()   │  {"status":"success","data":[...]}
  └──────┬───────────┘
         ▼
  ┌──────────────────────────────┐
  │  原始数据 → LLM 总结           │
  │  "根据最新数据，北京..."        │
  └──────────────────────────────┘
```

### 票务预定流程（跨 Agent 协作）

```
用户: "预定北京到上海的火车票，二等座"
        │
        ▼
  ┌──────────────┐
  │  意图识别 LLM  │ → intents=["order"]
  └──────┬───────┘
         ▼
  ┌──────────────────────────────┐
  │  TicketOrderAssistant (:5007) │
  │  ┌─ 第1步：A2A 查询余票 ────┐ │
  │  │ A2AClient → :5006       │ │
  │  │ TicketQueryAssistant    │ │
  │  │ → 生成 SQL → MCP:8001   │ │
  │  │ → 返回余票信息           │ │
  │  └─────────────────────────┘ │
  │  ┌─ 第2步：预定 ───────────┐ │
  │  │ LLM Agent + MCP Tools  │ │
  │  │ → order_train()        │ │
  │  │ MCP Client → :8003     │ │
  │  └─────────────────────────┘ │
  │  → "余票信息：... + 订票结果"  │
  └──────────────────────────────┘
```

---

## 📂 项目结构

```
SmartVoyage/
├── app.py                    # Streamlit Web 前端 (深色科技风 UI)
├── main.py                   # 命令行交互入口 (CLI)
├── main_prompts.py           # LLM 提示词模板 (意图识别/总结/推荐)
├── config.py                 # 全局配置 (LLM / DB / 日志)
├── create_logger.py          # 日志系统 (控制台 + 文件双通道)
├── start_servers.py          # 一键启动全部 6 个后端服务
│
├── a2a_server/               # A2A Agent 服务器层
│   ├── weather_server.py     # 天气查询 Agent (:5005)
│   ├── ticket_server.py      # 票务查询 Agent (:5006)
│   └── order_server.py       # 票务预定 Agent (:5007)
│
├── mcp_server/               # MCP 工具服务器层
│   ├── mcp_weather_server.py # 天气 MCP 工具 (:8002)
│   ├── mcp_ticket_server.py  # 票务 MCP 工具 (:8001)
│   └── mcp_order_server.py   # 订票 MCP 工具 (:8003)
│
├── sql/                      # 数据库脚本
│   ├── create_table.sql      # 建表 (4 张表)
│   └── insert_data.sql       # 初始数据 (含日期动态偏移)
│
├── utils/                    # 工具模块
│   ├── format.py             # JSON 序列化 (datetime/Decimal 兼容)
│   └── spider_weather.py     # 天气爬虫 (和风天气 API, 定时调度)
│
├── test/                     # 测试脚本
│   ├── test_*_agent_server.py
│   ├── test_*_mcp_server.py
│   └── weather_api.py
│
└── logs/
    └── app.log
```

---

## 🧩 核心技术栈

| 层级 | 技术选型 | 说明 |
|:---|:---|:---|
| **LLM** | 通义千问 Qwen-Plus (DashScope) | 阿里云 API，负责意图识别、SQL 生成、文本总结 |
| **LLM 框架** | LangChain + LangChain-OpenAI | LCEL 链式调用, `create_tool_calling_agent`, `AgentExecutor` |
| **Agent 通信** | python-a2a (Google A2A) | `A2AServer` / `A2AClient` / `AgentNetwork`，Agent 间通过 `Task` 对象传递消息 |
| **MCP 协议** | mcp (FastMCP, streamable-http) | Agent 通过 MCP Client 连接 MCP Server，暴露数据库/预定工具 |
| **前端** | Streamlit | 深色科技风 Web UI，左右两栏布局 |
| **数据库** | MySQL 8.0 | `travel_rag` 库，4 张表：weather_data / train_tickets / flight_tickets / concert_tickets |
| **数据源** | 和风天气 API (QWeather v7) | 30 天预报，覆盖北京/上海/广州/深圳 |
| **调度** | schedule | 每日凌晨 1 点自动更新天气数据 |

---

## 🔑 关键设计

### 分层架构（自底向上）

```
config.py / create_logger.py / utils/format.py     ← 基础设施
        ↓
mcp_server/*.py (MCP 工具层)                        ← 数据访问
        ↓
a2a_server/*.py (A2A Agent 层)                     ← 业务逻辑
        ↓
main_prompts.py                                     ← 提示词模板
        ↓
main.py / app.py                                    ← 客户端
        ↓
start_servers.py                                    ← 编排层
```

### 两阶段生成模式

1. **Agent Server** 返回格式化的原始数据（JSON → 结构化文本）
2. **Client 端** 使用 LLM 将原始数据总结为自然语言回复

### 意图识别 + 查询改写

- 支持 **8 种意图**：`weather` / `flight` / `train` / `concert` / `order` / `attraction` / `out_of_scope` + 组合意图
- 基于对话历史自动改写用户查询，提升下游 Agent 处理准确性
- 信息不足时自动生成追问消息

### 票务预定 = Agent-to-Agent 协作

`TicketOrderAssistant` 先通过 **A2A 协议** 调用 `TicketQueryAssistant` 查询余票，确认有余票后再通过 **MCP 协议** 调用 `OrderTools` 完成预定 — 这是整个系统中最体现多 Agent 协作价值的链路。

---

## 🚀 快速开始

### 前置条件

- Python 3.12+
- MySQL 8.0
- 阿里云 DashScope API Key（通义千问）

### 1. 克隆仓库

```bash
git clone https://github.com/jack86125/SmartVoyage-A2A-Agent-to-Agent-.git
cd SmartVoyage-A2A-Agent-to-Agent-
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 初始化数据库

```bash
mysql -u root -p < sql/create_table.sql
mysql -u root -p < sql/insert_data.sql
```

> `insert_data.sql` 末尾包含 `DATE_ADD` + `DATEDIFF` 动态偏移逻辑，确保数据始终在"当前"时间范围有效。

### 4. 配置环境

编辑 `config.py`，填入你的 API Key 和数据库连接信息：

```python
self.api_key = 'your-dashscope-api-key'
self.host = 'localhost'
self.user = 'root'
self.password = 'your-password'
self.database = 'travel_rag'
```

### 5. 一键启动后端服务

```bash
# Windows PowerShell
$env:PYTHONPATH = "."
python start_servers.py

# 启动后按 Enter 键即可统一停止全部 6 个服务
```

### 6. 启动前端

```bash
streamlit run app.py --server.port 8501
```

### 7. 天气数据初始化

```bash
python utils/spider_weather.py  # 从和风天气 API 拉取 30 天预报
```

---

## 📝 支持的功能场景

| 场景 | 示例输入 | 路由链路 |
|:---|:---|:---|
| 单日天气 | "北京今天天气" | Intent → WeatherQueryAgent → MCP Weather → MySQL |
| 多日天气 | "上海未来5天天气" | Intent → WeatherQueryAgent → MCP Weather → MySQL |
| 火车票查询 | "北京到上海高铁二等座" | Intent → TicketQueryAgent → MCP Ticket → MySQL |
| 机票查询 | "广州飞北京12月1日经济舱" | Intent → TicketQueryAgent → MCP Ticket → MySQL |
| 演唱会查询 | "周杰伦北京演唱会" | Intent → TicketQueryAgent → MCP Ticket → MySQL |
| 票务预定 | "预定北京到上海的火车票" | Intent → OrderAgent → A2A(TicketAgent) → MCP Order |
| 景点推荐 | "北京有什么好玩的" | Intent → LLM 直接生成 |
| 模糊追问 | "天气"（缺少城市） | Intent → 返回追问消息 |

---

## ⚠️ 注意事项

- `config.py` 中硬编码了 API Key 和数据库密码，生产环境建议迁移至环境变量
- MCP Server 直接执行 Agent 生成的 SQL，理论上存在 SQL 注入风险（Agent 生成的 SQL 相对安全，但仍建议加白名单校验）
- `mcp_order_server.py` 的订票功能为模拟实现，不操作真实数据库
- 本仓库中的 API Key 已作废，请替换为你自己的密钥

---

## 📄 License

MIT License

---

*Powered by A2A + MCP — 让 Agent 之间说同一种语言。*
