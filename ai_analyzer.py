# ai_analyzer.py
import json
import re
from openai import OpenAI
from config import SILICONFLOW_API_KEY, SILICONFLOW_BASE_URL, SILICONFLOW_MODEL
from prompts import get_analysis_prompt

client = OpenAI(
    api_key=SILICONFLOW_API_KEY,
    base_url=SILICONFLOW_BASE_URL,
)

def analyze_email(subject: str, sender: str, body: str) -> dict:
    prompt = get_analysis_prompt(sender, subject, body)

    try:
        response = client.chat.completions.create(
            model=SILICONFLOW_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=1000,
        )
        content = response.choices[0].message.content.strip()
        content = re.sub(r"```json\s*|\s*```", "", content)
        data = json.loads(content)
        # 确保字段存在
        for key in ["category", "summary", "action_needed", "deadline", "todo_text"]:
            if key not in data:
                data[key] = "无"
        if "reply_templates" not in data:
            data["reply_templates"] = {
                "formal": "感谢您的邮件，我会尽快处理。",
                "casual": "收到，谢谢！",
                "short": "已阅，谢谢。"
            }
        # 确保 is_product_inquiry 字段存在
        if "is_product_inquiry" not in data:
            data["is_product_inquiry"] = False
        return data
    except Exception as e:
        print(f"AI 分析失败: {e}")
        return {
            "category": "需要看",
            "summary": subject[:100],
            "action_needed": "无",
            "deadline": "无",
            "todo_text": "无",
            "reply_templates": {
                "formal": "感谢您的邮件，我会尽快处理。",
                "casual": "收到，谢谢！",
                "short": "已阅，谢谢。"
            },
            "is_product_inquiry": False
        }

def get_embedding(text: str) -> list:
    from config import EMBEDDING_MODEL
    try:
        response = client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text,
        )
        return response.data[0].embedding
    except Exception as e:
        print(f"获取 embedding 失败: {e}")
        return []