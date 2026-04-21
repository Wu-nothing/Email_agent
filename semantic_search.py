# semantic_search.py
import json
import math
from typing import List, Dict
from database import get_all_vectors
from ai_analyzer import get_embedding
from rank_bm25 import BM25Okapi
import jieba

def cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x*y for x,y in zip(a,b))
    norm_a = math.sqrt(sum(x*x for x in a))
    norm_b = math.sqrt(sum(y*y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0
    return dot / (norm_a * norm_b)

def semantic_search(query: str, top_k: int = 5) -> List[Dict]:
    """用自然语言搜索历史邮件，返回相关邮件列表"""
    q_emb = get_embedding(query)
    if not q_emb:
        return []
    rows = get_all_vectors()
    results = []
    for msg_id, subject, sender, summary, emb_json, date in rows:
        emb = json.loads(emb_json)
        sim = cosine_similarity(q_emb, emb)
        results.append((sim, subject, sender, summary, date))
    results.sort(key=lambda x: x[0], reverse=True)
    return [
        {"subject": s, "sender": se, "summary": su, "date": d, "score": sc}
        for sc, s, se, su, d in results[:top_k]
    ]

def keyword_search(query, corpus, top_k=5):
    tokenized_corpus = [list(jieba.cut(doc)) for doc in corpus]
    bm25 = BM25Okapi(tokenized_corpus)
    tokenized_query = list(jieba.cut(query))
    scores = bm25.get_scores(tokenized_query)
    # 返回 top_k 索引
    return sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]

def hybrid_search(query, top_k=5, alpha=0.5):
    # 向量检索
    vec_results = semantic_search(query, top_k=10)
    # 关键词检索（需要先获取所有邮件的正文/摘要）
    # 为简化，只对向量结果的前10条进行关键词重排
    docs = [r['summary'] for r in vec_results]
    if not docs:
        return []
    tokenized_docs = [list(jieba.cut(d)) for d in docs]
    bm25 = BM25Okapi(tokenized_docs)
    tokenized_query = list(jieba.cut(query))
    bm25_scores = bm25.get_scores(tokenized_query)
    # 融合分数
    for i, r in enumerate(vec_results):
        r['score'] = alpha * r['score'] + (1-alpha) * (bm25_scores[i] if i < len(bm25_scores) else 0)
    vec_results.sort(key=lambda x: x['score'], reverse=True)
    return vec_results[:top_k]

