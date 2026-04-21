# knowledge_base.py
import os
import json
import sqlite3
from typing import List, Dict
from openai import OpenAI
from config import SILICONFLOW_API_KEY, SILICONFLOW_BASE_URL, EMBEDDING_MODEL, DB_PATH

# PDF 支持（使用 pdfplumber，更轻量且提取效果好）
try:
    import pdfplumber
except ImportError:
    pdfplumber = None

# Word 支持
try:
    from docx import Document
except ImportError:
    Document = None

client = OpenAI(api_key=SILICONFLOW_API_KEY, base_url=SILICONFLOW_BASE_URL)

def init_knowledge_table():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS product_knowledge
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  chunk TEXT,
                  embedding TEXT,
                  source TEXT)''')
    conn.commit()
    conn.close()

def embed_text(text: str) -> List[float]:
    try:
        response = client.embeddings.create(model=EMBEDDING_MODEL, input=text)
        return response.data[0].embedding
    except Exception as e:
        print(f"Embedding 失败: {e}")
        return []

def add_knowledge_chunk(chunk: str, source: str):
    embedding = embed_text(chunk)
    if embedding:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("INSERT INTO product_knowledge (chunk, embedding, source) VALUES (?, ?, ?)",
                  (chunk, json.dumps(embedding), source))
        conn.commit()
        conn.close()

def split_text(text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
    """简单文本分割，按字符数切分，带重叠"""
    chunks = []
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks

def load_document(file_path: str, save_copy: bool = True, dest_dir: str = "product_docs"):
    """加载文档并分块存储（支持 .txt, .pdf, .docx）"""
    import shutil
    original_filename = os.path.basename(file_path)
    
    # 保存原始文件副本
    if save_copy:
        os.makedirs(dest_dir, exist_ok=True)
        dest_path = os.path.join(dest_dir, original_filename)
        shutil.copy2(file_path, dest_path)
        print(f"原始文件已保存至 {dest_path}")

    ext = os.path.splitext(file_path)[1].lower()
    full_text = ""

    if ext == '.txt':
        with open(file_path, 'r', encoding='utf-8') as f:
            full_text = f.read()
    elif ext == '.pdf':
        if pdfplumber is None:
            raise ImportError("请安装 pdfplumber: uv add pdfplumber")
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    full_text += page_text + "\n"
    elif ext == '.docx':
        if Document is None:
            raise ImportError("请安装 python-docx: uv add python-docx")
        doc = Document(file_path)
        for para in doc.paragraphs:
            full_text += para.text + "\n"
    else:
        raise ValueError(f"不支持的文件类型: {ext}")

    if not full_text.strip():
        print(f"警告: 文件 {file_path} 无文本内容")
        return 0

    chunks = split_text(full_text, chunk_size=500, overlap=50)
    for chunk in chunks:
        # 关键：使用原始文件名作为 source
        add_knowledge_chunk(chunk.strip(), original_filename)
    print(f"已加载 {len(chunks)} 个片段从 {file_path}")
    return len(chunks)

def search_knowledge(query: str, top_k: int = 5) -> List[Dict]:
    """检索知识库（余弦相似度）"""
    q_emb = embed_text(query)
    if not q_emb:
        return []
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, chunk, embedding, source FROM product_knowledge")
    rows = c.fetchall()
    conn.close()
    import math
    def cosine_sim(a, b):
        dot = sum(x*y for x,y in zip(a,b))
        norm_a = math.sqrt(sum(x*x for x in a))
        norm_b = math.sqrt(sum(y*y for y in b))
        return dot/(norm_a*norm_b) if norm_a and norm_b else 0
    results = []
    for row in rows:
        emb = json.loads(row[2])
        sim = cosine_sim(q_emb, emb)
        results.append((sim, row[1], row[3]))
    results.sort(key=lambda x: x[0], reverse=True)
    return [{"chunk": chunk, "source": src, "score": score} for score, chunk, src in results[:top_k]]