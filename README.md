# 小事后援（Little Aftercare）

> 基于 Python、FastAPI、React 和 LangGraph 构建的 AI 个人购物售后管理应用。
>
> 通过大模型结构化信息提取、自然语言业务查询和任务自动化管理，帮助用户整理商品信息、购物凭证、售后期限及待办事项，降低购物后的信息管理成本。

## 1. 项目介绍

购物后的订单信息、退货期限、保修日期和购物凭证通常分散在不同平台、聊天记录和截图中，容易遗忘重要的售后时间，也缺少统一的管理方式。

**小事后援（Little Aftercare）** 是一个围绕个人购物售后场景开发的 AI 应用，提供商品档案、售后记录、购物凭证、任务中心、消息通知和 AI 助手等功能。

项目采用前后端分离架构，以真实业务数据和业务操作为核心，不是单纯的 AI 聊天 Demo。

核心设计思路：

- 使用大模型理解用户的自然语言输入，提取结构化业务信息。
- 通过 Pydantic 对模型输出进行数据校验。
- 采用用户确认机制，避免 AI 提取结果未经确认直接写入正式业务数据。
- 使用 LangGraph 编排 AI 自然语言业务查询流程。
- 通过受控 Tool Calling 访问业务数据库。
- 使用任务与通知机制管理售后期限及用户待办事项。

## 2. 核心功能

### 2.1 用户认证与个人中心

- 用户注册、登录和退出登录。
- JWT 身份认证。
- 登录状态恢复。
- 当前登录用户的数据隔离。
- 个人资料管理及头像相关功能。

### 2.2 售后记录管理

- 售后记录新增、查询、编辑和删除。
- 管理商品名称、购买平台、购买日期、退货期限、保修期限和备注。
- 支持关键词搜索、状态筛选、期限筛选。
- 支持排序、分页。
- 展示即将到期和已经过期的售后事项。
- 售后记录与商品档案关联。

### 2.3 AI 自然语言信息提取

用户可以通过自然语言描述购物信息：

```text
昨天在京东买了无线耳机，七天内可以退，保修一年。
```

系统通过大模型识别用户输入，并提取对应的业务字段。

处理流程：

```text
用户自然语言输入
        ↓
意图识别
        ↓
大模型提取结构化信息
        ↓
JSON 数据解析
        ↓
Pydantic Schema 校验
        ↓
生成待确认候选记录
        ↓
用户确认或修改
        ↓
保存正式售后记录
```

设计特点：

- 使用 Prompt Engineering 约束模型输出。
- 对模型返回内容进行结构化解析。
- 使用 Pydantic 校验字段类型和数据格式。
- 待确认记录与正式售后记录分离。
- 支持用户确认、修改和取消操作。
- 不允许未经用户确认的提取结果直接写入正式业务数据。

### 2.4 商品档案管理

- 商品档案新增、查询、编辑和删除。
- 管理商品名称、品牌、型号、分类、购买价格、购买日期和购买渠道。
- 支持搜索、分类筛选、排序和分页。
- 商品可以关联售后记录及购物凭证。

### 2.5 购物凭证管理

- 支持 JPG、JPEG、PNG、WEBP 和 PDF 文件。
- 购物凭证上传、查询、预览、下载和删除。
- 支持凭证与商品关联或解除关联。
- 校验文件扩展名、MIME 类型、实际文件内容和大小。
- 使用服务端生成的文件存储名称，避免文件重名覆盖。
- 对文件访问和删除进行用户权限校验。

### 2.6 任务中心与自动任务同步

任务中心将售后业务事实与用户实际需要执行的行动分离管理。

支持：

- 手动创建和管理任务。
- 任务状态管理：待处理、进行中、已完成、已取消。
- 任务优先级管理。
- 计划执行时间和提醒时间管理。
- 商品与售后记录关联。
- 关键词搜索、状态筛选、优先级筛选和分页。
- 任务统计与逾期任务统计。

**售后期限自动同步：**

系统根据售后记录中的退货期限和保修期限生成对应的系统任务。

同步逻辑：

```text
售后记录新增或更新
        ↓
读取退货期限、保修期限
        ↓
生成对应系统任务
        ↓
通过 source_key 防止重复创建
        ↓
期限发生变化时同步任务
        ↓
期限清空或售后完成时取消未完成任务
```

任务与售后记录分离存储，通过关联字段建立业务关系。

### 2.7 消息通知

