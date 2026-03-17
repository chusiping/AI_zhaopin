"""
简历搜索API
"""
import os
import sys
import logging
import numpy as np
import json
import re
import time
from datetime import datetime
from flask import Blueprint, request, jsonify
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient

# 配置日志 - 写入到log目录
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "log")
log_filename = datetime.now().strftime("%Y_%m_%d_%H%M%S") + ".log"
log_filepath = os.path.join(LOG_DIR, log_filename)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filepath, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from data import load_resumes

# 导入配置
try:
    from config import GLM_API_KEY
except ImportError:
    GLM_API_KEY = None

# 导入GLM客户端
try:
    from zai import ZhipuAiClient
    GLM_SDK_AVAILABLE = True
except ImportError:
    GLM_SDK_AVAILABLE = False
    logger.warning("zai-sdk未安装，将使用备用方案")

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


def call_glm(prompt, max_retries=3):
    """调用GLM模型API - 使用官方SDK"""
    if not GLM_API_KEY or GLM_API_KEY == "your-api-key-here":
        raise Exception("请在config.py中配置GLM_API_KEY")
    
    if not GLM_SDK_AVAILABLE:
        raise Exception("请先安装 zai-sdk: pip install zai-sdk")
    
    last_error = None
    for attempt in range(max_retries):
        try:
            logger.info(f"调用GLM API (尝试 {attempt + 1}/{max_retries})")
            
            client = ZhipuAiClient(api_key=GLM_API_KEY)
            response = client.chat.completions.create(
                model="glm-4.6v",
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            content = response.choices[0].message.content
            return content
            
        except Exception as e:
            last_error = str(e)
            logger.warning(f"GLM API错误 (尝试 {attempt + 1}/{max_retries}): {e}")
            
            if attempt < max_retries - 1:
                time.sleep(2)
    
    raise Exception(f"GLM API调用失败，已重试{max_retries}次: {last_error}")


def parse_glm_response(response_text):
    """解析GLM返回的JSON评分结果"""
    try:
        # 尝试直接解析JSON
        return json.loads(response_text)
    except:
        # 如果直接解析失败，尝试提取JSON部分
        json_match = re.search(r'\{[^{}]*\}', response_text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except:
                pass
        
        # 如果都失败，返回默认评分
        return {
            "score": {
                "job_match": 3,
                "experience": 3,
                "skills": 3,
                "education": 3,
                "overall": 3
            },
            "reason": response_text[:100] if response_text else "无法解析评分结果"
        }


@seek_bp.route('/api/score', methods=['POST'])
def score_resume():
    """对简历候选人进行评分 - 使用GLM模型"""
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
        
        # 调用GLM模型
        glm_response = call_glm(prompt)
        logger.info(f"GLM返回: {glm_response[:200]}...")
        
        # 解析返回结果
        score_data = parse_glm_response(glm_response)
        
        # 提取姓名（从文件名中）
        name = ""
        if filename:
            import re
            # 尝试从文件名中提取姓名
            name_match = re.search(r'[-_](.+?)[-_]?(?:男|女|\\.docx)', filename)
            if name_match:
                name = name_match.group(1)
        
        result = {
            "success": True,
            "filename": filename,
            "name": name,
            "score": score_data.get("score", {}),
            "reason": score_data.get("reason", "")
        }
        
        # 保存到数据库
        try:
            save_score_to_db(filename, name, query, score_data.get("score", {}), score_data.get("reason", ""), content)
        except Exception as db_err:
            logger.warning(f"保存评分记录失败: {db_err}")
        
        logger.info(f"评分完成: {filename}")
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"评分出错: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"success": False, "message": str(e)})


def save_score_to_db(filename, name, query, score, reason, content):
    """保存评分到SQLite数据库"""
    import sqlite3
    import os
    
    DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "hr.db")
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            name TEXT,
            query TEXT,
            job_match INTEGER,
            experience INTEGER,
            skills INTEGER,
            education INTEGER,
            overall REAL,
            reason TEXT,
            content TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        INSERT INTO scores (filename, name, query, job_match, experience, skills, education, overall, reason, content)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        filename,
        name,
        query,
        score.get('job_match', 0),
        score.get('experience', 0),
        score.get('skills', 0),
        score.get('education', 0),
        score.get('overall', 0),
        reason,
        content[:500] if content else ''
    ))
    
    conn.commit()
    conn.close()
    logger.info(f"评分记录已保存到数据库: {filename}")
