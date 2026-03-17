"""
评分记录API - 从SQLite数据库获取评分记录
"""
import os
import sys
import sqlite3
import logging
from datetime import datetime
from flask import Blueprint, request, jsonify

# 配置日志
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

scorelist_bp = Blueprint('scorelist', __name__)

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "hr.db")


def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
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
    
    conn.commit()
    conn.close()
    logger.info(f"数据库初始化完成: {DB_PATH}")


@scorelist_bp.route('/api/scorelist', methods=['GET'])
def get_scorelist():
    """获取评分记录列表 - 支持关键字搜索"""
    keyword = request.args.get('keyword', '').strip()
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        if keyword:
            # 模糊搜索
            search_pattern = f'%{keyword}%'
            cursor.execute('''
                SELECT * FROM scores 
                WHERE filename LIKE ? OR name LIKE ? OR query LIKE ? OR reason LIKE ?
                ORDER BY created_at DESC
            ''', (search_pattern, search_pattern, search_pattern, search_pattern))
        else:
            # 获取全部记录
            cursor.execute('SELECT * FROM scores ORDER BY created_at DESC')
        
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            results.append({
                'id': row['id'],
                'filename': row['filename'],
                'name': row['name'],
                'query': row['query'],
                'job_match': row['job_match'],
                'experience': row['experience'],
                'skills': row['skills'],
                'education': row['education'],
                'overall': row['overall'],
                'reason': row['reason'],
                'created_at': row['created_at']
            })
        
        return jsonify({
            'success': True,
            'count': len(results),
            'results': results
        })
    
    except Exception as e:
        logger.error(f"获取评分记录失败: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        })


@scorelist_bp.route('/api/score', methods=['POST'])
def save_score():
    """保存评分记录到数据库"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据为空'})
        
        filename = data.get('filename', '')
        name = data.get('name', '')
        query = data.get('query', '')
        score = data.get('score', {})
        reason = data.get('reason', '')
        content = data.get('content', '')
        
        if not filename:
            return jsonify({'success': False, 'message': '简历文件名为空'})
        
        # 初始化数据库
        init_db()
        
        conn = get_db()
        cursor = conn.cursor()
        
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
        
        logger.info(f"评分记录已保存: {filename}")
        
        return jsonify({'success': True, 'message': '评分记录已保存'})
    
    except Exception as e:
        logger.error(f"保存评分记录失败: {e}")
        return jsonify({'success': False, 'message': str(e)})


# 初始化数据库
init_db()
