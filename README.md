# 小事后援（Little Aftercare）

> 基于 Python、FastAPI、React 和 LangGraph 构建的 AI 购物售后管理应用，帮助用户统一管理商品档案、购物凭证、售后期限和待办事项。

## 1. 项目介绍

购物订单、退货期限、保修日期和购物凭证通常分散在不同平台，容易遗漏重要的售后信息。

**小事后援（Little Aftercare）** 是一个围绕个人购物售后场景开发的 AI 应用，采用前后端分离架构，以真实业务数据管理为核心，通过大模型辅助信息提取、自然语言查询和售后事项分析。

核心设计：

- 通过大模型将自然语言和图片信息转换为结构化数据。
- 使用 Pydantic 校验模型输出。
- 通过用户确认机制控制正式业务数据写入。
- 使用 LangGraph 编排自然语言业务查询。
- 通过受控 Tool Calling 查询当前用户的业务数据。
- 根据售后期限同步任务，并通过通知机制提醒用户。

## 2. 核心功能

### 用户认证与个人中心
- 用户注册、登录、退出及 JWT 身份认证。
- 个人资料、头像和密码管理。
- 当前用户业务数据隔离。
- 登录注册频率限制及 Token 版本撤销机制。

### 商品与购物凭证
- 商品档案新增、查询、编辑、删除。
- 商品搜索、分类筛选、排序和分页。
- 支持 JPG、JPEG、PNG、WEBP、PDF 凭证上传。
- 凭证预览、下载、删除及商品关联管理。
- 文件格式、文件大小、文件内容特征和访问权限校验。

### 售后记录管理
- 售后记录新增、查询、编辑和删除。
- 管理购买日期、退货期限、保修期限和备注。
- 支持关键词搜索、状态筛选、期限筛选和分页。
- 展示即将到期及已过期的售后事项。

### 任务与通知
- 手动创建和管理任务。
- 支持任务状态、优先级、执行时间及提醒时间管理。
- 根据售后期限自动生成系统任务。
- 使用稳定 `source_key` 和数据库约束降低重复任务风险。
- 任务状态变化时同步处理相关提醒。
- 支持站内通知和已读状态管理。

### AI 信息提取与图片识别
- 从自然语言中提取售后信息。
- 通过视觉模型识别商品照片、订单截图和购物小票。
- 使用结构化 Schema 校验模型输出。
- 返回候选信息，由用户核对后再保存。
- 图片识别不直接创建正式商品记录。

### AI 助手与自然语言查询
- 支持普通 AI 对话。
- 使用 LangGraph 编排业务查询工作流。
- 通过 Tool Calling 查询商品、售后记录和任务。
- 查询工具由服务端绑定当前用户 ID。
- 不允许模型直接生成或执行任意 SQL。

### AI 售后建议
- 在商品详情场景生成售后风险分析和行动建议。
- 结合商品、售后记录、凭证和现有任务分析。
- 生成待确认事项，避免未经用户确认直接创建任务。
- 确认后的任务复用现有任务管理模块。

## 3. 技术栈

| 技术领域 | 技术 |
|---|---|
| 前端 | React 19、Vite 6、JavaScript |
| 后端 | Python、FastAPI |
| 数据校验 | Pydantic |
| ORM | SQLAlchemy |
| 数据库 | PostgreSQL |
| 数据库迁移 | Alembic |
| 身份认证 | JWT、Argon2 |
| 大模型接入 | Qwen、OpenAI 兼容接口 |
| AI 应用框架 | LangChain、LangGraph |
| AI 技术 | Prompt Engineering、结构化输出、Agent、Tool Calling |
| 定时任务 | APScheduler |
| 接口通信 | RESTful API、SSE |
| 工程化 | Git、GitHub、Docker 基础实践 |

## 4. 系统架构

项目采用前后端分离和后端分层设计。

```text
React + Vite
     |
     | HTTP / SSE
     v
FastAPI Router
     |
     v
Service
  |       |
  |       +---- AI Service / LangGraph
  |
  v
Repository
     |
     v
SQLAlchemy
     |
     v
PostgreSQL
```

主要模块职责：

