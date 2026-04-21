# database.py
import sqlite3
import json
from datetime import datetime
from config import DB_PATH, ENABLE_SEMANTIC_SEARCH, MAX_SCORE, SCORE_DECAY_DAYS, DECAY_FACTOR

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # 创建表
    c.execute('''CREATE TABLE IF NOT EXISTS processed_emails
                 (msg_id TEXT PRIMARY KEY, processed_at TIMESTAMP)''')
    if ENABLE_SEMANTIC_SEARCH:
        c.execute('''CREATE TABLE IF NOT EXISTS email_vectors
                     (msg_id TEXT PRIMARY KEY, subject TEXT, sender TEXT,
                      body TEXT, summary TEXT, date TEXT, embedding TEXT, created_at TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS pending_replies
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  msg_id TEXT NOT NULL,
                  to_email TEXT NOT NULL,
                  subject TEXT NOT NULL,
                  original_subject TEXT,
                  summary TEXT,
                  reply_content TEXT NOT NULL,
                  created_at TIMESTAMP,
                  sent INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS customer_profiles
                 (sender_email TEXT PRIMARY KEY,
                  sender_name TEXT,
                  category TEXT,
                  subtype TEXT,
                  identity TEXT,
                  total_emails INTEGER,
                  last_contact_date TEXT,
                  key_points TEXT,
                  preferences TEXT,
                  score INTEGER DEFAULT 0,
                  is_vip INTEGER DEFAULT 0,
                  created_at TIMESTAMP,
                  updated_at TIMESTAMP)''')
    # 产品知识库表
    c.execute('''CREATE TABLE IF NOT EXISTS product_knowledge
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  chunk TEXT,
                  embedding TEXT,
                  source TEXT)''')

    # 文档管理表
    c.execute('''CREATE TABLE IF NOT EXISTS knowledge_documents
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  filename TEXT NOT NULL,
                  filepath TEXT NOT NULL,
                  upload_time TIMESTAMP,
                  chunk_count INTEGER DEFAULT 0)''')

    # 在 init_db() 的 conn.commit() 之前添加
    c.execute("PRAGMA table_info(email_vectors)")
    cols = [col[1] for col in c.fetchall()]
    if 'category' not in cols:
        c.execute("ALTER TABLE email_vectors ADD COLUMN category TEXT")


    # 迁移：
    c.execute("PRAGMA table_info(email_vectors)")
    cols = [col[1] for col in c.fetchall()]
    if 'sender' not in cols:
        c.execute("ALTER TABLE email_vectors ADD COLUMN sender TEXT")
    # 迁移：为 customer_profiles 添加缺失的列
    c.execute("PRAGMA table_info(customer_profiles)")
    cols = [col[1] for col in c.fetchall()]
    if 'subtype' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN subtype TEXT")
    if 'identity' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN identity TEXT")
    if 'is_vip' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN is_vip INTEGER DEFAULT 0")

    # 迁移：为 pending_replies 添加新字段
    c.execute("PRAGMA table_info(pending_replies)")
    cols = [col[1] for col in c.fetchall()]
    if 'process_type' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN process_type TEXT DEFAULT '需回复'")
    if 'status' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN status TEXT DEFAULT 'pending'")
    if 'deadline' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN deadline TEXT")
    if 'urgency' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN urgency INTEGER DEFAULT 0")
    if 'original_body' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN original_body TEXT")
    if 'original_subject' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN original_subject TEXT")
    if 'received_at' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN received_at TIMESTAMP")
    if 'labels' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN labels TEXT")
    if 'attachments' not in cols:
        c.execute("ALTER TABLE pending_replies ADD COLUMN attachments TEXT")

    conn.commit()
    conn.close()

def mark_processed(msg_id: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO processed_emails (msg_id, processed_at) VALUES (?, ?)",
              (msg_id, datetime.now()))
    conn.commit()
    conn.close()

