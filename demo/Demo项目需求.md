# 一 需求：

设计一个简单搜索项目Demo，这个Demo可以模拟招聘简历搜索。

完整流程：文本 → Embedding → 向量数据库 → 搜索 → 返回最相似结果

示例文件都在“简历”文件夹里

# 二、Demo整体架构

最简单结构：

```
示例简历文本
     │
     ▼
Embedding模型
(BGE-M3)
     │
     ▼
向量
     │
     ▼
向量数据库
(Qdrant)
     │
     ▼
查询文本
     │
     ▼
Embedding
     │
     ▼
相似度搜索
     │
     ▼
返回最相似简历
```

# 三 项目目录：

```
demo/
  app.py
  data.py
  requirements.txt
  model/
  	 BAAI/
     	bge-m3/
  storage/
      qdrant/
```

解释：

```
models/      Embedding模型
storage/     向量数据库
```



组件要求：

- Embedding模型：BGE-M3 （已经下载完成，在model文件夹里）
- 向量数据库：Qdrant
- 语言：Python



忽略

opencode -s ses_30a340007ffeFSsmMZE7cbWwV3