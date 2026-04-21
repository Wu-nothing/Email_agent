# spam_filter.py
from config import ENABLE_SPAM_FILTER, SPAM_DOMAINS, SPAM_SUBJECT_KEYWORDS, SPAM_BODY_KEYWORDS

def is_ignorable(subject: str, sender: str, body: str) -> tuple:
    """
    检查邮件是否应该被忽略（广告/垃圾）
    返回 (is_ignored, matched_rule)
    """
    if not ENABLE_SPAM_FILTER:
        return False, ""

    # 1. 检查发件人域名
    for domain in SPAM_DOMAINS:
        if domain.lower() in sender.lower():
            return True, f"发件人域名匹配: {domain}"

    # 2. 检查主题关键词
    for kw in SPAM_SUBJECT_KEYWORDS:
        if kw.lower() in subject.lower():
            return True, f"主题关键词匹配: {kw}"

    # 3. 检查正文关键词（只检查前500字符，避免性能问题）
    short_body = body[:500]
    for kw in SPAM_BODY_KEYWORDS:
        if kw.lower() in short_body.lower():
            return True, f"正文关键词匹配: {kw}"

    return False, ""