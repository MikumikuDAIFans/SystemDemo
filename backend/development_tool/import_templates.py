import os
import sys
import sqlite3
from pathlib import Path

"""
功能: 参考底图库 (Templates) 自动扫描与入库工具
业务逻辑: 
  1. 扫描 templates_data 目录。
  2. 依据文件名关键字 (如 'cnc') 自动猜测设备分类。
  3. 为每个新发现的图片在数据库 templates 表中创建记录。
  4. 支持物理文件 URL 自动生成与基本标题格式化。
"""

# 将 backend 目录加入 sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.append(parent_dir)

from database import SessionLocal, Template, init_db
from config import TEMPLATES_DATA_DIR, TEMPLATES_DATA_URL_PREFIX

def import_templates():
    """
    功能: 批量导入参考模板图
    输入: 无 (从 config.TEMPLATES_DATA_DIR 扫描)
    输出: 无 (更新数据库)
    业务逻辑: 
      1. 检查物理目录是否存在。
      2. 迭代所有受支持的图像后缀文件。
      3. 排除已在库的重复路径。
      4. 自动推断 category (cnc/laser) 和格式化显示标题。
    """
    print(f"Scanning templates in: {TEMPLATES_DATA_DIR}")
    
    init_db()
    session = SessionLocal()
    
    # 支持的图像格式
    extensions = {'.png', '.jpg', '.jpeg', '.webp'}
    added_count = 0
    skipped_count = 0
    
    if not TEMPLATES_DATA_DIR.exists():
        print(f"Error: Templates directory not found at {TEMPLATES_DATA_DIR}")
        return

    for file in TEMPLATES_DATA_DIR.iterdir():
        if file.is_file() and file.suffix.lower() in extensions:
            # 构建资源映射 URL
            image_url = f"{TEMPLATES_DATA_URL_PREFIX}/{file.name}"
            
            # 以路径作为唯一性判定
            existing = session.query(Template).filter_by(image_path=image_url).first()
            
            if not existing:
                # 依据文件名简单的分类推断
                category = 'laser'
                if 'cnc' in file.name.lower():
                    category = 'cnc'
                
                # 创建默认入库项
                new_template = Template(
                    title=file.stem.replace('_', ' ').title(),
                    category=category,
                    image_path=image_url,
                    tags="Auto-imported",
                    params="{}"
                )
                session.add(new_template)
                added_count += 1
            else:
                skipped_count += 1

    session.commit()
    session.close()
    
    print(f"\nImport Summary:")
    print(f"  Added: {added_count}")
    print(f"  Existing/Skipped: {skipped_count}")

if __name__ == "__main__":
    import_templates()
