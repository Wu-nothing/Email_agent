# Email Agent - 智能邮件助手

基于大语言模型的个人邮箱智能体，自动处理邮件、生成简报、同步待办，并构建客户画像与产品知识库。

## ✨ 功能特性

### 📬 邮件智能处理
- 自动拉取未读邮件（支持 IMAP 协议，已适配 126/163 邮箱 ID 认证）
- AI 分析每封邮件：分类（要处理/需要看/待办/忽略）、摘要（150字以内）、需操作动作、截止时间、待办事项
- 生成三种回复模板（正式、轻松、简短），支持 Web 手动发送并添加附件

### 👥 客户画像系统
- 自动提取客户身份（职位、公司、角色）、长期关注点、沟通偏好
- 累积积分 + 衰减机制动态评估客户重要程度（积分越高越重要）
- 支持手动配置 VIP 客户，积分阈值自动升级/降级
- 历史建议自动生成，融入每日简报

### 📚 产品知识库 RAG
- 支持上传产品文档（.txt, .pdf, .docx），自动分块并向量化存储
- 客户询问产品价格、规格等信息时，自动检索知识库并生成个性化回复
- 提供文档列表管理，支持删除已上传文档（带确认警告）

### 📊 飞书集成与通知
- 每日定时推送富文本简报至飞书群，按分类展示邮件摘要、需操作、截止时间、客户历史建议
- 自动提取待办事项并同步至飞书日历，形成任务闭环

### 🌐 Web 管理界面
- 自然语言搜索历史邮件（混合检索：向量 + BM25 关键词）
- 客户画像列表展示（身份、画像、重要程度、邮件数、最后联系）
- 待回复邮件列表，支持一键发送 AI 生成的回复（可附带附件）
- 广告过滤规则只读展示
- 产品知识库管理：上传、列表、删除文档

### 🛡️ 前置过滤与成本优化
- 内置广告/垃圾邮件前置过滤规则（域名、主题、正文关键词）
- 命中规则的邮件直接标记“忽略”，不调用 LLM，节省 API 费用

### 💾 数据持久化与语义搜索
- SQLite 存储邮件向量、客户画像、待回复记录、产品知识库
- 使用 Embedding 模型（BAAI/bge-large-zh-v1.5）实现余弦相似度语义搜索
- 混合检索（向量 + BM25）提升搜索准确度

### ⏱️ 实时监听（轮询模式）
- 由于网易个人邮箱不支持 IMAP IDLE，采用后台轮询（默认 60 秒）检查新邮件
- Web 界面提供开关控制轮询启停，新邮件处理后自动刷新简报和客户列表

## 🛠️ 技术栈

- **后端**：Python 3.14+, FastAPI, Uvicorn
- **AI 模型**：硅基流动 API（DeepSeek-V3 / Qwen2.5-7B-Instruct）, Embedding 模型
- **邮件协议**：IMAP, SMTP
- **数据库**：SQLite
- **通知集成**：飞书机器人 Webhook, 飞书日历 API
- **前端**：HTML5, Bootstrap 5, JavaScript (Fetch API)
- **依赖管理**：uv
- **文档解析**：pdfplumber, python-docx
- **混合检索**：rank-bm25, jieba

## 📦 安装与配置

### 1. 克隆项目
```bash
git clone <your-repo-url>
cd email_agent
```

### 2. 安装依赖（使用 uv）
```bash
uv add openai requests imapclient fastapi uvicorn jinja2 rank-bm25 jieba pdfplumber python-docx python-multipart
```
或使用 pip：`pip install -r requirements.txt`

### 3. 修改配置文件 `config.py`

必须配置：
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASS`（邮箱 IMAP 授权码）
- `SILICONFLOW_API_KEY`（硅基流动 API Key）
- `FEISHU_WEBHOOK`（飞书群机器人 Webhook）

可选配置：
- `FEISHU_APP_ID`, `FEISHU_APP_SECRET`（飞书日历同步）
- `VIP_EMAILS`（手动重要客户列表）
- `IMPORTANT_THRESHOLD`, `NORMAL_THRESHOLD`（积分阈值）
- `ENABLE_SEMANTIC_SEARCH`（是否启用向量搜索，默认 True）

### 4. 初始化数据库
首次运行会自动创建 SQLite 数据库文件 `email_agent.db`。

### 5. 运行主程序（定时拉取与推送）
```bash
uv run python main.py
```

### 6. 启动 Web 管理界面
```bash
uv run python web_server.py
```
访问 `http://localhost:8000` 使用管理界面。Web 服务启动后默认开启轮询监听（每 60 秒检查新邮件）。

