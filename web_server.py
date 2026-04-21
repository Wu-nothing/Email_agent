# web_server.py
import threading
import time
import uvicorn
import os
import shutil
import smtplib
from fastapi import FastAPI, File, UploadFile, Form
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from typing import Optional
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

from semantic_search import semantic_search
from database import (
    get_briefing_stats, get_all_customers, update_customer_vip,
    update_customer_category, update_customer_subtype, update_customer_identity,
    get_pending_replies, update_reply_status, update_reply_content,
    delete_pending_reply, get_knowledge_sources, delete_knowledge_by_source,
    add_pending_reply
)
from spam_filter import is_ignorable
from config import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS
from main import process_emails
from knowledge_base import load_document

app = FastAPI()
templates = Jinja2Templates(directory="templates")

class CustomerUpdate(BaseModel):
    is_vip: Optional[bool] = None
    category: Optional[str] = None
    subtype: Optional[str] = None
    identity: Optional[str] = None

# ==================== 轮询监听相关 ====================
_polling_thread = None
_polling_stop_event = threading.Event()
_polling_running = False
_new_mail_processed = False

def polling_worker(interval: int = 60):
    global _polling_running, _new_mail_processed
    while not _polling_stop_event.is_set():
        try:
            print("[轮询线程] 开始检查新邮件...")
            process_emails()
            _new_mail_processed = True
            print(f"[轮询线程] 检查完成，等待 {interval} 秒。")
        except Exception as e:
            print(f"[轮询线程] 执行出错: {e}")
        _polling_stop_event.wait(interval)
    _polling_running = False
    print("[轮询线程] 已停止。")

def start_polling(interval: int = 60):
    global _polling_thread, _polling_stop_event, _polling_running
    if _polling_running:
        return
    _polling_stop_event.clear()
    _polling_thread = threading.Thread(target=polling_worker, args=(interval,), daemon=True)
    _polling_thread.start()
    _polling_running = True
    print(f"[轮询线程] 已启动，间隔 {interval} 秒")

def stop_polling():
    global _polling_running
    if not _polling_running:
        return
    _polling_stop_event.set()
    _polling_running = False
    print("[轮询线程] 正在停止...")