- 售后期限提醒。
- 任务提醒通知。
- 统一展示售后通知和任务通知。
- 通知已读状态管理。
- 任务提醒时间或任务状态发生变化时处理对应的未读通知。

### 2.8 AI 助手与 LangGraph 自然语言业务查询

项目将 AI 助手作为业务交互入口，而不仅仅是普通聊天窗口。

用户可以使用自然语言查询自己的业务数据，例如：

```text
最近有哪些售后即将到期？

帮我查询最近添加的商品。

我还有哪些未完成任务？

帮我查询某个商品的售后进度。
```

采用 LangGraph 构建 Agent 查询工作流。

```text
用户自然语言问题
        ↓
ChatService 意图分流
        ↓
LangGraph Agent
        ↓
识别查询需求
        ↓
选择对应业务 Tool
        ↓
ToolNode 执行工具
        ↓
Repository 查询 PostgreSQL
        ↓
返回业务数据
        ↓
LLM 整理自然语言回答
```

安全设计：

- 使用 LangGraph StateGraph 编排 Agent 工作流。
- 使用 Tool Calling 选择业务查询工具。
- 通过 Tool Registry 组织可调用的业务工具。
- 不允许 LLM 直接生成或执行任意 SQL。
- 通过 Pydantic Schema 约束查询参数。
- 当前登录用户 ID 由服务端注入工具上下文。
- 查询操作复用现有 Repository。
- 限制查询范围，避免跨用户读取业务数据。

当前已具备 LangGraph 查询工作流及聊天业务分流接入基础，查询能力仍需继续完善和验证。

## 3. 技术栈

| 技术领域 | 使用技术 |
|---|---|
| 后端开发 | Python、FastAPI |
| 数据校验 | Pydantic |
| ORM | SQLAlchemy |
| 数据库 | PostgreSQL |
| 数据库迁移 | Alembic |
| 身份认证 | JWT |
| 前端开发 | React 19、Vite 6 |
| 大模型接入 | Qwen、DashScope 兼容接口 |
| AI 应用框架 | LangChain、LangGraph |
| AI 技术 | Prompt Engineering、结构化输出、Agent、Tool Calling |
| 向量与检索 | Embedding、RAG 基础实践 |
| 定时任务 | APScheduler |
| 接口通信 | RESTful API、SSE |
| 工程化 | Git、GitHub、Docker 基础实践 |

## 4. 系统架构

项目采用前后端分离及分层架构。


### 4.1 后端分层设计

```text
API Router
    ↓
Service
    ↓
Repository
    ↓
Database
```

- Router：处理 HTTP 请求、参数校验及依赖注入。
- Service：组织业务流程和业务规则。
- Repository：封装数据库查询与写入。
- Schema：定义请求参数、数据校验和响应结构。
- ORM Model：定义数据库表结构。

### 4.2 数据库设计

主要业务数据模型：

- User：用户信息。
- MessageRecord：聊天消息。
- Product：商品档案。
- ProductCred：购物凭证。
- AftercareRecord：售后记录。
- PendingAftercareRecord：待确认售后记录。
- NotificationRecord：售后通知。
- Task：用户任务。
- TaskNotificationRecord：任务通知。

主要关联关系：

```text
User
 ├── Product
 │    ├── ProductCred
 │    └── AftercareRecord
 │
 ├── Task
 ├── NotificationRecord
 └── MessageRecord

AftercareRecord
 └── Task
```

使用 SQLAlchemy 管理 ORM，通过 Alembic 管理数据库结构迁移。

### 4.3 用户数据隔离

- 使用 JWT 认证当前登录用户。
- 后端从认证上下文获取 user_id。
- 查询和修改业务数据时同时校验数据归属。
- AI 查询工具由服务端注入当前用户 ID。
- 不信任前端或大模型直接提供的用户身份。

### 4.4 AI 输出校验与安全写入

AI 提取采用：

```text
LLM 输出
   ↓
JSON 解析
   ↓
Pydantic 校验
   ↓
候选记录
   ↓
用户确认
   ↓
数据库正式保存
```

通过人工确认环节降低模型输出错误直接影响业务数据的风险。

### 4.5 文件上传安全

购物凭证文件处理包括：

- 文件扩展名检查。
- MIME 类型检查。
- 文件实际内容校验。
- 文件大小限制。
- 随机化存储名称。
- 文件路径校验。
- 用户数据归属校验。

### 4.6 日志与请求追踪