### 7. 设置定时任务（可选，若关闭轮询可改用 cron）
**Linux/macOS (crontab)**：
```bash
0 9,18 * * * cd /path/to/email_agent && uv run python main.py >> /tmp/email_agent.log 2>&1
```
**Windows**：使用任务计划程序。

## 📁 项目结构

```
email_agent/
├── config.py                # 所有配置
├── database.py              # SQLite 数据库操作
├── email_fetcher.py         # 邮件拉取与解析（网易 ID 认证）
├── ai_analyzer.py           # LLM 分析邮件
├── customer_analyzer.py     # 客户画像分析
├── knowledge_base.py        # 产品知识库 RAG
├── feishu_client.py         # 飞书推送与日历同步
├── main.py                  # 主流程（拉取→分析→推送→日历）
├── web_server.py            # Web 管理服务
├── prompts.py               # LLM Prompt 模板
├── spam_filter.py           # 广告/垃圾前置过滤
├── semantic_search.py       # 向量语义搜索 + 混合检索
├── templates/
│   └── index.html           # Web 管理前端页面
└── requirements.txt         # 依赖列表
```

## 🚀 使用说明

### 每日自动简报
- 默认 Web 服务启动后自动轮询（每 60 秒），检测到新邮件立即处理并推送简报。
- 也可以关闭轮询，使用 cron 定时运行 `main.py`。

### Web 管理界面功能
- **搜索**：输入自然语言查询历史邮件（支持混合检索，结果更精准）。
- **客户画像**：查看所有客户的邮箱、姓名、身份、画像、重要程度、邮件数、最后联系时间。
- **待回复邮件**：查看 AI 生成的回复草稿，可先选择附件再点击发送。
- **广告规则**：查看当前配置的过滤关键词（只读）。
- **产品知识库**：上传产品文档（.txt, .pdf, .docx），管理文档列表，支持删除。

### 手动运行一次
```bash
uv run python main.py
```

## ⚙️ 配置示例

```python
# 邮箱配置
EMAIL_HOST = "imap.126.com"
EMAIL_PORT = 993
EMAIL_USER = "yourname@126.com"
EMAIL_PASS = "your_authorization_code"

# 硅基流动
SILICONFLOW_API_KEY = "sk-xxxxxxxx"
SILICONFLOW_MODEL = "deepseek-ai/DeepSeek-V3"

# 飞书机器人
FEISHU_WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/xxxxx"

# 飞书日历（可选）
FEISHU_APP_ID = "cli_xxxxx"
FEISHU_APP_SECRET = "xxxxx"

# VIP 客户
VIP_EMAILS = ["boss@company.com"]

# 积分参数
IMPORTANT_THRESHOLD = 5
NORMAL_THRESHOLD = 2
MAX_SCORE = 10
SCORE_DECAY_DAYS = 15
DECAY_FACTOR = 0.7
```

## ❗ 注意事项

- 网易邮箱需开启 IMAP 服务并使用授权码登录，代码中已实现 ID 命令认证。
- 飞书群机器人安全设置需包含关键词 `邮件简报`，否则消息会被拦截。
- 首次运行会处理所有未读邮件，建议先将历史邮件标记为已读，再运行程序。
- 向量搜索需要硅基流动账户支持 `BAAI/bge-large-zh-v1.5` 模型。
- 网易个人邮箱不支持 IMAP IDLE，项目已采用轮询模式代替实时监听。

## 📄 许可证

MIT

## 🤝 贡献

欢迎提交 Issue 和 Pull Request。

---

**项目亮点**：AI Agent 全自动处理邮件、客户画像动态更新、产品知识库 RAG 智能回复、飞书集成闭环、Web 管理界面，日均节省 30 分钟邮箱查阅时间。