def is_processed(msg_id: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT 1 FROM processed_emails WHERE msg_id = ?", (msg_id,))
    exists = c.fetchone() is not None
    conn.close()
    return exists

def store_vector(msg_id: str, subject: str, sender: str, body: str, summary: str, date: str, embedding: list):
    if not ENABLE_SEMANTIC_SEARCH:
        return
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO email_vectors (msg_id, subject, sender, body, summary, date, embedding, created_at) VALUES (?,?,?,?,?,?,?,?)",
              (msg_id, subject, sender, body, summary, date, json.dumps(embedding), datetime.now()))
    conn.commit()
    conn.close()

def get_all_vectors():
    if not ENABLE_SEMANTIC_SEARCH:
        return []
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT msg_id, subject, sender, summary, embedding, date FROM email_vectors")
    rows = c.fetchall()
    conn.close()
    return rows

def get_customer_profile(sender_email: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT sender_name, category, subtype, identity, total_emails, last_contact_date, key_points, preferences, score, is_vip FROM customer_profiles WHERE sender_email = ?",
              (sender_email,))
    row = c.fetchone()
    conn.close()
    if row:
        key_points_json = row[6]
        if key_points_json:
            kp_dict = json.loads(key_points_json)
            sorted_kp = sorted(kp_dict.items(), key=lambda x: x[1], reverse=True)
            top_kp = [kp for kp, _ in sorted_kp[:3]]
        else:
            top_kp = []
        return {
            "sender_name": row[0],
            "category": row[1],
            "subtype": row[2],
            "identity": row[3],
            "total_emails": row[4],
            "last_contact_date": row[5],
            "key_points": top_kp,
            "preferences": json.loads(row[7]) if row[7] else {},
            "score": row[8] or 0,
            "is_vip": bool(row[9])
        }
    return None

def update_customer_profile(sender_email: str, sender_name: str, category: str,
                            subtype: str = None, identity: str = None,
                            key_points: list = None, preferences: dict = None,
                            score_delta: int = 0):
    if key_points is None:
        key_points = []
    if preferences is None:
        preferences = {}
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute("SELECT total_emails, last_contact_date, score, subtype, identity, key_points FROM customer_profiles WHERE sender_email = ?",
              (sender_email,))
    row = c.fetchone()
    if row:
        total = row[0] + 1
        last_date = now
        old_score = row[2] if row[2] is not None else 0
        new_score = old_score + score_delta
        if new_score > MAX_SCORE:
            new_score = MAX_SCORE
        old_subtype = row[3] or "普通"
        old_identity = row[4] or "未知"
        final_subtype = subtype if subtype is not None else old_subtype
        final_identity = identity if identity is not None else old_identity
        old_key_points_json = row[5] or "{}"
        old_key_points_dict = json.loads(old_key_points_json)
    else:
        total = 1
        last_date = now
        new_score = score_delta
        final_subtype = subtype if subtype is not None else "普通"
        final_identity = identity if identity is not None else "未知"
        old_key_points_dict = {}

    for kp in key_points:
        if kp in old_key_points_dict:
            old_key_points_dict[kp] += 1
        else:
            old_key_points_dict[kp] = 1

    new_key_points_json = json.dumps(old_key_points_dict, ensure_ascii=False)

    existing_prefs = {}
    if row:
        old_prefs_json = c.execute("SELECT preferences FROM customer_profiles WHERE sender_email = ?", (sender_email,)).fetchone()[0]
        if old_prefs_json:
            existing_prefs = json.loads(old_prefs_json)
    all_preferences = {**existing_prefs, **preferences}

    c.execute('''INSERT OR REPLACE INTO customer_profiles
                 (sender_email, sender_name, category, subtype, identity,
                  total_emails, last_contact_date, key_points, preferences,
                  score, is_vip, created_at, updated_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                         COALESCE((SELECT is_vip FROM customer_profiles WHERE sender_email=?), 0),
                         COALESCE((SELECT created_at FROM customer_profiles WHERE sender_email=?), ?), ?)''',
              (sender_email, sender_name, category, final_subtype, final_identity,
               total, last_date, new_key_points_json, json.dumps(all_preferences, ensure_ascii=False),
               new_score, sender_email, sender_email, now, now))
    conn.commit()
    conn.close()
    return new_score

