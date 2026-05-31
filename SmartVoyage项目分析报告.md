# SmartVoyage 项目详细分析报告

## 一、项目概述

**项目名称**：SmartVoyage —— 基于 A2A（Agent-to-Agent）架构的智能旅行助手系统

**版本**：v2.0

**核心目标**：构建一个多智能体协作的旅行助手系统，用户通过自然语言交互即可完成天气查询、票务查询（火车票/机票/演唱会票）、票务预定、景点推荐等旅行相关服务。

**技术栈**：
- **编程语言**：Python 3.12
- **前端框架**：Streamlit（Web UI）
- **LLM**：通义千问 Qwen-Plus（通过阿里云 DashScope API 调用）
- **LLM 编排框架**：LangChain + LangChain-OpenAI
- **Agent 通信协议**：python-a2a（A2AServer/A2AClient）
- **MCP 协议**：mcp（Model Context Protocol），FastMCP，streamable-http 传输
- **数据库**：MySQL 8.0（travel_rag 数据库）
- **天气数据源**：和风天气 API（QWeather）
- **其他依赖**：pytz、schedule、mysql-connector-python

---

## 二、项目架构

### 2.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                    用户交互层 (Streamlit / 命令行)                  │
│              app.py  (Web UI)   /   main.py  (CLI)               │
├─────────────────────────────────────────────────────────────────┤
│                    意图识别层 (Intent Router)                      │
│            main_prompts.py — SmartVoyagePrompts                  │
│              使用 LLM 识别意图 + 改写用户查询                        │
├──────────┬──────────────┬──────────────┬─────────────────────────┤
│  天气查询  │   票务查询     │   票务预定     │      景点推荐            │
│  Agent    │   Agent      │   Agent      │   (LLM 直接生成)         │
│  :5005    │   :5006      │   :5007      │                         │
├──────────┼──────────────┼──────────────┤                         │
│ A2A Server│ A2A Server  │ A2A Server   │                         │
│ weather_  │ ticket_     │ order_       │                         │
│ server.py │ server.py   │ server.py    │                         │
├──────────┼──────────────┼──────────────┤                         │
│  SQL生成   │  SQL生成     │  调用票务查询  │                         │
│  + MCP调 │  + MCP调用   │  + MCP订票   │                         │
├──────────┼──────────────┼──────────────┤                         │
│ MCP Server│ MCP Server  │ MCP Server   │                         │
│ weather   │ ticket      │ order        │                         │
│ :8002     │ :8001       │ :8003        │                         │
├──────────┼──────────────┼──────────────┤                         │
│ MySQL     │ MySQL       │ (模拟API)     │                         │
│ weather_  │ train/flight │ 返回预定成功  │                         │
│ data      │ /concert     │              │                         │
└──────────┴──────────────┴──────────────┴─────────────────────────┘
```

### 2.2 目录结构

```
SmartVoyage/
├── __init__.py                    # 包初始化文件
├── app.py                         # Streamlit Web 前端客户端
├── main.py                        # 命令行交互入口（CLI）
├── main_prompts.py                # LLM 提示词模板定义
├── config.py                      # 全局配置（LLM、数据库、日志）
├── create_logger.py               # 日志系统初始化
│
├── a2a_server/                    # A2A Agent 服务器层
│   ├── weather_server.py          # 天气查询 Agent 服务器（:5005）
│   ├── ticket_server.py           # 票务查询 Agent 服务器（:5006）
│   └── order_server.py            # 票务预定 Agent 服务器（:5007）
│
├── mcp_server/                    # MCP 工具服务器层
│   ├── mcp_weather_server.py      # 天气 MCP 工具服务器（:8002）
│   ├── mcp_ticket_server.py       # 票务 MCP 工具服务器（:8001）
│   └── mcp_order_server.py        # 订票 MCP 工具服务器（:8003）
│
├── sql/                           # 数据库脚本
│   ├── create_table.sql           # 建表语句
│   └── insert_data.sql            # 初始数据插入
│
├── start_servers.py               # 统一启动脚本（一键启动全部6个服务）
│
├── utils/                         # 工具模块
│   ├── format.py                  # JSON 序列化编码器
│   └── spider_weather.py          # 天气数据爬虫（和风天气API）
│
├── test/                          # 测试脚本
│   ├── test_order_agent_server.py
│   ├── test_order_mcp_server.py
│   ├── test_ticket_agent_server.py
│   ├── test_ticket_mcp_server.py
│   ├── test_weather_agent_server.py
│   ├── test_weather_mcp_server.py
│   └── weather_api.py             # 天气 API 测试脚本
│
└── logs/                          # 日志目录
    └── app.log
