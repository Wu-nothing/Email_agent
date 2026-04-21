# email_fetcher.py
import email
import os
import time
from email.header import decode_header
from typing import List, Dict
from imapclient import IMAPClient

def decode_str(s: str) -> str:
    """解码邮件头部中的中文字符串"""
    if s is None:
        return ""
    decoded = decode_header(s)
    result = []
    for part, charset in decoded:
        if isinstance(part, bytes):
            charset = charset or 'utf-8'
            try:
                part = part.decode(charset, errors='replace')
            except LookupError:
                part = part.decode('utf-8', errors='replace')
        result.append(part)
    return ''.join(result)

def get_email_body(msg) -> str:
    """提取邮件纯文本正文"""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or 'utf-8'
                return payload.decode(charset, errors='replace')
        for part in msg.walk():
            if part.get_content_type().startswith("text/"):
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or 'utf-8'
                return payload.decode(charset, errors='replace')
    else:
        payload = msg.get_payload(decode=True)
        charset = msg.get_content_charset() or 'utf-8'
        return payload.decode(charset, errors='replace')
    return ""

def fetch_unread_emails() -> List[Dict]:
    from config import EMAIL_HOST, EMAIL_PORT, EMAIL_USER, EMAIL_PASS
    from database import is_processed

    try:
        server = IMAPClient(EMAIL_HOST, port=EMAIL_PORT, ssl=True)
        # ID 命令
        client_id = ("name", "Python IMAPClient", "version", "1.0", "vendor", "Python Software Foundation")
        id_params = '("' + '" "'.join(client_id) + '")'
        imap_obj = server._imap
        import imaplib
        if 'ID' not in imaplib.Commands:
            imaplib.Commands['ID'] = ('AUTH',)
        typ, dat = imap_obj._simple_command('ID', id_params)
        if typ == 'OK':
            imap_obj._untagged_response(typ, dat, 'ID')
            print("已向网易邮箱发送 ID 身份信息。")
        else:
            print(f"发送 ID 命令返回非 OK: {typ}, {dat}")
        server.login(EMAIL_USER, EMAIL_PASS)
        print("登录成功")
        server.select_folder("INBOX")
        messages = server.search("UNSEEN")
        if not messages:
            return []
        emails = []
        for msg_id in messages:
            msg_id_str = str(msg_id)
            if is_processed(msg_id_str):
                continue
            data = server.fetch([msg_id], ["RFC822"])
            raw_email = data[msg_id][b"RFC822"]   # 先取原始数据
            msg = email.message_from_bytes(raw_email)   # 再解析
            subject = decode_str(msg.get("Subject", ""))
            sender = decode_str(msg.get("From", ""))
            date = msg.get("Date", "")
            body = get_email_body(msg)
            emails.append({
                "id": msg_id_str,
                "subject": subject,
                "sender": sender,
                "date": date,
                "body": body,
                "raw": raw_email
            })
        server.logout()
        return emails
    except Exception as e:
        print(f"拉取邮件失败: {e}")
        return []

def extract_attachments(msg, save_dir='attachments', max_size_mb=100):
    attachments = []
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    for part in msg.walk():
        if part.get_content_maintype() == 'multipart':
            continue
        content_disposition = part.get('Content-Disposition')
        if content_disposition is None:
            continue
        original_filename = part.get_filename()
        if original_filename:
            # 解码文件名
            decoded = decode_header(original_filename)[0]
            filename = decoded[0]
            if isinstance(filename, bytes):
                try:
                    filename = filename.decode('utf-8')
                except UnicodeDecodeError:
                    filename = filename.decode('latin1')
            # 获取附件二进制数据
            file_data = part.get_payload(decode=True)
            file_size = len(file_data)
            # 检查大小限制
            if file_size > max_size_mb * 1024 * 1024:
                # 超过限制，不保存，只记录元数据
                attachments.append({
                    'original_name': filename,
                    'stored_name': None,
                    'size': file_size,
                    'too_big': True
                })
                continue
            # 正常保存
            safe_filename = f"{int(time.time())}_{filename}"
            filepath = os.path.join(save_dir, safe_filename)
            with open(filepath, 'wb') as f:
                f.write(file_data)
            print(f"附件已保存: {filepath}")
            attachments.append({
                'original_name': filename,
                'stored_name': safe_filename,
                'size': file_size,
                'too_big': False
            })
    return attachments