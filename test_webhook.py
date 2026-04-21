from config import FEISHU_WEBHOOK 
import requests
webhook = FEISHU_WEBHOOK 
payload = {"msg_type": "text", "content": {"text": "测试消息"}}
resp = requests.post(webhook, json=payload)
print(resp.status_code, resp.text)