def decay_scores(decay_days: int = SCORE_DECAY_DAYS, decay_factor: float = DECAY_FACTOR):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        UPDATE customer_profiles 
        SET score = CAST(score * ? AS INTEGER)
        WHERE julianday('now') - julianday(last_contact_date) > ?
    """, (decay_factor, decay_days))
    affected = c.rowcount
    conn.commit()
    conn.close()
    print(f"分数衰减完成，共更新 {affected} 个客户")
    return affected

def get_last_decay_date():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    c.execute("SELECT value FROM meta WHERE key = 'last_decay_date'")
    row = c.fetchone()
    conn.close()
    if row:
        from datetime import datetime
        return datetime.fromisoformat(row[0])
    else:
        from datetime import datetime
        return datetime(2000, 1, 1)

def set_last_decay_date(date):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_decay_date', ?)", (date.isoformat(),))
    conn.commit()
    conn.close()

def get_briefing_stats(days: int = 7):
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM email_vectors WHERE date >= ?", (cutoff,))
    total = c.fetchone()[0]
    c.execute("SELECT subject, sender, summary, date FROM email_vectors WHERE date >= ? ORDER BY date DESC LIMIT 20", (cutoff,))
    rows = c.fetchall()
    recent_emails = [{"subject": r[0], "sender": r[1], "summary": r[2], "date": r[3]} for r in rows]
    conn.close()
    return {"total": total, "recent_emails": recent_emails}

def get_all_customers():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("PRAGMA table_info(customer_profiles)")
    cols = [col[1] for col in c.fetchall()]
    if 'identity' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN identity TEXT")
    if 'subtype' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN subtype TEXT")
    if 'is_vip' not in cols:
        c.execute("ALTER TABLE customer_profiles ADD COLUMN is_vip INTEGER DEFAULT 0")
    conn.commit()
    c.execute("""
        SELECT sender_email, sender_name, identity, key_points, preferences, score, total_emails, last_contact_date
        FROM customer_profiles
        ORDER BY total_emails DESC
    """)
    rows = c.fetchall()
    conn.close()
    result = []
    for row in rows:
        email, name, identity, key_points_json, preferences_json, score, total, last_date = row
        kp_dict = {}
        if key_points_json:
            try:
                parsed = json.loads(key_points_json)
                if isinstance(parsed, dict):
                    kp_dict = parsed
                elif isinstance(parsed, list):
                    for kp in parsed:
                        kp_dict[kp] = kp_dict.get(kp, 0) + 1
            except:
                pass
        sorted_kp = sorted(kp_dict.items(), key=lambda x: x[1], reverse=True)
        top_kp = [kp for kp, _ in sorted_kp[:3]]
        preferences = json.loads(preferences_json) if preferences_json else {}
        portrait_parts = []
        if top_kp:
            portrait_parts.append("，".join(top_kp))
        if preferences:
            pref_text = "，".join([f"{k}:{v}" for k, v in list(preferences.items())[:2]])
            if pref_text:
                portrait_parts.append(pref_text)
        portrait = "；".join(portrait_parts) if portrait_parts else "暂无"
        result.append({
            "email": email,
            "name": name or "",
            "identity": identity or "未知",
            "portrait": portrait,
            "score": score or 0,
            "total_emails": total or 0,
            "last_contact_date": last_date or ""
        })
    return result

def update_customer_vip(email: str, is_vip: bool):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE customer_profiles SET is_vip = ? WHERE sender_email = ?", (1 if is_vip else 0, email))
    conn.commit()
    conn.close()

def update_customer_category(email: str, category: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE customer_profiles SET category = ? WHERE sender_email = ?", (category, email))
    conn.commit()
    conn.close()

def update_customer_subtype(email: str, subtype: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE customer_profiles SET subtype = ? WHERE sender_email = ?", (subtype, email))
    conn.commit()
    conn.close()

def update_customer_identity(email: str, identity: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE customer_profiles SET identity = ? WHERE sender_email = ?", (identity, email))
    conn.commit()
    conn.close()

def add_pending_reply(msg_id, to_email, subject, original_subject, summary, reply_content,
                      process_type='需回复', deadline=None, urgency=0, original_body='',
                      labels='', received_at=None, attachments=None):
    if received_at is None:
        received_at = datetime.now()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    attachments_json = json.dumps(attachments) if attachments else None
    c.execute('''INSERT INTO pending_replies 
                 (msg_id, to_email, subject, original_subject, summary, reply_content,
                  process_type, status, deadline, urgency, original_body, labels, received_at, created_at, sent, attachments)
                 VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, 0, ?)''',
              (msg_id, to_email, subject, original_subject, summary, reply_content,
               process_type, deadline, urgency, original_body, labels, received_at, datetime.now(), attachments_json))
    conn.commit()
    conn.close()

def get_pending_replies(status=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # 关联 customer_profiles 表获取发件人姓名和身份
    sql = """
        SELECT pr.id, pr.msg_id, pr.to_email, pr.subject, pr.original_subject, pr.summary, pr.reply_content,
               pr.process_type, pr.status, pr.deadline, pr.urgency, pr.original_body, pr.labels, pr.received_at, pr.created_at, pr.attachments,
               COALESCE(cp.sender_name, '') AS sender_name, COALESCE(cp.identity, '') AS identity
        FROM pending_replies pr
        LEFT JOIN customer_profiles cp ON pr.to_email = cp.sender_email
    """
    if status:
        sql += " WHERE pr.status = ? ORDER BY pr.urgency DESC, pr.deadline ASC"
        params = (status,)
    else:
        sql += " ORDER BY pr.urgency DESC, pr.deadline ASC"
        params = ()
    c.execute(sql, params)
    rows = c.fetchall()
    conn.close()
    result = []
    for row in rows:
        attachments = []
        if len(row) > 15 and row[15]:
            try:
                attachments = json.loads(row[15])
            except (json.JSONDecodeError, TypeError):
                attachments = []
        result.append({
            "id": row[0],
            "msg_id": row[1],
            "to_email": row[2],
            "subject": row[3],
            "original_subject": row[4],
            "summary": row[5],
            "reply_content": row[6],
            "process_type": row[7],
            "status": row[8],
            "deadline": row[9],
            "urgency": row[10],
            "original_body": row[11],
            "labels": row[12],
            "received_at": row[13],
            "created_at": row[14],
            "attachments": attachments,
            "sender_name": row[16],
            "identity": row[17]
        })
    return result

def mark_reply_sent(reply_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE pending_replies SET sent = 1 WHERE id = ?", (reply_id,))
    conn.commit()
    conn.close()

def update_reply_content(reply_id: int, new_content: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE pending_replies SET reply_content = ? WHERE id = ?", (new_content, reply_id))
    conn.commit()
    conn.close()

def update_reply_status(reply_id: int, new_status: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE pending_replies SET status = ? WHERE id = ?", (new_status, reply_id))
    conn.commit()
    conn.close()

def delete_pending_reply(reply_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM pending_replies WHERE id = ?", (reply_id,))
    conn.commit()
    conn.close()

def get_knowledge_sources():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT DISTINCT source FROM product_knowledge")
    rows = c.fetchall()
    conn.close()
    return [row[0] for row in rows]

def delete_knowledge_by_source(source: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM product_knowledge WHERE source = ?", (source,))
    conn.commit()
    conn.close()

def update_reply_subject_and_content(reply_id: int, subject: str, content: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE pending_replies SET subject = ?, reply_content = ? WHERE id = ?", (subject, content, reply_id))
    conn.commit()
    conn.close()

def get_history_mails(sender_email: str, current_msg_id: str, limit: int = 5):
    """获取该发件人的历史邮件摘要（从 email_vectors 表中查询）"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # 假设 email_vectors 表中有 sender 字段（发件人邮箱）和 date, summary
    c.execute("""
        SELECT subject, summary, date FROM email_vectors 
        WHERE sender = ? AND msg_id != ? 
        ORDER BY date DESC LIMIT ?
    """, (sender_email, current_msg_id, limit))
    rows = c.fetchall()
    conn.close()
    return [{"subject": r[0], "summary": r[1], "date": r[2]} for r in rows]

