"""
Flask主程序 - 简历搜索系统
"""
from flask import Flask, render_template

app = Flask(__name__, template_folder='template')

from api.seek import seek_bp
app.register_blueprint(seek_bp)

@app.route('/')
def index():
    return render_template('seek.html')

if __name__ == "__main__":
    app.run(debug=True, port=5000)
