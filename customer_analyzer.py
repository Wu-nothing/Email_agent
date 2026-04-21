# customer_analyzer.py
import json
import re
from openai import OpenAI
from config import SILICONFLOW_API_KEY, SILICONFLOW_BASE_URL, SILICONFLOW_MODEL

client = OpenAI(
    api_key=SILICONFLOW_API_KEY,
    base_url=SILICONFLOW_BASE_URL,
)

def extract_customer_info(sender: str) -> tuple:
    match = re.search(r'<(.+?)>', sender)
    if match:
        email = match.group(1)
        name = sender.split('<')[0].strip()
    else:
        email = sender
        name = email.split('@')[0]
    return email, name

def analyze_customer_from_email(subject: str, sender: str, body: str, summary: str) -> dict:
    prompt = f"""你是一个客户分析助手。从以下邮件中提取该客户的**稳定特征**，不要提取临时任务或一次性要求。
输出 JSON 格式，不要输出其他内容。
字段：
- identity: 字符串，客户的职位、公司、角色，例如“XX学校副校长”、“XX科技采购经理”。如果没有明确信息，写“未知”。
- key_points: 字符串列表，每条不超过20字，提取**长期关注点**（如经常讨论的产品、业务领域、管理风格），不要包含具体的时间、截止日期、一次性行动。最多5条。
- preferences: 字典，键值对，例如 {{"沟通方式": "邮件", "响应速度": "慢", "语言风格": "正式"}}，最多3个键。
- subtype: 字符串，从 ["合作伙伴", "潜在客户", "供应商", "决策者", "普通"] 中选择一个。根据邮件内容和发件人特征判断。
- recent_tasks: 字符串列表，记录本次邮件中提到的临时待办事项（如“安排现场”、“提交报表”），不存入长期画像，仅用于参考。

邮件信息：
发件人：{sender}
主题：{subject}
正文摘要：{summary}
正文片段：{body[:1000]}
"""
    try:
        response = client.chat.completions.create(
            model=SILICONFLOW_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=500,
        )
        content = response.choices[0].message.content.strip()
        content = re.sub(r"```json\s*|\s*```", "", content)
        data = json.loads(content)
        return {
            "key_points": data.get("key_points", []),
            "preferences": data.get("preferences", {}),
            "identity": data.get("identity", "未知"),
            "subtype": data.get("subtype", "普通"),
            "recent_tasks": data.get("recent_tasks", [])
        }
    except Exception as e:
        print(f"客户分析失败: {e}")
        return {"key_points": [], "preferences": {}, "identity": "未知", "subtype": "普通", "recent_tasks": []}