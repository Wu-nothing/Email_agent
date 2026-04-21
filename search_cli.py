# search_cli.py
import sys
from semantic_search import semantic_search

def main():
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = input("请输入搜索内容: ")
    
    results = semantic_search(query, top_k=5)
    if not results:
        print("未找到相关邮件。")
        return
    
    print(f"\n找到 {len(results)} 条相关邮件：\n")
    for idx, r in enumerate(results, 1):
        print(f"{idx}. 主题：{r['subject']}")
        print(f"   发件人：{r['sender']}")
        print(f"   日期：{r['date']}")
        print(f"   摘要：{r['summary']}")
        print(f"   相似度：{r['score']:.2f}\n")

if __name__ == "__main__":
    main()