```

### 2.3 服务端口分配

| 服务 | 端口 | 类型 | 描述 |
|------|------|------|------|
| WeatherQueryAssistant | 5005 | A2A Server | 天气查询智能体 |
| TicketQueryAssistant | 5006 | A2A Server | 票务查询智能体 |
| TicketOrderAssistant | 5007 | A2A Server | 票务预定智能体 |
| TicketTools (MCP) | 8001 | MCP Server | 票务数据库 SELECT 工具 |
| WeatherTools (MCP) | 8002 | MCP Server | 天气数据库 SELECT 工具 |
| OrderTools (MCP) | 8003 | MCP Server | 票务预定模拟工具 |

### 2.4 代码编写顺序（按依赖关系自底向上）

项目开发时应遵循**先底层 → 后上层**的顺序，确保每一层在编写完成后可独立验证，再在其上构建更高层。推荐按以下 7 个阶段逐步编写：

---

**第一阶段：基础设施层**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 1 | `config.py` | 无 | 全局配置：LLM API 密钥/地址/模型、MySQL 连接参数、日志路径 |
| 2 | `create_logger.py` | `config.py` | 日志系统：双通道输出（控制台+文件），基于 `logging` 标准库 |
| 3 | `sql/create_table.sql` | 无（MySQL） | 数据库建表：`weather_data`、`train_tickets`、`flight_tickets`、`concert_tickets` 四张表 |
| 4 | `sql/insert_data.sql` | `sql/create_table.sql` | 初始数据：含末尾 UPDATE 语句实现日期动态偏移 |
| 5 | `utils/format.py` | 无 | JSON 序列化工具：`DateEncoder`、`default_encoder`，处理 datetime/date/Decimal |
| 6 | `utils/spider_weather.py` | `config.py`、`sql/create_table.sql` | 天气数据爬虫：从和风天气 API 拉取 30 天预报，写入 MySQL，含定时调度 |

---

**第二阶段：MCP 工具服务器层（数据访问）**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 7 | `mcp_server/mcp_ticket_server.py` | `config.py`、`create_logger.py`、`utils/format.py`、`sql/*.sql` | 票务 MCP Server：封装 `TicketService` 类，暴露 `query_tickets` 工具 |
| 8 | `mcp_server/mcp_weather_server.py` | 同上 | 天气 MCP Server：封装 `WeatherService` 类，暴露 `query_weather` 工具 |
| 9 | `mcp_server/mcp_order_server.py` | `config.py`、`create_logger.py` | 订票 MCP Server：暴露 `order_train`/`order_flight`/`order_concert` 三个模拟预定工具 |

---

**第三阶段：A2A Agent 服务器层（业务逻辑）**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 10 | `a2a_server/weather_server.py` | `config.py`、`create_logger.py`、`mcp_server/mcp_weather_server.py`（:8002） | 天气 Agent：LLM 生成 SQL → MCP 查询 → 格式化返回 |
| 11 | `a2a_server/ticket_server.py` | `config.py`、`create_logger.py`、`mcp_server/mcp_ticket_server.py`（:8001） | 票务 Agent：LLM 识别票务类型 → 生成 SQL → MCP 查询 → 格式化返回 |
| 12 | `a2a_server/order_server.py` | `config.py`、`create_logger.py`、`a2a_server/ticket_server.py`（:5006）、`mcp_server/mcp_order_server.py`（:8003） | 订票 Agent：A2A 调用票务 Agent 查余票 → MCP 执行预定 |

---

**第四阶段：提示词模板层**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 13 | `main_prompts.py` | 无（纯 LangChain Prompt 定义） | 意图识别、天气总结、票务总结、景点推荐四大提示模板 |

---

**第五阶段：客户端层（用户入口）**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 14 | `main.py` | 所有 A2A Agent（:5005/:5006/:5007）、`config.py`、`create_logger.py`、`main_prompts.py` | 命令行 CLI：`initialize_system()` → `intent_agent()` → `process_user_input()` |
| 15 | `app.py` | 同 `main.py`，额外依赖 Streamlit | Streamlit Web UI：深色科技风格，左右两栏布局 |

---

**第六阶段：统一启动与编排**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 16 | `start_servers.py` | 全部 6 个服务脚本 | 一键启动：`subprocess.Popen` 批量启动，Enter 键统一停止 |

---

**第七阶段：测试脚本（可选）**

| 顺序 | 文件 | 依赖 | 说明 |
|------|------|------|------|
| 17 | `test/weather_api.py` | `utils/spider_weather.py` | 验证和风天气 API 连通性 |
| 18 | `test/test_*_agent_server.py` | 对应 A2A Server | Agent Server 单元测试 |
| 19 | `test/test_*_mcp_server.py` | 对应 MCP Server | MCP Server 单元测试 |

---

**依赖关系图（简化）**：

```
config.py ──────────────────────────────┐
create_logger.py ──(import config)──────┤
utils/format.py ────────────────────────┤
sql/create_table.sql ───────────────────┤  基础设施
sql/insert_data.sql ────────────────────┤
utils/spider_weather.py ────────────────┘
         │
         ▼
mcp_ticket_server.py ──── mcp_weather_server.py ──── mcp_order_server.py    MCP 层
         │                       │                          │
         ▼                       ▼                          │
ticket_server.py          weather_server.py                  │              A2A 层
  (:5006)                    (:5005)                         │
         │                                                  │
         └────────────────────┬─────────────────────────────┘
                              ▼
                       order_server.py (:5007)                              A2A 层
                              │
         ┌────────────────────┘
         ▼
   main_prompts.py                                                          提示词层
         │
         ▼
   main.py ───────────── app.py                                            客户端层
         │
         ▼
   start_servers.py                                                         编排层
```

---

## 三、核心模块详解

### 3.1 配置模块（config.py）

**文件位置**：[config.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/config.py)

**关键配置项**：

| 配置项 | 值 | 说明 |
|--------|-----|------|
| base_url | `https://dashscope.aliyuncs.com/compatible-mode/v1` | 阿里云 DashScope API 地址 |
| api_key | `sk-02a1894b257f485492afb5dfc3e90eaa` | API 密钥 |
| model_name | `qwen-plus` | 使用的大语言模型 |
| host | `localhost` | MySQL 主机 |
| user | `root` | MySQL 用户名 |
| password | `123456` | MySQL 密码 |
| database | `travel_rag` | 数据库名称 |
| log_file | `SmartVoyage/logs/app.log` | 日志文件路径 |

---

### 3.2 日志系统（create_logger.py）

**文件位置**：[create_logger.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/create_logger.py)

- 使用 Python 标准库 `logging` 实现
- 支持双重输出：控制台（INFO 级别）+ 文件（DEBUG 级别）
- 通过 `logger.propagate = False` 防止重复输出
- 通过检查 `logger.handlers` 列表避免重复添加处理器
- 全局 logger 实例名为 `SmartVoage`

---

### 3.3 提示词模板（main_prompts.py）

**文件位置**：[main_prompts.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/main_prompts.py)

封装所有 LLM 提示词模板，包含 5 个静态方法：

| 方法 | 用途 | 输出要求 |
|------|------|----------|
| `intent_prompt()` | 意图识别 + 查询改写 | JSON：intents、user_queries、follow_up_message |
| `summarize_weather_prompt()` | 天气结果总结 | 中文 100-150 字 |
| `summarize_ticket_prompt()` | 票务结果总结 | 中文 100-150 字 |
| `attraction_prompt()` | 景点推荐生成 | 中文 150-250 字 |

**支持的意图类型**：
- `weather` — 天气查询
- `flight` — 机票查询
- `train` — 高铁/火车票查询
- `concert` — 演唱会票查询
- `order` — 票务预定
- `attraction` — 景点推荐
- `out_of_scope` — 超出范围的意图
- 支持组合意图（如 `["weather", "flight"]`）

**意图识别规则要点**：
- 票据"查询"与"预定"需要区分
- 缺乏必要信息时生成追问消息
- 基于对话历史改写用户查询，使问题更明确
- 超出范围的意图直接由 LLM 回复

---

### 3.4 客户端（app.py / main.py）

#### 3.4.1 Streamlit Web 客户端（app.py）

**文件位置**：[app.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/app.py)

**界面布局**：左右两栏
- 左侧（2/3）：对话区域 + 输入框
- 右侧（1/3）：Agent Card 展示区域

**初始化流程**：
1. 创建 `AgentNetwork`，注册 3 个 Agent 的 URL
2. 初始化 `ChatOpenAI` LLM 实例
3. 初始化对话历史字符串

**对话处理流程**：
1. 用户输入 → `intent_agent()` 调用 LLM 进行意图识别
2. JSON 解析响应 → 提取 intents、user_queries、follow_up_message
3. 意图路由：
   - `out_of_scope` → 直接返回 LLM 回复
   - `follow_up_message` 非空 → 返回追问消息
   - `attraction` → LLM 直接生成景点推荐
   - `weather` → 路由到 WeatherQueryAssistant (:5005)
   - `flight/train/concert` → 路由到 TicketQueryAssistant (:5006)
   - `order` → 路由到 TicketOrderAssistant (:5007)
4. Agent 返回原始结果 → LLM 总结为友好文本
5. 结果显示在聊天界面

**自定义 CSS**：深色科技风格，白色文字，圆角消息框

#### 3.4.2 命令行客户端（main.py）

**文件位置**：[main.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/main.py)

与 app.py 功能等价的命令行版本，核心逻辑函数化：
- `initialize_system()` — 初始化
- `intent_agent()` — 意图识别
- `process_user_input()` — 处理用户输入
- `display_agent_cards()` — 显示 Agent 信息

支持命令：`quit` 退出、`cards` 查看代理卡片

---

### 3.5 A2A Agent 服务器层

#### 3.5.1 天气查询 Agent（weather_server.py）

**文件位置**：[weather_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/a2a_server/weather_server.py)

**端口**：5005

**处理流程**：
1. 接收用户的自然语言天气查询
2. LLM 分析对话历史 → 生成 SQL SELECT 语句
3. 通过 MCP Client 连接 WeatherTools MCP Server (:8002)
4. 调用 `query_weather` 工具执行 SQL
5. 格式化结果为友好文本返回

**SQL 生成规则**：
- 必须包含城市和时间信息
- 信息不足时返回 `{"status": "input_required", "message": "..."}`
- 支持单日查询、日期范围查询
- 支持上下文推理（如"后天呢"）

**SQL 生成使用的提示词特点**：
- 提供完整的 `weather_data` 表 schema 作为上下文
- 包含当前日期（Asia/Shanghai 时区）
- 使用 few-shot 示例引导输出格式

#### 3.5.2 票务查询 Agent（ticket_server.py）

**文件位置**：[ticket_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/a2a_server/ticket_server.py)

**端口**：5006

**处理流程**：与天气 Agent 类似，但在 SQL 生成阶段额外包含票务类型识别

**票务类型**：
- `train` — 火车票（表：train_tickets）
- `flight` — 机票（表：flight_tickets）
- `concert` — 演唱会票（表：concert_tickets）

**SQL 生成的输出**（两行格式）：
```
{"type": "train"}
SELECT id, departure_city, ..., remaining_seats FROM train_tickets WHERE ...
```

**SQL 解析逻辑**：
- 第一行：JSON 提取 `type` 字段
- 剩余行：SQL 语句拼接
- 处理 Markdown 代码块标记（```json ... ```）

#### 3.5.3 票务预定 Agent（order_server.py）

**文件位置**：[order_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/a2a_server/order_server.py)

**端口**：5007

**处理流程**：
1. 接收用户的订票请求
2. **先调用** TicketQueryAssistant (:5006) 查询余票信息（A2A 通信）
3. 如果无余票 → 返回 input_required 状态，提示用户修改需求
4. 如果有余票 → 将余票信息 + 用户需求传给 LLM Agent
5. LLM Agent 调用 MCP OrderTools (:8003) 完成预定
6. 返回"余票信息 + 订票结果"

**核心设计**：
- 使用 `A2AClient("http://localhost:5006")` 调用票务查询 Agent
- 使用 `langchain_mcp_adapters.tools.load_mcp_tools` 动态加载 MCP 工具
- 使用 `create_tool_calling_agent` + `AgentExecutor` 构建工具调用链

---

### 3.6 MCP 工具服务器层

#### 3.6.1 天气 MCP Server（mcp_weather_server.py）

**文件位置**：[mcp_weather_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/mcp_server/mcp_weather_server.py)

**端口**：8002

**核心类**：`WeatherService`
- 封装 MySQL 连接
- `execute_query(sql)` 方法执行 SQL，返回 JSON

**MCP 工具**：`query_weather`
- 参数：`sql` (str)
- 返回：`{"status": "success/no_data/error", "data": [...], "message": "..."}`

#### 3.6.2 票务 MCP Server（mcp_ticket_server.py）

**文件位置**：[mcp_ticket_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/mcp_server/mcp_ticket_server.py)

**端口**：8001

**核心类**：`TicketService`
- 封装 MySQL 连接
- `execute_query(sql)` 方法执行 SQL，返回 JSON

**MCP 工具**：`query_tickets`
- 参数：`sql` (str)
- 支持查询 train_tickets、flight_tickets、concert_tickets 三张表

#### 3.6.3 订票 MCP Server（mcp_order_server.py）

**文件位置**：[mcp_order_server.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/mcp_server/mcp_order_server.py)

**端口**：8003

**核心功能**：模拟票务预定 API（不实际操作数据库）

**MCP 工具列表**：

| 工具名 | 参数 | 说明 |
|--------|------|------|
| `order_train` | departure_date, train_number, seat_type, number | 预定火车票 |
| `order_flight` | departure_date, flight_number, seat_type, number | 预定飞机票 |
| `order_concert` | start_date, artist, venue, seat_type, number | 预定演出票 |

**注意**：这三个工具目前只返回固定成功消息，不执行真实的数据库写入操作。

---

### 3.7 工具模块

#### 3.7.1 JSON 序列化（format.py）

**文件位置**：[format.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/utils/format.py)

提供两个编码器解决 MySQL 数据类型与 JSON 的兼容性问题：

| 编码器 | 说明 |
|--------|------|
| `default_encoder(obj)` | 函数式编码器，处理 datetime/date/timedelta/Decimal |
| `DateEncoder` | 继承 `json.JSONEncoder`，重写 `default` 方法 |

支持的转换：
- `datetime` → `"YYYY-MM-DD HH:MM:SS"`
- `date` → `"YYYY-MM-DD"`
- `timedelta` → 字符串形式
- `Decimal` → `float`

#### 3.7.2 天气数据爬虫（spider_weather.py）

**文件位置**：[spider_weather.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/utils/spider_weather.py)

**功能**：从和风天气 API 定时拉取 30 天天气预报数据并存入 MySQL

**数据源**：
- API：QWeather v7 30天预报接口
- 覆盖城市：北京、上海、广州、深圳

**核心函数**：

| 函数 | 功能 |
|------|------|
| `connect_db()` | 建立 MySQL 连接 |
| `fetch_weather_data(city, location)` | 调用和风天气 API |
| `get_latest_update_time(cursor, city)` | 查询数据最新更新时间 |
| `should_update_data(latest_time)` | 判断是否需要更新（超过1天或强制） |
| `store_weather_data(conn, cursor, city, data)` | 写入/更新数据（INSERT ON DUPLICATE KEY UPDATE） |
| `update_weather(force_update)` | 批量更新所有城市 |
| `setup_scheduler()` | 定时任务调度（每天 01:00 北京时间） |

**定时任务**：使用 `schedule` 库，每天北京时间凌晨 1 点自动更新

---

### 3.8 数据库设计

**文件位置**：[create_table.sql](file:///d:/pycharm/First/PythonProject4/SmartVoyage/sql/create_table.sql)
[insert_data.sql](file:///d:/pycharm/First/PythonProject4/SmartVoyage/sql/insert_data.sql)

**数据库**：`travel_rag`（UTF-8 MB4 字符集）

**数据表**：

| 表名 | 说明 | 关键字段 | 唯一约束 |
|------|------|----------|----------|
| `weather_data` | 天气预报数据 | city, fx_date, temp_max/min, text_day/night, humidity 等29个字段 | (city, fx_date) |
| `train_tickets` | 火车票信息 | departure_city, arrival_city, departure_time, train_number, seat_type, price | (departure_time, train_number) |
| `flight_tickets` | 航班机票信息 | departure_city, arrival_city, departure_time, flight_number, cabin_type, price | (departure_time, flight_number) |
| `concert_tickets` | 演唱会门票信息 | artist, city, venue, start_time, ticket_type, price | (start_time, artist, ticket_type) |

**数据特点**：
- 初始数据日期为 2025 年 7-9 月
- `insert_data.sql` 末尾包含 UPDATE 语句，根据当前日期动态偏移所有时间字段（通过 `DATE_ADD` + `DATEDIFF`），确保数据始终在"当前"时间范围内有效

---

## 四、数据流详解

### 4.1 天气查询流程

```
用户: "北京今天天气怎么样"
    │
    ▼
┌──────────────────┐
│   app.py/main.py  │  意图识别
│   intent_agent()  │  → LLM 分析 → intents=["weather"]
└──────┬───────────┘
       │ user_query="今天北京天气如何"
       ▼
┌──────────────────────────┐
│  WeatherQueryAssistant   │  A2A Server (:5005)
│  接收 Task               │
│  ↓                       │
│  LLM 生成 SQL:           │
│  SELECT ... FROM         │
│  weather_data WHERE      │
│  city='北京' AND         │
│  fx_date='2025-07-30'    │
│  ↓                       │
│  MCP Client → :8002     │
└──────┬───────────────────┘
       │
       ▼
┌──────────────────┐
│  WeatherTools     │  MCP Server (:8002)
│  query_weather()  │  → MySQL 查询 → JSON
│  ↓                │
│  {"status":       │
│   "success",      │
│   "data": [...]}  │
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────────┐
│  WeatherQueryAssistant           │
│  格式化结果（原始文本）            │
│  返回 Task (status=COMPLETED)     │
└──────┬───────────────────────────┘
       │
       ▼
┌──────────────────────────────┐
│  app.py/main.py              │
│  LLM 总结 (summarize_weather) │
│  → 用户友好的天气预报文本       │
└──────────────────────────────┘
```

### 4.2 票务预定流程

```
用户: "预定2025年12月18日北京到上海的火车票，二等座"
    │
    ▼
┌──────────────────┐
│  意图识别         │  → intents=["order"]
│  user_query=改写  │
└──────┬───────────┘
       │
       ▼
┌──────────────────────────┐
│  TicketOrderAssistant    │  A2A Server (:5007)
│  ↓                       │
│  第1步：查询余票           │
│  A2A Client → :5006     │
│  (TicketQueryAssistant)  │
└──────┬───────────────────┘
       │
       ▼
┌──────────────────────┐
│  TicketQueryAssistant│  (:5006)
│  → 生成 SQL → MCP   │
│  → 返回余票信息       │
└──────┬───────────────┘
       │ 如果有余票
       ▼
┌──────────────────────────┐
│  TicketOrderAssistant    │
│  ↓                       │
│  第2步：预定              │
│  LLM Agent + MCP Tools  │
│  → order_train()         │
│  MCP Client → :8003     │
└──────┬───────────────────┘
       │
       ▼
┌──────────────────┐
│  OrderTools       │  MCP Server (:8003)
│  order_train()   │  → "恭喜，火车票预定成功！"
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────────┐
│  TicketOrderAssistant            │
│  组合结果：                       │
│  "余票信息：...\n订票结果：..."     │
│  返回 Task (status=COMPLETED)     │
└──────────────────────────────────┘
```

---

## 五、关键技术决策与设计模式

### 5.1 架构模式：Agent-to-Agent (A2A)

项目采用 Google 提出的 A2A 协议实现 Agent 间通信。每个 Agent 作为独立 HTTP 服务器运行，通过 `AgentNetwork` 注册和发现，通过 `Task` 对象传递消息。

### 5.2 MCP 集成：Model Context Protocol

A2A Agent 服务器通过 MCP Client 连接 MCP Server，实现 LLM 与外部工具的交互：
- **天气/票务查询 Agent**：LLM 生成 SQL → MCP 执行 → 返回结果
- **票务预定 Agent**：使用 `load_mcp_tools` + `create_tool_calling_agent` 模式

### 5.3 LangChain 链式调用

广泛使用 LangChain 的 LCEL（LangChain Expression Language）：
```python
chain = prompt_template | llm
result = chain.invoke(input_dict)
```

### 5.4 两阶段生成模式

对于天气和票务查询，采用"原始数据 → LLM 总结"的两阶段模式：
1. Agent Server 返回格式化的原始数据
2. Client 端使用 LLM 将原始数据总结为自然语言回复

### 5.5 意图识别 + 查询改写

意图识别模块不仅识别意图，还基于对话历史对用户查询进行改写，提升下游 Agent 处理准确性。

---

## 六、启动与运行方式

### 6.1 前置条件

1. MySQL 数据库已安装并运行
2. 执行 `sql/create_table.sql` 创建数据库和表
3. 执行 `sql/insert_data.sql` 插入初始数据
4. 安装 Python 依赖

### 6.2 环境变量

启动所有服务前，需要将项目根目录添加到 `PYTHONPATH` 中，确保 `config`、`create_logger`、`main_prompts`、`utils` 等模块可被各脚本正常导入：

```bash
set PYTHONPATH=d:\pycharm\First\PythonProject4\SmartVoyage
# 或 PowerShell:
$env:PYTHONPATH = "d:\pycharm\First\PythonProject4\SmartVoyage"
```

### 6.3 手动逐个启动

```bash
# 1. 启动 MCP 服务器（数据层）
python mcp_server/mcp_weather_server.py     # 端口 8002
python mcp_server/mcp_ticket_server.py      # 端口 8001
python mcp_server/mcp_order_server.py       # 端口 8003

# 2. 启动 A2A Agent 服务器（业务逻辑层）
python a2a_server/weather_server.py         # 端口 5005
python a2a_server/ticket_server.py          # 端口 5006
python a2a_server/order_server.py           # 端口 5007

# 3. 启动客户端
streamlit run app.py                        # Web UI
# 或
python main.py                              # 命令行
```

### 6.4 一键启动（推荐）

项目提供了统一启动脚本 [start_servers.py](file:///d:/pycharm/First/PythonProject4/SmartVoyage/start_servers.py)，可一次性启动全部 6 个后端服务：

```bash
$env:PYTHONPATH = "d:\pycharm\First\PythonProject4\SmartVoyage"
python start_servers.py
```

**工作原理**：
- 使用 `subprocess.Popen` 以子进程方式依次启动 6 个服务，每个间隔 2 秒
- 设置 `PYTHONPATH` 环境变量，确保子进程能正确导入项目模块
- 子进程的 stdout/stderr 重定向到 `DEVNULL`，避免日志干扰
- 按 **Enter 键** 即可统一停止全部服务（逐个 `terminate` + `wait`）

启动顺序：
1. MCP-Ticket (8001)
2. MCP-Order (8003)
3. MCP-Weather (8002)
4. A2A-Weather (5005)
5. A2A-Ticket (5006)
6. A2A-Order (5007)

注意：Streamlit 前端仍需单独启动：
```bash
streamlit run app.py --server.port 8501
```

### 6.5 天气数据更新

```bash
# 手动更新
python utils/spider_weather.py  # 需修改主函数调用 update_weather(force_update=True)

# 定时自动更新（每天北京时间 01:00）
python utils/spider_weather.py  # 调用 setup_scheduler()
```

---

## 七、支持的功能场景

| 场景 | 示例查询 | 处理方式 |
|------|----------|----------|
| 单日天气 | "北京今天天气" | weather Agent → MCP → 总结 |
| 多日天气 | "上海未来5天天气" | weather Agent → MCP → 总结 |
| 火车票查询 | "北京到上海12月18日高铁二等座" | ticket Agent → MCP → 总结 |
| 机票查询 | "广州飞北京12月1日经济舱" | ticket Agent → MCP → 总结 |
| 演唱会查询 | "周杰伦北京演唱会" | ticket Agent → MCP → 总结 |
| 票务预定 | "预定北京到上海的火车票" | order Agent → 查询余票 → MCP预定 |
| 景点推荐 | "北京有什么好玩的" | LLM 直接生成 |
| 模糊意图追问 | "天气"（缺少城市） | 返回追问消息 |

---

## 八、项目总结

### 8.1 优点

1. **清晰的分层架构**：Client → A2A Agent → MCP Server → Database，职责明确
2. **多智能体协作**：三个 A2A Agent 各司其职，通过 AgentNetwork 统一管理
3. **自然语言交互**：用户无需了解底层 SQL 和数据库结构
4. **意图识别智能**：支持组合意图、上下文改写、追问机制
5. **数据时效性**：天气爬虫定时更新 + 数据库日期动态偏移
6. **双客户端支持**：Streamlit Web UI + 命令行 CLI

### 8.2 待优化点

1. **安全风险**：`config.py` 中包含明文 API Key 和数据库密码，应使用环境变量管理
2. **MCP SQL 注入**：MCP Server 直接执行 Agent 生成的 SQL，理论上存在 SQL 注入风险（尽管 Agent 生成的 SQL 相对安全）
3. **票务预定为模拟**：`mcp_order_server.py` 的预定功能不操作数据库，仅返回固定成功消息
4. **错误处理**：部分异常捕获较宽泛（`except Exception`），可细化
5. **日志目录多级嵌套**：`logs/app.log` 路径需要预先存在目录

---