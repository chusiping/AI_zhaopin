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



# 改进讨论

------

## 🧠 一、先给你结论（非常重要）

👉 **硬性条件 → 放在检索阶段（前）**
 👉 **软性条件 → 放在大模型阶段（后）**

------

## 🟢 二、检索阶段（Embedding / 向量搜索）

这一层的目标是：

尽量“不要漏人”（高召回）可多一点，也不要漏掉好人

------

## ✅ 适合放这里的条件（硬过滤）

这些是**必须满足的**：

- 学历（本科/硕士）
- 工作年限（≥3年）
- 技术关键词（Python / Java）
- 城市（上海 / 北京）
- 是否有某类经验（推荐系统 / NLP）

## 一个很重要的认知升级

你可以把整个系统理解成：

| 层级      | 作用         | 类比          |
| --------- | ------------ | ------------- |
| Embedding | 找“像不像”   | HR筛简历      |
| Filter    | 卡硬条件     | 学历/年限筛选 |
| LLM       | 判断“好不好” | 面试官        |

再精炼一点：

先尽量别漏人（Recall）
再尽量选对人（Precision）

# 会话session

opencode -s ses_30a340007ffeFSsmMZE7cbWwV3