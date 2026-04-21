# migrate_customer_scores.py
"""
一次性迁移脚本：
1. 为缺少 score 字段的客户设置初始积分（基于 total_emails 估算）
2. 将所有客户的积分限制在 MAX_SCORE 以内
"""
import sqlite3
from config import DB_PATH, MAX_SCORE

def init_scores():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # 确保 customer_profiles 表存在且有 score 列
    c.execute("PRAGMA table_info(customer_profiles)")
    cols = [col[1] for col in c.fetchall()]
    if 'score' not in cols:
        print("customer_profiles 表缺少 score 列，请先运行 init_db() 或检查数据库版本。")
        conn.close()
        return
    
    # 1. 为 score 为 NULL 或 0 且 total_emails > 0 的客户设置初始积分
    c.execute("SELECT sender_email, total_emails FROM customer_profiles WHERE score IS NULL OR score = 0")
    rows = c.fetchall()
    for email, total in rows:
        # 初始积分 = min(total_emails // 2, MAX_SCORE)
        initial = min(total // 2, MAX_SCORE)
        c.execute("UPDATE customer_profiles SET score = ? WHERE sender_email = ?", (initial, email))
        print(f"客户 {email} 初始积分设置为 {initial}")
    
    # 2. 将所有超过 MAX_SCORE 的积分限制为 MAX_SCORE
    c.execute("UPDATE customer_profiles SET score = ? WHERE score > ?", (MAX_SCORE, MAX_SCORE))
    affected = c.rowcount
    print(f"已将 {affected} 个客户的积分上限调整为 {MAX_SCORE}")
    
    conn.commit()
    conn.close()
    print("迁移完成")

if __name__ == "__main__":
    init_scores()