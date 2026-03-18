"""
Flask主程序 - 简历搜索系统
"""
import os
import sys
import logging
from datetime import datetime
from flask import Flask, render_template

# 创建日志目录
LOG_DIR = os.path.join(os.path.dirname(__file__), "log")

# 生成日志文件名
log_filename = datetime.now().strftime("%Y_%m_%d_%H%M%S") + ".log"
log_filepath = os.path.join(LOG_DIR, log_filename)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filepath, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder='template', static_folder='skin', static_url_path='/skin')

# 注册蓝图
from api.seek import seek_bp
from api.scorelist import scorelist_bp, init_db

app.register_blueprint(seek_bp)
app.register_blueprint(scorelist_bp)

# 初始化数据库
init_db()

# 页面路由
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/seek')
def seek():
    return render_template('seek.html')

@app.route('/scorelist')
def scorelist():
    return render_template('scorelist.html')

if __name__ == "__main__":
    logger.info(f"========== 简历搜索系统启动 ==========")
    logger.info(f"日志文件: {log_filepath}")
    logger.info(f"访问地址: http://localhost:5000")
    logger.info(f"========================================")
    app.run(debug=True, port=5000)
