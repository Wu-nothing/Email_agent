# main.py
import email  # 新增导入
from config import (ENABLE_SEMANTIC_SEARCH, VIP_EMAILS, IMPORTANT_THRESHOLD, NORMAL_THRESHOLD, FEISHU_WEBHOOK, CATEGORY_SCORE_MAP, SILICONFLOW_MODEL)
from customer_analyzer import extract_customer_info, analyze_customer_from_email
from database import get_customer_profile, update_customer_profile, init_db, mark_processed, store_vector
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta
import re
from email_fetcher import fetch_unread_emails, extract_attachments
from ai_analyzer import analyze_email, get_embedding
from feishu_client import send_feishu_briefing, create_feishu_event
from spam_filter import is_ignorable
from ai_analyzer import client
from knowledge_base import search_knowledge
from database import add_pending_reply

def generate_briefing(emails, analyses):
    categories = {
        "要处理": [],
        "需要看": [],
        "待办": [],
        "忽略": []
    }
    todos = []
    for idx, analysis in enumerate(analyses):
        cat = analysis.get("category", "需要看")
        if cat not in categories:
            cat = "需要看"
        if cat == "忽略":
            continue
        mail = emails[idx]
        item = {
            "title": mail['subject'],
            "summary": analysis.get("summary", mail["subject"][:50]),
            "action": analysis.get("action_needed", "无"),
            "deadline": analysis.get("deadline", "无"),
            "suggestion": analysis.get("historical_suggestion", "")
        }
        categories[cat].append(item)
        if cat == "待办" and analysis.get("todo_text", "无") != "无":
            todos.append({
                "summary": analysis["todo_text"],
                "email_subject": mail["subject"]
            })
    total = sum(len(items) for cat_name, items in categories.items() if cat_name != "忽略")
    return categories, todos, total

def parse_deadline(deadline_str: str) -> datetime:
    if deadline_str == "无":
        return datetime.now() + timedelta(days=1)
    match_date = re.match(r"(\d{4})-(\d{2})-(\d{2})", deadline_str)
    if match_date:
        y, m, d = map(int, match_date.groups())
        return datetime(y, m, d, 9, 0)
    match_time = re.match(r"(\d{2}):(\d{2})", deadline_str)
    if match_time:
        h, mi = map(int, match_time.groups())
        now = datetime.now()
        return now.replace(hour=h, minute=mi, second=0, microsecond=0)
    return datetime.now() + timedelta(days=1)

