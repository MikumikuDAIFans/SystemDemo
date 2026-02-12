import os
import sys
import json
import struct
import glob
import shutil

from pathlib import Path
from sqlalchemy.orm import Session

"""
功能: 预置风格库 (Preinstalls) 批量导入工具
业务逻辑: 
  1. 递归扫描 preinstalls_data 下的 CNC 和 Laser 目录。
  2. 解析每个 PNG 文件的 tEXt 数据块以提取工艺元数据 (AI Prompt, Type, Equipment 等)。
  3. 将解析结果同步至 SQLite 数据库的 preinstalls 表。
  4. 自动关联统一的底图 (panda_raw.jpg)。
"""

# 将 backend 目录加入 sys.path 以确保能正确导入父级模块
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.append(parent_dir)

from database import SessionLocal, Preinstall, init_db
from config import (
    BASE_DIR,
    BACKEND_DIR,
    FRONTEND_DIR,
    PREINSTALLS_DATA_DIR,
    PREINSTALLS_DATA_URL_PREFIX
)

# 统一底图路径配置 (映射至 /preinstalls_data/panda_raw.jpg)
SERVED_RAW_IMAGE = f"{PREINSTALLS_DATA_URL_PREFIX}/panda_raw.jpg"
RAW_IMAGE_PATH = PREINSTALLS_DATA_DIR / "panda_raw.jpg"


def read_payload_from_buffer(buffer):
    """
    功能: 从 PNG 二进制流中提取自定义 tEXt 元数据
    输入: buffer (bytes) - PNG 文件二进制内容
    输出: dict - 解析出的 Payload 字典
    业务逻辑: 
      1. 跳过 PNG 签名。
      2. 循环读取 Chunk，寻找类型为 'tEXt' 且 Key 为 'payload' 的块。
      3. 对其内容进行 Latin-1 解码并解析 JSON。
    """
    offset = 8 # 跳过 PNG 签名
    while offset < len(buffer):
        if offset + 8 > len(buffer):
            break
        
        # 读取长度和类型
        length = struct.unpack('>I', buffer[offset:offset+4])[0]
        chunk_type = buffer[offset+4:offset+8].decode('latin1')
        
        if chunk_type == 'tEXt':
            # 读取数据
            data = buffer[offset+8:offset+8+length]
            try:
                # 根据 PNG 规范，使用 latin1 解码
                content = data.decode('latin1')
                if '\0' in content:
                    key, value = content.split('\0', 1)
                    if key == 'payload':
                        try:
                            return json.loads(value)
                        except json.JSONDecodeError:
                            print("Error decoding JSON payload")
            except Exception as e:
                print(f"Error parsing tEXt chunk: {e}")
        
        # 移动到下一个 Chunk (长度 + 类型 + 数据 + CRC)
        offset += length + 12
    
    return {}

