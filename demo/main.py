"""
向量数据库演示 - 最简单的文本→Embedding→向量数据库→搜索流程
"""
import numpy as np
from sentence_transformers import SentenceTransformer
import json

# ========== 1. 模拟向量数据库 (使用简单的Python列表) ==========
class SimpleVectorDB:
    def __init__(self):
        self.documents = []  # 存储原始文本
        self.embeddings = []  # 存储向量
    
    def add(self, text: str, embedding: np.ndarray):
        """添加文档到数据库"""
        self.documents.append(text)
        self.embeddings.append(embedding)
    
    def search(self, query_embedding: np.ndarray, top_k: int = 3):
        """向量相似度搜索 - 使用余弦相似度"""
        # 计算余弦相似度
        similarities = []
        for emb in self.embeddings:
            # 余弦相似度 = cos(θ) = (A·B) / (||A|| × ||B||)
            sim = np.dot(query_embedding, emb) / (
                np.linalg.norm(query_embedding) * np.linalg.norm(emb)
            )
            similarities.append(sim)
        
        # 获取top_k最相似的索引
        top_indices = np.argsort(similarities)[-top_k:][::-1]
        
        # 返回结果
        results = []
        for idx in top_indices:
            results.append({
                "text": self.documents[idx],
                "similarity": float(similarities[idx])
            })
        return results


# ========== 2. 主流程演示 ==========
def main():
    print("=" * 60)
    print("向量数据库演示 - 文本 → Embedding → 向量搜索")
    print("=" * 60)
    
    # Step 1: 加载Embedding模型
    print("\n[Step 1] 加载Embedding模型...")
    model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
    print(f"模型维度: {model.get_sentence_embedding_dimension()}")
    
    # Step 2: 准备文档库
    print("\n[Step 2] 准备文档库...")
    documents = [
        "人工智能是研究、开发用于模拟、延伸和扩展人的智能的理论、方法、技术及应用系统的一门新的技术科学。",
        "机器学习是人工智能的一个分支，专门研究计算机怎样模拟或实现人类的学习行为。",
        "深度学习是机器学习的分支，是一种以人工神经网络为架构，对数据进行表征学习的算法。",
        "Python是一种广泛使用的高级编程语言，支持多种编程范式。",
        "Java是一种面向对象的编程语言，具有一次编写多处运行的特点。",
        "今天天气很好，阳光明媚，适合出去游玩。",
        "我喜欢吃苹果，苹果是一种营养丰富的水果。",
        "中国的首都是北京，北京是中国的政治文化中心。",
    ]
    for doc in documents:
        print(f"  - {doc[:30]}...")
    
    # Step 3: 生成Embedding并存储
    print("\n[Step 3] 生成Embedding并存储到向量数据库...")
    db = SimpleVectorDB()
    embeddings = model.encode(documents)
    
    for doc, emb in zip(documents, embeddings):
        db.add(doc, emb)
        print(f"  ✓ 已存储: {doc[:20]}... (向量维度: {len(emb)})")
    
    # Step 4: 执行搜索
    print("\n[Step 4] 执行向量搜索...")
    query = "学习编程应该选什么语言？"
    print(f"查询: {query}")
    
    # 将查询转换为向量
    query_embedding = model.encode([query])[0]
    
    # 搜索相似文档
    results = db.search(query_embedding, top_k=3)
    
    # 输出结果
    print("\n" + "=" * 60)
    print("搜索结果 (按相似度排序):")
    print("=" * 60)
    for i, result in enumerate(results, 1):
        print(f"\n{i}. 相似度: {result['similarity']:.4f}")
        print(f"   内容: {result['text']}")
    
    # 工作流程图示
    print("\n" + "=" * 60)
    print("工作流程原理:")
    print("=" * 60)
    print("""
    1. 文本预处理 → 分词、清洗
           ↓
    2. Embedding模型 → 将文本转换为高维向量(384维)
           ↓
    3. 向量数据库 → 存储向量 + 原始文本
           ↓
    4. 搜索时 → 将查询转为向量 → 计算余弦相似度 → 返回top_k结果
    """)


if __name__ == "__main__":
    main()