def add_knowledge_document(filename, filepath, chunk_count):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO knowledge_documents (filename, filepath, upload_time, chunk_count) VALUES (?, ?, ?, ?)",
              (filename, filepath, datetime.now(), chunk_count))
    conn.commit()
    conn.close()

def delete_document_record(filename):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM knowledge_documents WHERE filename = ?", (filename,))
    conn.commit()
    conn.close()

def get_briefing_stats_advanced():
    from datetime import datetime, timedelta
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # 1. 待处理邮件统计（pending）
    c.execute("SELECT COUNT(*) FROM pending_replies WHERE status = 'pending'")
    total_pending = c.fetchone()[0]
    
    # 紧急：urgency = 1
    c.execute("SELECT COUNT(*) FROM pending_replies WHERE status = 'pending' AND urgency = 1")
    urgent_count = c.fetchone()[0]
    c.execute("SELECT deadline FROM pending_replies WHERE status = 'pending' AND urgency = 1 AND deadline IS NOT NULL ORDER BY deadline ASC LIMIT 1")
    urgent_earliest_row = c.fetchone()
    urgent_earliest = urgent_earliest_row[0] if urgent_earliest_row else "无"
    
    # 重要：urgency = 0 且 deadline 为今天或明天
    tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    c.execute("SELECT COUNT(*) FROM pending_replies WHERE status = 'pending' AND urgency = 0 AND deadline IS NOT NULL AND deadline <= ?", (tomorrow,))
    important_count = c.fetchone()[0]
    c.execute("SELECT deadline FROM pending_replies WHERE status = 'pending' AND urgency = 0 AND deadline IS NOT NULL ORDER BY deadline ASC LIMIT 1")
    important_earliest_row = c.fetchone()
    important_earliest = important_earliest_row[0] if important_earliest_row else "无"
    
    # 普通：其余
    normal_count = total_pending - urgent_count - important_count
    c.execute("SELECT deadline FROM pending_replies WHERE status = 'pending' AND urgency = 0 AND (deadline IS NULL OR deadline > ?) ORDER BY deadline ASC LIMIT 1", (tomorrow,))
    normal_earliest_row = c.fetchone()
    normal_earliest = normal_earliest_row[0] if normal_earliest_row else "无"
    
    # 2. 待办提醒（取最近3条 pending 且 todo_text 非空）
    c.execute("SELECT todo_text FROM pending_replies WHERE status = 'pending' AND todo_text IS NOT NULL AND todo_text != '无' ORDER BY created_at DESC LIMIT 3")
    todos = [{"summary": row[0]} for row in c.fetchall()]
    
    # 3. 本月处理邮件数
    now = datetime.now()
    month_start = now.replace(day=1).strftime('%Y-%m-%d')
    c.execute("SELECT COUNT(*) FROM pending_replies WHERE status = 'done' AND received_at >= ?", (month_start,))
    monthly_processed = c.fetchone()[0]
    
    # 4. 客户邮件分布（最近7天，按 sender 分组，取前5名+其他）
    cutoff = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    c.execute("SELECT sender, COUNT(*) FROM email_vectors WHERE date >= ? GROUP BY sender ORDER BY COUNT(*) DESC LIMIT 5", (cutoff,))
    rows = c.fetchall()
    distribution = [{"sender": r[0], "count": r[1]} for r in rows]
    c.execute("SELECT COUNT(*) FROM email_vectors WHERE date >= ?", (cutoff,))
    total_mails = c.fetchone()[0]
    other_count = total_mails - sum(d['count'] for d in distribution)
    if other_count > 0:
        distribution.append({"sender": "其他", "count": other_count})
    
    conn.close()
    return {
        "total": total_pending,
        "urgent_count": urgent_count,
        "urgent_earliest": urgent_earliest,
        "important_count": important_count,
        "important_earliest": important_earliest,
        "normal_count": normal_count,
        "normal_earliest": normal_earliest,
        "todos": todos,
        "monthly_processed": monthly_processed,
        "customer_distribution": distribution
    }