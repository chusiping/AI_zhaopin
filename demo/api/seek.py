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
    client = get_client()
    
    collections = client.get_collections().collections
    collection_names = [c.name for c in collections]
    logger.info(f"已有集合: {collection_names}")
    
    if COLLECTION_NAME not in collection_names:
        logger.info(f"创建集合: {COLLECTION_NAME}")
        from qdrant_client.models import Distance, VectorParams, PointStruct
        import hashlib
        
        vector_size = int(model.get_sentence_embedding_dimension())
        logger.info(f"向量维度: {vector_size}")
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
        )
        
        resumes = load_resumes()
        logger.info(f"加载了 {len(resumes)} 份简历")
        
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
    """简历搜索接口"""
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
        client = get_client()
        
        query_embedding = model.encode(query)
        logger.info("生成查询向量完成")
        
        result_obj = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_embedding.tolist(),
            limit=10
        )
        logger.info(f"查询结果: {result_obj}")
        
        if result_obj is None or result_obj.points is None:
            logger.error("搜索结果为空")
            return jsonify({"success": False, "message": "搜索结果为空"})
        
        results = result_obj.points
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