def process_emails():
    print(f"开始处理邮件 - {datetime.now()}")
    emails = fetch_unread_emails()
    if not emails:
        print("无新邮件")
        return

    analyses = []
    for mail in emails:  # 改为 mail
        print(f"处理邮件: {mail['subject']}")

        ignored, rule = is_ignorable(mail['subject'], mail['sender'], mail['body'])
        if ignored:
            print(f"  [前置过滤] {rule}，标记为忽略，跳过 AI 分析")
            analysis = {
                "category": "忽略",
                "summary": mail['subject'][:50],
                "action_needed": "无",
                "deadline": "无",
                "todo_text": "无",
                "reply_templates": {
                    "formal": "",
                    "casual": "",
                    "short": ""
                }
            }
            analyses.append(analysis)
            mark_processed(mail['id'])
            continue

        print(f"  调用 AI 分析...")
        try:
            analysis = analyze_email(mail['subject'], mail['sender'], mail['body'])
        except Exception as e:
            print(f"  AI 分析异常: {e}，跳过此邮件（不标记已读，下次重试）")
            continue

        analyses.append(analysis)

        sender_email, sender_name = extract_customer_info(mail['sender'])
        customer_data = analyze_customer_from_email(
            mail['subject'], mail['sender'], mail['body'], analysis.get('summary', '')
        )
        identity = customer_data.get("identity", "未知")
        subtype = customer_data.get("subtype", "普通")
        score_delta = CATEGORY_SCORE_MAP.get(analysis.get("category"), 0)
        temp_category = analysis.get("category", "需要看")

        if analysis.get("is_product_inquiry"):
            print(f"  检测到产品询问，开始检索知识库...")
            query = analysis.get("summary") or mail['subject']
            knowledge = search_knowledge(query, top_k=3)
            if knowledge:
                context = "\n".join([item['chunk'] for item in knowledge])
                reply_prompt = f"根据以下产品知识回答客户问题：\n{context}\n\n客户问题：{mail['body']}\n\n请生成正式、友好的回复。"
                try:
                    reply_response = client.chat.completions.create(
                        model=SILICONFLOW_MODEL,
                        messages=[{"role": "user", "content": reply_prompt}],
                        temperature=0.5,
                        max_tokens=500
                    )
                    generated_reply = reply_response.choices[0].message.content
                    add_pending_reply(
                        msg_id=mail['id'],
                        to_email=sender_email,
                        subject=f"Re: {mail['subject']}",
                        original_subject=mail['subject'],
                        summary=analysis.get("summary", "")[:100],
                        reply_content=generated_reply
                    )
                    print(f"  已根据知识库生成待回复邮件: {mail['subject']}")
                except Exception as e:
                    print(f"  知识库生成回复失败: {e}")

        update_customer_profile(
            sender_email, sender_name, temp_category,
            subtype=subtype,
            identity=identity,
            key_points=customer_data['key_points'],
            preferences=customer_data['preferences'],
            score_delta=score_delta
        )

        profile = get_customer_profile(sender_email)
        is_vip = False
        for vip_pattern in VIP_EMAILS:
            if vip_pattern in sender_email:
                is_vip = True
                break

        if is_vip:
            final_category = "重要客户"
        else:
            current_score = profile.get("score", 0) if profile else 0
            if current_score >= IMPORTANT_THRESHOLD:
                final_category = "重要客户"
            elif current_score <= NORMAL_THRESHOLD:
                final_category = "普通客户"
            else:
                final_category = profile.get("category", "普通客户") if profile else "普通客户"

        if profile and final_category != profile.get("category"):
            update_customer_profile(
                sender_email, sender_name, final_category,
                subtype=profile.get("subtype", "普通"),
                identity=profile.get("identity", "未知"),
                key_points=customer_data['key_points'],
                preferences=customer_data['preferences'],
                score_delta=0
            )
            print(f"客户 {sender_email} 类别已更新为 {final_category}")

        deadline_str = analysis.get("deadline", "")
        urgency = 0
        if deadline_str and deadline_str != "无":
            try:
                deadline_date = parse_deadline(deadline_str)
                if deadline_date < datetime.now() + timedelta(days=1):
                    urgency = 1
            except:
                pass

        process_type = "需回复"
        action = analysis.get("action_needed", "")
        if "查看" in action or "下载" in action or "审阅" in action:
            process_type = "需处理"

        labels = []
        if process_type == "需回复":
            labels.append("需回复")
        if process_type == "需处理":
            labels.append("需处理")
        if analysis.get("category") == "要处理":
            labels.append("紧急")
        labels_str = ",".join(labels)

        reply_templates = analysis.get("reply_templates", {})
        reply_content = reply_templates.get("formal", "")

        if reply_content:
            msg = email.message_from_bytes(mail['raw'])  # 使用模块 email
            attachments = extract_attachments(msg)
            add_pending_reply(
                msg_id=mail['id'],
                to_email=sender_email,
                subject=f"Re: {mail['subject']}",
                original_subject=mail['subject'],
                summary=analysis.get("summary", "")[:100],
                reply_content=reply_content,
                process_type=process_type,
                deadline=deadline_str if deadline_str != "无" else None,
                urgency=urgency,
                original_body=mail['body'][:2000],
                labels=labels_str,
                received_at=datetime.now(),
                attachments=attachments
            )
            # 实时推送紧急邮件
            if urgency == 1:
                try:
                    import requests
                    from config import FEISHU_WEBHOOK
                    if FEISHU_WEBHOOK:
                        message = f"🔔 紧急邮件提醒\n\n发件人：{sender_email}\n主题：{mail['subject']}\n摘要：{analysis.get('summary', '')}\n请立即处理！"
                        requests.post(FEISHU_WEBHOOK, json={"msg_type": "text", "content": {"text": message}}, timeout=5)
                except Exception as e:
                    print(f"实时推送失败: {e}")
            print(f"已添加待处理邮件: {mail['subject']}")

        if ENABLE_SEMANTIC_SEARCH:
            text_for_embed = f"主题：{mail['subject']}\n发件人：{mail['sender']}\n摘要：{analysis.get('summary','')}\n正文：{mail['body'][:500]}"
            emb = get_embedding(text_for_embed)
            if emb:
                email_date = mail.get('date', '')
                try:
                    date_obj = parsedate_to_datetime(email_date)
                    date_str = date_obj.strftime('%Y-%m-%d')
                except:
                    date_str = datetime.now().strftime('%Y-%m-%d')
                store_vector(mail['id'], mail['subject'], mail['sender'], mail['body'],
                             analysis.get('summary',''), date_str, emb, analysis.get('category', '需要看'))

        mark_processed(mail['id'])

    categories, todos, total = generate_briefing(emails, analyses)
    ignored_count = len(emails) - total
    print(f"DEBUG: 准备推送简报，total={total}, ignored={ignored_count}, webhook={FEISHU_WEBHOOK[:50]}...")
    send_feishu_briefing(categories, todos, total, ignored_count)

    for todo in todos:
        start_time = parse_deadline(todo.get('deadline', '无'))
        description = f"来自邮件：{todo['email_subject']}"
        create_feishu_event(todo['summary'], start_time, description=description)

    print(f"处理完成，共 {len(emails)} 封邮件")

def run():
    init_db()
    from config import SCORE_DECAY_DAYS
    from database import decay_scores, get_last_decay_date, set_last_decay_date
    from datetime import datetime
    last_decay = get_last_decay_date()
    if last_decay.year == 2000 and last_decay.month == 1 and last_decay.day == 1:
        print("首次运行，跳过衰减（无需衰减历史数据）")
        set_last_decay_date(datetime.now())
    else:
        days_since_decay = (datetime.now() - last_decay).days
        if days_since_decay >= SCORE_DECAY_DAYS:
            print(f"距离上次分数衰减已过去 {days_since_decay} 天，执行衰减...")
            decay_scores(decay_days=SCORE_DECAY_DAYS, decay_factor=0.9)
            set_last_decay_date(datetime.now())
        else:
            print(f"距离上次衰减 {days_since_decay} 天，尚未达到 {SCORE_DECAY_DAYS} 天，跳过衰减")
    process_emails()

if __name__ == "__main__":
    run()