def import_styles():
    """
    功能: 执行风格库全量/增量导入任务
    业务逻辑: 
      1. 初始化数据库表结构。
      2. 遍历/扫描 CNC & Laser 物理目录。
      3. 提取 PNG 内嵌的工艺参数。
      4. 依据 "名称+提示词" 为唯一标识，执行创建或更新数据库记录的操作。
    """
    print(f"Base Dir: {BASE_DIR}")
    print(f"Preinstalls Data Dir: {PREINSTALLS_DATA_DIR}")
    
    # 确保数据库已初始化
    init_db() 
    
    session = SessionLocal()
    
    # 清除现有预设记录以避免重复 (如果需要全量刷新，取消注释)
    # session.query(Preinstall).delete()
    # session.commit()
    # print("Cleared existing preinstall records.")

    # 检查统一底图是否存在
    if not RAW_IMAGE_PATH.exists():
        print(f"Warning: 统一底图未找到，路径为 {RAW_IMAGE_PATH}")
    else:
        print(f"统一底图已找到，路径为 {RAW_IMAGE_PATH}")
        print(f"将通过 {SERVED_RAW_IMAGE} 提供服务")

    # 扫描目标目录: CNC 和 Laser
    target_dirs = ["CNC", "Laser"]
    added_count = 0
    updated_count = 0
    
    for category in target_dirs:
        category_path = PREINSTALLS_DATA_DIR / category
        if not category_path.exists():
            print(f"跳过 {category}: 目录未找到，路径为 {category_path}")
            continue
            
        print(f"正在扫描 {category}...")
        
        # 遍历目录
        for root, dirs, files in os.walk(category_path):
            for filename in files:
                if filename.lower().endswith('.png'):
                    file_path = Path(root) / filename
                    
                    # 计算相对于 PREINSTALLS_DATA_DIR 的路径，用于生成 URL
                    # 例如: Laser/Laser_TagStyleTransfer/image.png
                    relative_path = file_path.relative_to(PREINSTALLS_DATA_DIR)
                    
                    # 将 Windows 路径分隔符转换为 URL 友好的正斜杠
                    relative_path_str = str(relative_path).replace(os.sep, '/')
                    
                    target_image_url = f"{PREINSTALLS_DATA_URL_PREFIX}/{relative_path_str}"
                    
                    try:
                        with open(file_path, 'rb') as f:
                            buffer = f.read()
                        
                        metadata = read_payload_from_buffer(buffer)
                        
                        # 提取字段
                        # 兼容性映射：处理 modle/model 等字段差异
                        modle = metadata.get('modle') or metadata.get('model') 
                        prompt = metadata.get('prompt')
                        task_type = metadata.get('Type')
                        negative_prompt = metadata.get('negative_prompt')
                        
                        # 数值类型安全转换函数
                        def safe_int(v):
                            try: return int(v) if v is not None else None
                            except: return None
                        
                        def safe_float(v):
                            try: return float(v) if v is not None else None
                            except: return None

                        num_inference_steps = safe_int(metadata.get('num_inference_steps'))
                        guidance_scale = safe_float(metadata.get('guidance_scale'))
                        
                        equipment = metadata.get('equipment')
                        label = metadata.get('label')
                        
                        # 如果元数据中没有名称，则使用文件名（不带扩展名）
                        name = metadata.get('name')
                        if not name:
                            name = file_path.stem

                        # 检查记录是否存在 (通过名称 + 提示词作为唯一键)
                        existing_preinstall = session.query(Preinstall).filter_by(name=name, prompt=prompt).first()

                        if existing_preinstall:
                            # 更新现有记录
                            existing_preinstall.raw_image = SERVED_RAW_IMAGE
                            existing_preinstall.target_image = target_image_url
                            existing_preinstall.modle = modle
                            existing_preinstall.Type = task_type
                            existing_preinstall.negative_prompt = negative_prompt
                            existing_preinstall.num_inference_steps = num_inference_steps
                            existing_preinstall.guidance_scale = guidance_scale
                            existing_preinstall.equipment = equipment
                            existing_preinstall.label = label
                            # name 和 prompt 是键，无需更新
                            
                            updated_count += 1
                            # print(f"Updated: {filename} (Name: {name})")
                        else:
                            # 创建新的数据库条目
                            preinstall = Preinstall(
                                raw_image=SERVED_RAW_IMAGE,
                                target_image=target_image_url, 
                                modle=modle,
                                prompt=prompt,
                                Type=task_type,
                                negative_prompt=negative_prompt,
                                num_inference_steps=num_inference_steps,
                                guidance_scale=guidance_scale,
                                equipment=equipment,
                                label=label,
                                name=name
                            )
                            session.add(preinstall)
                            added_count += 1
                            # print(f"Added: {filename} (Name: {name})")
                        
                    except Exception as e:
                        print(f"Failed to import {filename}: {e}")

    session.commit()
    print(f"导入完成。新增 {added_count} 条记录，更新 {updated_count} 条记录。")
    session.close()

if __name__ == "__main__":
    import_styles()