- 通过中间件为请求生成 Trace ID。
- 在响应头和接口响应中返回请求追踪标识。
- 记录请求处理日志。
- 使用统一异常处理机制返回错误信息。
- 对模型调用及接口异常进行日志记录。
- 使用日志文件轮转管理本地日志。

## 5. 项目目录

```text
little-aftercare/
├── app/
│   ├── api/                 # FastAPI 路由
│   ├── core/                # 配置、依赖、日志、生命周期
│   ├── db/                  # 数据库、ORM、Repository
│   ├── schemas/             # Pydantic 数据模型
│   ├── services/            # 业务 Service 与 AI 处理逻辑
│   ├── graphs/              # LangGraph 工作流
│   ├── tools/               # Agent 业务工具
│   ├── middleware/          # 请求中间件
│   ├── chat_service.py      # 聊天与业务意图分流
│   ├── llm_client.py        # 大模型客户端
│   └── seession_store.py    # 会话存储
│
├── frontend/
│   ├── src/
│   │   ├── api/             # 前端接口封装
│   │   ├── components/      # 公共组件及 AI 助手
│   │   ├── pages/           # 业务页面
│   │   ├── styles/          # 页面样式
│   │   ├── App.jsx          # 前端应用入口
│   │   └── api.js           # API 请求封装
│   └── package.json
│
├── alembic/                 # 数据库迁移
├── evals/                   # AI 评测相关
├── scripts/                 # 辅助脚本
├── logs/                    # 本地日志
├── main.py                  # FastAPI 启动入口
└── README.md
```

## 6. 本地运行

### 6.1 环境要求

- Python 3.10+
- Node.js
- npm
- PostgreSQL
- Docker Desktop（按项目数据库配置使用）
- DashScope API Key
- 视觉模型服务 API 配置


### 6.2 启动数据库

如果使用项目配置的 Docker Compose：

```powershell
docker compose up -d
```

### 6.4 启动后端

```powershell
# 激活虚拟环境
.venv\Scripts\activate

# 执行数据库迁移
alembic upgrade head

# 启动 FastAPI
uvicorn main:app --reload
```

接口文档：

```text
http://127.0.0.1:8000/docs
```

健康检查：

```text
http://127.0.0.1:8000/health
```

### 6.5 启动前端

```powershell
cd frontend

npm install

npm run dev
```

前端开发服务器使用 Vite。

如需调整后端 API 地址，配置：

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

### 后续开发重点

1. 完善 LangGraph 自然语言业务查询，增加异常处理、查询结果验证及多轮交互。
2. 实现商品图片、购物凭证的视觉信息提取与结构化识别。
3. 构建 AI 售后管家 Agent，实现售后事项分析和任务辅助。
4. 补充后端 API、数据库业务逻辑及 AI 工作流自动化测试。
5. 完善前端交互、响应式布局和异常状态展示。

## 7. 项目亮点

### 7.1 真实业务场景与完整业务闭环

围绕商品、售后记录、购物凭证、任务及通知构建实际业务系统，实现前后端交互和数据库持久化，而不是简单的 AI 对话演示。

### 7.2 大模型结构化信息提取

结合 Prompt Engineering、JSON 解析和 Pydantic 校验，将自然语言转化为结构化业务数据，并设计人工确认机制控制数据写入。

### 7.3 LangGraph Agent 工作流

使用 StateGraph、Agent Node、ToolNode 和条件路由组织自然语言业务查询流程，使模型能够根据用户问题选择对应业务工具。

### 7.4 Tool Calling 与数据安全

通过受控业务工具访问数据库，复用 Repository 查询逻辑，限制模型直接操作数据库的能力，并在服务端执行用户权限校验。

### 7.5 业务任务自动化

将售后期限与任务中心关联，通过 source_key、数据库唯一约束和任务同步逻辑，处理系统任务的创建、更新、取消及重复生成问题。

### 7.6 后端工程化设计

采用 Router、Service、Repository 分层结构，结合 SQLAlchemy、Alembic、JWT、统一异常处理和 Trace ID 请求追踪，提高代码可维护性和问题定位能力。

### 7.7 前后端完整应用

React + Vite 构建业务前端，覆盖售后管理、商品档案、购物凭证、任务中心、通知中心、个人中心和 AI 助手等功能。

---

## 8. 项目说明

本项目为个人独立开发的 AI 大模型应用实践项目，持续迭代中。

项目 GitHub：

https://github.com/DaHoney02/little-aftercare
