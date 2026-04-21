import sqlite3
import json
from config import DB_PATH

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
c.execute("SELECT sender_email, key_points FROM customer_profiles")
rows = c.fetchall()
for email, kp_json in rows:
    if not kp_json:
        continue
    try:
        data = json.loads(kp_json)
        if isinstance(data, list):
            # 转换为字典，每个点计数为1
            new_dict = {item: 1 for item in data}
            new_json = json.dumps(new_dict, ensure_ascii=False)
            c.execute("UPDATE customer_profiles SET key_points = ? WHERE sender_email = ?", (new_json, email))
            print(f"已转换 {email} 的 key_points")
    except:
        pass
conn.commit()
conn.close()
print("迁移完成")