# ==================== 页面路由 ====================
# 删除或注释掉这一行
# templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def index():
    with open("templates/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.get("/pending", response_class=HTMLResponse)
async def pending_page():
    with open("templates/pending.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.get("/done", response_class=HTMLResponse)
async def done_page():
    with open("templates/done.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

# ==================== API 路由 ====================
@app.get("/api/search")
async def search(q: str, top_k: int = 5):
    return {"results": semantic_search(q, top_k)}

@app.get("/api/briefing")
async def briefing(days: int = 7):
    return get_briefing_stats(days)

@app.get("/api/customers")
async def customers():
    return get_all_customers()

@app.put("/api/customers/{email}")
async def update_customer(email: str, data: CustomerUpdate):
    if data.is_vip is not None:
        update_customer_vip(email, data.is_vip)
    if data.category is not None:
        update_customer_category(email, data.category)
    if data.subtype is not None:
        update_customer_subtype(email, data.subtype)
    if data.identity is not None:
        update_customer_identity(email, data.identity)
    return {"status": "ok"}

@app.get("/api/spam_rules")
async def spam_rules():
    from config import SPAM_DOMAINS, SPAM_SUBJECT_KEYWORDS, SPAM_BODY_KEYWORDS
    return {
        "domains": SPAM_DOMAINS,
        "subject_keywords": SPAM_SUBJECT_KEYWORDS,
        "body_keywords": SPAM_BODY_KEYWORDS
    }

@app.get("/api/pending_replies")
async def get_pending(status: str = "pending"):
    return get_pending_replies(status)

@app.put("/api/reply_content/{reply_id}")
async def update_reply_content(reply_id: int, data: dict):
    new_subject = data.get("subject")
    new_content = data.get("content")
    if not new_content:
        return {"error": "内容为空"}
    from database import update_reply_subject_and_content
    update_reply_subject_and_content(reply_id, new_subject, new_content)
    return {"status": "ok"}


@app.put("/api/reply_status/{reply_id}")
async def update_status(reply_id: int, data: dict):
    new_status = data.get("status")
    if new_status not in ("pending", "processing", "done"):
        return {"error": "无效状态"}
    update_reply_status(reply_id, new_status)
    return {"status": "ok"}

@app.delete("/api/reply_delete/{reply_id}")
async def delete_reply(reply_id: int):
    # 先获取附件信息
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if reply and reply.get('attachments'):
        for att in reply['attachments']:
            file_path = os.path.join('attachments', att['stored_name'])
            if os.path.exists(file_path):
                os.remove(file_path)
    delete_pending_reply(reply_id)
    return {"status": "deleted"}

@app.post("/api/send_reply_with_attachment")
async def send_reply_with_attachment(
    reply_id: int = Form(...),
    attachment: UploadFile = File(None)
):
    from database import get_pending_replies, mark_reply_sent
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if not reply:
        return {"error": "记录不存在"}

    try:
        msg = MIMEMultipart()
        msg['From'] = SMTP_USER
        msg['To'] = reply['to_email']
        msg['Subject'] = Header(reply['subject'], 'utf-8')
        msg.attach(MIMEText(reply['reply_content'], 'plain', 'utf-8'))

        if attachment:
            content = await attachment.read()
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(content)
            encoders.encode_base64(part)
            # 使用 Header 编码中文文件名
            filename = Header(attachment.filename, 'utf-8').encode()
            part.add_header('Content-Disposition', 'attachment', filename=filename)
            msg.attach(part)

        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [reply['to_email']], msg.as_string())

        mark_reply_sent(reply_id)
        update_reply_status(reply_id, "done")
        return {"status": "sent"}
    except Exception as e:
        print(f"发送失败: {e}")
        return {"error": str(e)}


@app.get("/api/attachment/{reply_id}/{stored_name}")
async def download_attachment(reply_id: int, stored_name: str):
    safe_name = os.path.basename(stored_name)
    if safe_name != stored_name:
        return JSONResponse(status_code=400, content={"error": "非法文件名"})
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if not reply:
        return JSONResponse(status_code=404, content={"error": "记录不存在"})
    attachments = reply.get('attachments', [])
    for att in attachments:
        if att['stored_name'] == safe_name:
            file_path = os.path.join('attachments', safe_name)
            if os.path.exists(file_path):
                return FileResponse(file_path, filename=att['original_name'])
            else:
                return JSONResponse(status_code=404, content={"error": f"文件不存在: {safe_name}"})
    return JSONResponse(status_code=404, content={"error": "附件记录不存在"})


# ==================== 监听控制 API ====================
@app.get("/api/listener/status")
async def listener_status():
    return {"running": _polling_running}

@app.post("/api/listener/start")
async def listener_start():
    start_polling(interval=60)
    return {"status": "started"}

@app.post("/api/listener/stop")
async def listener_stop():
    stop_polling()
    return {"status": "stopped"}

@app.get("/api/listener/check_refresh")
async def check_refresh():
    global _new_mail_processed
    need_refresh = _new_mail_processed
    if need_refresh:
        _new_mail_processed = False
    return {"refresh": need_refresh}

@app.get("/api/pending_count")
async def pending_count():
    return {"count": len(get_pending_replies(status="pending"))}

# ==================== 产品知识库管理 API ====================
@app.post("/api/upload_knowledge")
async def upload_knowledge(file: UploadFile = File(...)):
    temp_dir = "temp_uploads"
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, file.filename)
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    try:
        # 处理文档（会同时保存原始文件到 product_docs）
        chunk_count = load_document(temp_path, save_copy=True)
        
        # 重要：将 product_knowledge 表中刚插入的记录的 source 字段从临时路径改为原始文件名
        import sqlite3
        from config import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE product_knowledge SET source = ? WHERE source = ?", (file.filename, temp_path))
        conn.commit()
        conn.close()
        
        # 记录到 knowledge_documents 表
        from database import add_knowledge_document
        add_knowledge_document(file.filename, os.path.join("product_docs", file.filename), chunk_count)
        return {"status": "success", "message": f"已加载 {file.filename}，共 {chunk_count} 个分块"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@app.get("/api/knowledge/list")
async def knowledge_list():
    return {"sources": get_knowledge_sources()}

@app.delete("/api/knowledge/delete")
async def knowledge_delete(source: str):
    # source 是文件名（因为前端传的是文件名）
    from database import delete_knowledge_by_source, delete_document_record
    # 删除向量数据
    delete_knowledge_by_source(source)
    # 删除文档记录
    delete_document_record(source)
    # 删除原始文件
    file_path = os.path.join("product_docs", source)
    if os.path.exists(file_path):
        os.remove(file_path)
    return {"status": "deleted"}

@app.get("/api/assistant/context/{reply_id}")
async def get_assistant_context(reply_id: int):
    from database import get_pending_replies, get_customer_profile, get_history_mails
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if not reply:
        return {"error": "记录不存在"}
    
    sender_email = reply['to_email']
    # 客户画像
    profile = get_customer_profile(sender_email)
    # 历史邮件（最近5封，排除当前）
    history = get_history_mails(sender_email, reply['msg_id'], limit=5)
    
    return {
        "current_mail": {
            "subject": reply['original_subject'],
            "body": reply['original_body'],
            "sender_name": reply.get('sender_name', ''),
            "sender_identity": reply.get('identity', '')
        },
        "customer_profile": {
            "key_points": profile.get('key_points', []) if profile else [],
            "preferences": profile.get('preferences', {}) if profile else {}
        },
        "history_mails": history,
        "current_reply": {
            "subject": reply['subject'],
            "content": reply['reply_content']
        }
    }


# ==================== AI 助手 API ====================

from openai import OpenAI
from config import SILICONFLOW_API_KEY, SILICONFLOW_BASE_URL, SILICONFLOW_MODEL
import json, re

assistant_client = OpenAI(api_key=SILICONFLOW_API_KEY, base_url=SILICONFLOW_BASE_URL)

@app.get("/api/assistant/context/{reply_id}")
async def get_assistant_context(reply_id: int):
    from database import get_pending_replies, get_customer_profile, get_history_mails
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if not reply:
        return {"error": "记录不存在"}
    
    sender_email = reply['to_email']
    profile = get_customer_profile(sender_email)
    history = get_history_mails(sender_email, reply['msg_id'], limit=5)
    
    return {
        "current_mail": {
            "subject": reply.get('original_subject', ''),
            "body": reply.get('original_body', ''),
            "sender_name": reply.get('sender_name', ''),
            "sender_identity": reply.get('identity', '')
        },
        "customer_profile": {
            "key_points": profile.get('key_points', []) if profile else [],
            "preferences": profile.get('preferences', {}) if profile else {}
        },
        "history_mails": history,
        "current_reply": {
            "subject": reply.get('subject', ''),
            "content": reply.get('reply_content', '')
        }
    }

@app.get("/api/briefing_stats")
async def briefing_stats():
    from database import get_briefing_stats_advanced
    return get_briefing_stats_advanced()

@app.post("/api/assistant/chat")
async def assistant_chat(data: dict):
    reply_id = data.get("reply_id")
    user_message = data.get("message")
    conversation_history = data.get("history", [])
    
    from database import get_pending_replies, get_customer_profile, get_history_mails
    replies = get_pending_replies(status=None)
    reply = next((r for r in replies if r['id'] == reply_id), None)
    if not reply:
        return {"error": "记录不存在"}
    
    sender_email = reply['to_email']
    profile = get_customer_profile(sender_email)
    history_mails = get_history_mails(sender_email, reply['msg_id'], limit=5)
    
    history_text = "\n".join([f"- {h['date']} {h['subject']}：{h['summary']}" for h in history_mails]) if history_mails else "无"
    system_prompt = f"""你是一个专业的邮件助手。用户正在回复一封邮件，你需要根据用户的要求生成回复草稿（包含主题和正文）。

当前邮件信息：
发件人：{reply.get('sender_name', '')}（{reply.get('identity', '')}）
主题：{reply.get('original_subject', '')}
正文：{reply.get('original_body', '')[:500]}

客户画像：
关注点：{', '.join(profile.get('key_points', [])) if profile else '无'}
偏好：{profile.get('preferences', {}) if profile else '无'}

历史邮件摘要（最近5封）：
{history_text}

当前回复草稿：
主题：{reply.get('subject', '')}
正文：{reply.get('reply_content', '')}

请根据用户的要求，生成修改后的回复草稿。输出格式必须为 JSON：
{{"subject": "新主题", "content": "新正文"}}
只输出 JSON，不要有其他内容。
"""
    
    messages = [{"role": "system", "content": system_prompt}]
    for msg in conversation_history:
        messages.append(msg)
    messages.append({"role": "user", "content": user_message})
    
    try:
        response = assistant_client.chat.completions.create(
            model=SILICONFLOW_MODEL,
            messages=messages,
            temperature=0.7,
            max_tokens=800
        )
        content = response.choices[0].message.content.strip()
        content = re.sub(r"```json\s*|\s*```", "", content)
        result = json.loads(content)
        return {
            "reply": result,
            "history": conversation_history + [{"role": "user", "content": user_message}, {"role": "assistant", "content": content}]
        }
    except Exception as e:
        print(f"AI 助手错误: {e}")
        return {"error": str(e)}


# ==================== 启动服务 ====================
if __name__ == "__main__":
    from database import init_db
    init_db()
    start_polling(interval=60)
    uvicorn.run(app, host="0.0.0.0", port=8000)