"""
简历数据处理模块
"""
import os
from docx import Document
from typing import List, Dict

RESUME_DIR = os.path.join(os.path.dirname(__file__), "简历")


def read_docx(file_path: str) -> str:
    """读取docx文件内容"""
    doc = Document(file_path)
    paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
    return "\n".join(paragraphs)


def load_resumes() -> List[Dict[str, str]]:
    """加载所有简历文件"""
    resumes = []
    
    if not os.path.exists(RESUME_DIR):
        print(f"警告: 简历目录不存在: {RESUME_DIR}")
        return resumes
    
    for filename in os.listdir(RESUME_DIR):
        if filename.endswith(".docx"):
            file_path = os.path.join(RESUME_DIR, filename)
            try:
                content = read_docx(file_path)
                resumes.append({
                    "id": filename,
                    "filename": filename,
                    "content": content
                })
                print(f"已加载: {filename}")
            except Exception as e:
                print(f"读取失败 {filename}: {e}")
    
    return resumes


if __name__ == "__main__":
    resumes = load_resumes()
    print(f"\n共加载 {len(resumes)} 份简历")
    for r in resumes:
        print(f"- {r['filename']}: {len(r['content'])} 字符")
