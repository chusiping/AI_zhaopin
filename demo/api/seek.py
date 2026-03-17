"""
简历搜索API
"""
import os
import sys
import logging
import numpy as np
from flask import Blueprint, request, jsonify
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from data import load_resumes

seek_bp = Blueprint('seek', __name__)

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "model", "BAAI", "bge-m3")
STORAGE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "qdrant")
COLLECTION_NAME = "resumes"

_model = None
_client = None


def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_PATH)
    return _model


def get_client():
    global _client
    if _client is None:
        _client = QdrantClient(path=STORAGE_PATH)
    return _client


def ensure_indexed():
    """确保简历已索引"""
    logger.info("开始检查索引...")
    model = get_model()
    
    try:
        client = QdrantClient(path=STORAGE_PATH)
    except Exception as e:
        logger.error(f"连接Qdrant失败: {e}")
        return
    
    collections = client.get_collections()
    collection_names = [c.name for c in collections.collections]
    logger.info(f"已有集合: {collection_names}")
    
    need_reindex = False
    
    if COLLECTION_NAME not in collection_names:
        logger.info(f"创建集合: {COLLECTION_NAME}")
        need_reindex = True
    else:
        logger.info("集合已存在，检查数据...")
        try:
            count = client.count(collection_name=COLLECTION_NAME)
            logger.info(f"集合中已有 {count} 条数据")
            if count.count == 0:
                need_reindex = True
        except Exception as e:
            logger.error(f"检查数据失败: {e}")
            need_reindex = True
    
    if need_reindex:
        from qdrant_client.models import Distance, VectorParams, PointStruct
        import hashlib
        
        # 如果集合不存在则创建
        if COLLECTION_NAME not in collection_names:
            vector_size = int(model.get_sentence_embedding_dimension())
            logger.info(f"向量维度: {vector_size}")
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
            )
        
        # 删除旧集合重新创建
        try:
            client.delete_collection(collection_name=COLLECTION_NAME)
            logger.info("已删除旧集合")
        except:
            pass
        
        vector_size = int(model.get_sentence_embedding_dimension())
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
        )
        
        resumes = load_resumes()
        logger.info(f"加载了 {len(resumes)} 份简历")
        
        if not resumes:
            logger.warning("没有简历可索引")
            return
        
        points = []
        for resume in resumes:
            logger.info(f"处理简历: {resume['filename']}")
            embedding = model.encode(resume["content"])
            point_id = hashlib.md5(resume["id"].encode()).hexdigest()
            points.append(PointStruct(
                id=point_id,
                vector=embedding.tolist(),
                payload={
                    "id": resume["id"],
                    "filename": resume["filename"],
                    "content": resume["content"]
                }
            ))
        
        if points:
            client.upsert(collection_name=COLLECTION_NAME, points=points)
        logger.info(f"已索引 {len(resumes)} 份简历")


@seek_bp.route('/api/seek', methods=['GET', 'POST'])
def seek():
    """简历搜索接口 - 支持多关键字AND/OR组合搜索"""
    query = ""
    
    if request.method == 'GET':
        query = request.args.get('q', '')
    else:
        data = request.get_json()
        query = data.get('q', '') if data else ''
    
    if not query:
        return jsonify({"success": False, "message": "请输入搜索关键词"})
    
    try:
        logger.info(f"收到搜索请求: {query}")
        ensure_indexed()
        logger.info("索引检查完成")
        
        model = get_model()
        
        try:
            client = QdrantClient(path=STORAGE_PATH)
        except Exception as e:
            logger.error(f"连接Qdrant失败: {e}")
            return jsonify({"success": False, "message": f"数据库连接失败: {e}"})
        
        # 解析搜索关键字
        # 空格 = AND（所有条件都要满足）
        # 逗号 = OR（满足任一即可）
        query = query.strip()
        
        # 先检查是否包含逗号（OR）
        if ',' in query:
            or_keywords = [k.strip() for k in query.split(',') if k.strip()]
            and_keywords = []
            for kw in or_keywords:
                if ' ' in kw:
                    and_keywords.extend([k.strip() for k in kw.split(' ') if k.strip()])
            # OR模式：逗号分隔的关键词，任一匹配即可
            logger.info(f"OR搜索模式，关键字: {or_keywords}")
            results = search_or(client, model, or_keywords)
        elif ' ' in query:
            # AND模式：空格分隔的关键词，所有都匹配
            and_keywords = [k.strip() for k in query.split(' ') if k.strip()]
            logger.info(f"AND搜索模式，关键字: {and_keywords}")
            results = search_and(client, model, and_keywords)
        else:
            # 普通搜索：单个关键词
            logger.info(f"普通搜索模式，关键字: {query}")
            query_embedding = model.encode(query)
            result_obj = client.query_points(
                collection_name=COLLECTION_NAME,
                query=query_embedding.tolist(),
                limit=10
            )
            results = result_obj.points if result_obj and result_obj.points else []
        
        logger.info(f"搜索完成，找到 {len(results)} 条结果")
        
        resumes = []
        for r in results:
            if r.payload:
                content = r.payload.get("content", "")
            else:
                content = ""
            resumes.append({
                "filename": r.payload.get("filename", "") if r.payload else "",
                "score": round(r.score, 4) if r.score else 0,
                "content": content[:500] + "..." if len(content) > 500 else content
            })
        
        return jsonify({
            "success": True,
            "query": query,
            "count": len(resumes),
            "results": resumes
        })
    
    except Exception as e:
        logger.error(f"搜索出错: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"success": False, "message": str(e)})


def search_or(client, model, keywords):
    """OR搜索：任一关键字匹配即可"""
    all_results = {}
    
    for keyword in keywords:
        logger.info(f"OR搜索 - 关键字: {keyword}")
        query_embedding = model.encode(keyword)
        result_obj = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_embedding.tolist(),
            limit=10
        )
        
        if result_obj and result_obj.points:
            for r in result_obj.points:
                pid = r.id
                if pid not in all_results:
                    all_results[pid] = {"point": r, "match_count": 0, "total_score": 0}
                all_results[pid]["match_count"] += 1
                all_results[pid]["total_score"] += r.score if r.score else 0
    
    # 按匹配数量和总分排序
    sorted_results = sorted(
        all_results.values(),
        key=lambda x: (x["match_count"], x["total_score"]),
        reverse=True
    )
    
    return [r["point"] for r in sorted_results[:10]]


