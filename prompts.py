# prompts.py
def get_analysis_prompt(sender: str, subject: str, body: str) -> str:
    """返回分析邮件的完整 prompt"""
    return f"""你是一个邮件助手。分析以下邮件，输出 JSON 格式，不要输出任何其他内容。
字段说明：
- category: 从 ["要处理", "需要看", "待办", "忽略"] 中选择一个。
- summary: 用中文详细总结邮件核心内容，150字以内。必须包含：发件人意图、关键信息（如时间、金额、产品名）、需要用户做什么（如有）。
- action_needed: 用户需要为此邮件做什么具体动作，如果没有则写 "无"。
- deadline: 如果有明确截止时间（日期或时间），提取出来，格式 YYYY-MM-DD 或 HH:MM，没有则写 "无"。
- todo_text: 如果邮件中包含需要用户完成的待办事项，请完整写出来；没有则写 "无"。
- reply_templates: 一个对象，包含三个回复模板（formal, casual, short），用中文撰写，适合回复此邮件的场景。
    - formal: 正式、礼貌的回复
    - casual: 轻松、友好的回复
    - short: 简短、高效的回复
- is_product_inquiry: 布尔值，true 表示客户在询问产品相关信息（价格、规格、库存等），false 表示其他。

示例1：
邮件：发件人：张三 <zhangsan@xx.com>，主题：请审批预算，正文：王总，请审批Q3市场预算，截止本周五。谢谢！
输出：
{{
    "category": "要处理",
    "summary": "【审批】张三请求审批Q3市场预算，截止本周五。",
    "action_needed": "审批预算",
    "deadline": "2026-04-18",
    "todo_text": "审批Q3市场预算",
    "reply_templates": {{
        "formal": "张经理，已收到预算申请，我会尽快审批。",
        "casual": "收到，我看一下哈。",
        "short": "收到。"
    }},
    "is_product_inquiry": false
}}

示例2：
邮件：发件人：李四 <lisi@xx.com>，主题：询价，正文：请问你们A产品的价格是多少？有没有现货？
输出：
{{
    "category": "要处理",
    "summary": "客户李四询问A产品价格及现货情况。",
    "action_needed": "回复报价",
    "deadline": "无",
    "todo_text": "回复A产品价格及库存",
    "reply_templates": {{
        "formal": "尊敬的李四，您好！A产品价格为XX元/件，目前有现货。",
        "casual": "您好，A产品价格是XX元，有现货的。",
        "short": "A产品XX元，有现货。"
    }},
    "is_product_inquiry": true
}}

邮件信息：
发件人：{sender}
主题：{subject}
正文：{body[:2000]}
"""