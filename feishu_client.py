# feishu_client.py
import requests
from datetime import datetime, timedelta
from typing import Optional
from config import FEISHU_WEBHOOK, FEISHU_APP_ID, FEISHU_APP_SECRET, FEISHU_CALENDAR_ID

def get_tenant_token() -> Optional[str]:
    if not FEISHU_APP_ID or not FEISHU_APP_SECRET:
        return None
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("tenant_access_token")
    except:
        pass
    return None

def create_feishu_event(summary: str, start_time: datetime, end_time: datetime = None, description: str = ""):
    token = get_tenant_token()
    if not token:
        print("无法获取飞书 tenant token，跳过日历同步")
        return
    if end_time is None:
        end_time = start_time + timedelta(hours=1)
    start_str = start_time.isoformat(timespec='seconds') + "Z"
    end_str = end_time.isoformat(timespec='seconds') + "Z"
    url = f"https://open.feishu.cn/open-apis/calendar/v4/calendars/{FEISHU_CALENDAR_ID}/events"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "summary": summary,
        "description": description,
        "start_time": {"date_time": start_str, "time_zone": "Asia/Shanghai"},
        "end_time": {"date_time": end_str, "time_zone": "Asia/Shanghai"}
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        if resp.status_code == 200:
            print(f"日历事件创建成功: {summary}")
        else:
            print(f"创建日历事件失败: {resp.text}")
    except Exception as e:
        print(f"日历 API 异常: {e}")

def send_feishu_briefing(categories: dict, todos: list, total: int, ignored_count: int = 0):
    """
    发送简洁版简报（飞书富文本格式），支持显示历史建议和过滤统计
    """
    print(f"DEBUG: send_feishu_briefing called, total={total}, ignored={ignored_count}, webhook={FEISHU_WEBHOOK[:50]}")
    if not FEISHU_WEBHOOK:
        return

    date_str = datetime.now().strftime('%Y-%m-%d %H:%M')

    content = [
        [{"tag": "text", "text": f"邮件简报  {date_str}\n"}],
        [{"tag": "text", "text": "—————————————\n"}],
        [{"tag": "text", "text": f"共 {total} 封新邮件\n"}],
        [{"tag": "text", "text": f"已过滤不重要邮件：{ignored_count} 封\n\n"}]
    ]

    # 分类展示
    for cat_name, items in categories.items():
        if not items:
            continue
        content.append([{"tag": "text", "text": f"【{cat_name}】\n"}])
        content.append([{"tag": "text", "text": "—————————————\n"}])
        for idx, item in enumerate(items, 1):
            line = f"{idx}. {item['title']}\n"
            if item.get('summary'):
                line += f"   摘要：{item['summary']}\n"
            if item.get('action') and item['action'] != "无":
                line += f"   需操作：{item['action']}\n"
            if item.get('deadline') and item['deadline'] != "无":
                line += f"   截止：{item['deadline']}\n"
            if item.get('suggestion'):
                line += f"   {item['suggestion']}\n"
            line += "\n"
            content.append([{"tag": "text", "text": line}])

    # 待办汇总
    if todos:
        content.append([{"tag": "text", "text": "【待办汇总】\n"}])
        content.append([{"tag": "text", "text": "—————————————\n"}])
        for idx, todo in enumerate(todos, 1):
            line = f"{idx}. {todo['summary']}（来自：{todo['email_subject']}）\n\n"
            content.append([{"tag": "text", "text": line}])

    payload = {
        "msg_type": "post",
        "content": {
            "post": {
                "zh_cn": {
                    "title": f"邮件简报 {datetime.now().strftime('%Y-%m-%d')}",
                    "content": content
                }
            }
        }
    }
    try:
        resp = requests.post(FEISHU_WEBHOOK, json=payload, timeout=10)
        print(f"飞书响应: {resp.status_code}, {resp.text}")
        if resp.status_code != 200:
            print(f"飞书推送失败: {resp.text}")
    except Exception as e:
        print(f"飞书推送异常: {e}")