- **Router**：处理 HTTP 请求、参数校验和依赖注入。
- **Service**：组织业务流程和业务规则。
- **Repository**：封装数据库查询与写入。
- **Schema**：定义请求参数、数据校验和响应结构。
- **AI Service / Graph**：处理模型调用、结构化提取和业务查询工作流。

### 数据安全设计

- 使用 JWT 获取当前登录用户身份。
- 业务查询和修改均执行用户归属校验。
- AI 查询工具由服务端绑定用户 ID。
- 文件访问通过用户权限校验。
- AI 输出经过结构化校验和用户确认后再写入业务数据。
- 使用统一异常处理和 Trace ID 辅助问题定位。

## 5. 项目目录

```text
little-aftercare/
├── app/
│   ├── api/             # FastAPI 路由
│   ├── core/            # 配置、认证、日志、生命周期
│   ├── db/              # 数据库、ORM、Repository
│   ├── schemas/         # Pydantic 数据模型
│   ├── services/        # 业务及 AI 服务
│   ├── graphs/          # LangGraph 工作流
│   ├── tools/           # AI 业务工具
│   ├── middleware/      # 请求中间件
│   └── chat_service.py  # 聊天与业务意图分流
│
├── frontend/
│   └── src/
│       ├── api/         # 接口封装
│       ├── components/  # 公共组件
│       ├── pages/       # 业务页面
│       └── styles/      # 页面样式
│
├── alembic/             # 数据库迁移
├── tests/               # 自动化测试
├── scripts/             # 辅助脚本
├── main.py              # FastAPI 启动入口
└── README.md
```

## 6. 本地运行

### 环境要求

- Python 3.10+
- Node.js、npm
- PostgreSQL
- Docker Desktop（按项目数据库配置使用）
- 大模型服务 API Key
- 视觉模型服务 API Key 和接口地址

### 配置环境变量

在项目根目录创建 `.env`，根据实际配置填写：

```env
DEBUG=true

DASHSCOPE_API_KEY=your_dashscope_api_key
VISION_API_KEY=your_vision_api_key
VISION_BASE_URL=your_vision_base_url

POSTGRES_USER=aftercare_app
POSTGRES_PASSWORD=your_database_password
POSTGRES_DB=little_aftercare
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5433

JWT_SECRET_KEY=your_random_secret_key
```

生产环境需要使用独立的密钥和数据库密码，并关闭 DEBUG、配置实际前端来源白名单。

### 启动数据库

```powershell
docker compose up -d
```

### 启动后端

```powershell
.venv\Scripts\activate

alembic upgrade head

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

### 启动前端

```powershell
cd frontend

npm install
npm run dev
```

后端 API 地址可通过 `VITE_API_BASE_URL` 配置。

## 7. 测试与验证

后端测试：

```powershell
pytest -q
```

前端构建：

```powershell
cd frontend
npm run build
```

建议重点验证：

- 用户认证与跨用户数据隔离。
- 商品、凭证、售后记录及任务之间的关联。
- 售后期限同步和任务提醒幂等性。
- AI 提取结果校验及用户确认流程。
- LangGraph 工具调用和异常处理。

## 8. 项目亮点

1. **真实业务场景**：围绕商品、凭证、售后、任务和通知构建完整的前后端应用。
2. **大模型结构化提取**：结合 Prompt Engineering、JSON 解析和 Pydantic 校验，将非结构化信息转换为业务数据。
3. **LangGraph 工作流**：使用 StateGraph、Agent Node、ToolNode 和条件路由组织自然语言查询。
4. **受控 Tool Calling**：通过服务端绑定用户身份和业务工具访问数据，避免模型直接操作数据库。
5. **业务自动化**：通过稳定业务标识和任务同步逻辑管理售后期限及提醒。
6. **工程化实践**：采用 Router、Service、Repository 分层，结合 JWT、SQLAlchemy、Alembic、统一异常和 Trace ID。

## 9. 项目说明

本项目为个人独立开发的 AI 大模型应用实践项目，持续迭代中。

GitHub：[DaHoney02/little-aftercare](https://github.com/DaHoney02/little-aftercare)