def search_and(client, model, keywords):
    """AND搜索：所有关键字都必须匹配"""
    keyword_results = []
    
    for keyword in keywords:
        logger.info(f"AND搜索 - 关键字: {keyword}")
        query_embedding = model.encode(keyword)
        result_obj = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_embedding.tolist(),
            limit=10
        )
        
        if result_obj and result_obj.points:
            keyword_results.append({r.id: r for r in result_obj.points})
        else:
            return []  # 任何关键字没结果则返回空
    
    if not keyword_results:
        return []
    
    # 取所有结果的交集（id必须在所有关键字的结果中存在）
    common_ids = set(keyword_results[0].keys())
    for result in keyword_results[1:]:
        common_ids &= set(result.keys())
    
    # 提取交集中的结果，并按平均得分排序
    final_results = []
    for pid in common_ids:
        scores = [result[pid].score for result in keyword_results if pid in result]
        avg_score = sum(scores) / len(scores) if scores else 0
        point = keyword_results[0][pid]
        # 创建一个新的结果对象，包含平均得分
        final_results.append((point, avg_score))
    
    # 按平均得分排序
    final_results.sort(key=lambda x: x[1], reverse=True)
    
    return [r[0] for r in final_results[:10]]


@seek_bp.route('/api/score', methods=['POST'])
def score_resume():
    """对简历候选人进行评分"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "message": "请求数据为空"})
        
        filename = data.get('filename', '')
        content = data.get('content', '')
        query = data.get('query', '')
        
        if not content:
            return jsonify({"success": False, "message": "简历内容为空"})
        
        if not query:
            return jsonify({"success": False, "message": "搜索关键词为空"})
        
        logger.info(f"开始评分: {filename}, 关键词: {query}")
        
        # 构建评分prompt
        prompt = f"""请根据以下招聘需求，对候选人的简历进行评分和评价。

招聘需求/搜索关键词: {query}

简历内容:
{content}

请从以下维度进行评分（每项1-5分）:
1. 岗位匹配度 - 候选人是否符合招聘需求
2. 经验相关性 - 候选人的工作经验是否相关
3. 技能匹配度 - 候选人具备的技能是否匹配
4. 教育背景 - 教育程度和专业是否合适
5. 综合评分 - 综合考虑以上因素给出总分

请用以下JSON格式返回评分结果:
{{
    "score": {{
        "job_match": 分数(1-5),
        "experience": 分数(1-5),
        "skills": 分数(1-5),
        "education": 分数(1-5),
        "overall": 分数(1-5)
    }},
    "reason": "详细评价理由，50-100字左右"
}}

只返回JSON，不要其他内容。"""
        
        # 使用sentence-transformers的模型生成回复（这里用embedding模拟，实际可用LLM）
        # 由于没有接入LLM，我们用向量相似度来模拟评分
        model = get_model()
        
        # 分析简历与招聘需求的语义匹配程度
        query_emb = model.encode(query)
        content_emb = model.encode(content)
        
        # 计算基础相似度
        base_similarity = np.dot(query_emb, content_emb) / (np.linalg.norm(query_emb) * np.linalg.norm(content_emb))
        
        # 基于相似度生成模拟评分
        overall_score = min(5, max(1, round(base_similarity * 5 + 2, 1)))
        
        # 根据关键词生成评价
        keywords_in_content = []
        query_keywords = query.replace(',', ' ').replace('  ', ' ').split()
        for kw in query_keywords:
            if kw.lower() in content.lower():
                keywords_in_content.append(kw)
        
        match_ratio = len(keywords_in_content) / len(query_keywords) if query_keywords else 0
        
        job_match = min(5, max(1, int(match_ratio * 5 + 2)))
        experience = min(5, max(1, int(overall_score - 0.5)))
        skills = min(5, max(1, int(overall_score - 0.3)))
        education = min(5, max(1, int(overall_score - 0.2)))
        
        # 生成评价理由
        reasons = []
        if keywords_in_content:
            reasons.append(f"简历中包含关键词: {', '.join(keywords_in_content)}")
        else:
            reasons.append("简历内容与招聘需求有一定相关性")
        
        if job_match >= 4:
            reasons.append("岗位匹配度较高")
        elif job_match >= 3:
            reasons.append("岗位匹配度一般")
        else:
            reasons.append("岗位匹配度较低")
        
        if overall_score >= 4:
            reasons.append("综合表现优秀")
        elif overall_score >= 3:
            reasons.append("综合表现良好")
        else:
            reasons.append("综合表现一般，建议进一步面试了解")
        
        reason_text = "，".join(reasons)
        
        result = {
            "success": True,
            "filename": filename,
            "score": {
                "job_match": job_match,
                "experience": experience,
                "skills": skills,
                "education": education,
                "overall": overall_score
            },
            "reason": reason_text
        }
        
        logger.info(f"评分完成: {filename}, 得分: {overall_score}")
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"评分出错: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"success": False, "message": str(e)})
