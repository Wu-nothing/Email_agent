# config.example.py
# ========== 请根据实际情况修改 ==========
# 复制此文件为 config.py 并填写真实信息

# 邮箱 IMAP 配置
EMAIL_HOST = "imap.126.com"          # 例如 imap.qq.com, imap.163.com
EMAIL_PORT = 993
EMAIL_USER = "your_email@example.com"
EMAIL_PASS = "your_authorization_code"   # 授权码，不是登录密码

# 硅基流动 API（兼容 OpenAI）
SILICONFLOW_API_KEY = "sk-your-siliconflow-api-key"
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn/v1"
SILICONFLOW_MODEL = "deepseek-ai/DeepSeek-V3"   # 或 "Qwen/Qwen2.5-7B-Instruct"

# 飞书机器人 webhook（群机器人）
FEISHU_WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/your-webhook-id"

# 飞书日历（如需自动创建待办日程）
FEISHU_APP_ID = "cli_your_app_id"        # 自建应用 App ID
FEISHU_APP_SECRET = "your_app_secret"
FEISHU_CALENDAR_ID = "primary"      # 日历 ID

# 本地数据库路径
DB_PATH = "email_agent.db"

# 是否启用向量语义搜索（需要 embedding 模型支持）
ENABLE_SEMANTIC_SEARCH = True
# 硅基流动支持的 embedding 模型
EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"

# ========== SMTP 邮件发送配置（用于自动回复） ==========
SMTP_HOST = "smtp.126.com"      # 发件邮箱的 SMTP 服务器（与收件一致）
SMTP_PORT = 465                  # SSL 端口
SMTP_USER = "your_email@example.com"   # 发件邮箱（同收件）
SMTP_PASS = "your_authorization_code"  # 授权码（与 IMAP 授权码相同）

# ========== 累积积分参数 ==========

# 手动指定重要客户（邮箱或邮箱前缀，支持部分匹配）
VIP_EMAILS = [
    "vip@example.com",
    "boss@company.com",
    "@important.com",
]

IMPORTANT_THRESHOLD = 5      # 升级阈值（分数 ≥ 5 升级为重要客户）
NORMAL_THRESHOLD = 2         # 降级阈值（分数 ≤ 2 降级为普通客户）
MAX_SCORE = 10               # 积分上限
SCORE_DECAY_DAYS = 15        # 衰减周期（天数）
DECAY_FACTOR = 0.7           # 衰减因子

# 分数映射（为“忽略”增加负分）
CATEGORY_SCORE_MAP = {
    "要处理": 2,
    "需要看": 1,
    "待办": 1,
    "忽略": -0.5
}

# ========== 广告/垃圾邮件前置过滤规则 ==========
ENABLE_SPAM_FILTER = True  # 是否启用前置过滤

# 发件人域名黑名单（包含这些字符串的邮件将被忽略）
SPAM_DOMAINS = [
    "@ad.com",
    "@marketing.com",
    "@edm.com",
    "@newsletter.com",
    "@promo.com",
    "@unsubscribe.com",
]

# 主题关键词黑名单
SPAM_SUBJECT_KEYWORDS = [
    "优惠", "促销", "折扣", "秒杀", "免费", "红包", "优惠券",
    "退订", "unsubscribe", "广告", "营销", "推广", "点击领取"
]

# 正文关键词黑名单（仅检查前500字符）
SPAM_BODY_KEYWORDS = [
    "退订", "unsubscribe", "点击这里", "不再接收", "如果您不想收到"
]