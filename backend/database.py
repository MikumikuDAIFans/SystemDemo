from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime

import os

"""
功能: 数据库基础配置与模型定义模块
业务逻辑: 使用 SQLAlchemy ORM 管理 SQLite 数据库，定义预置风格表和设计模板表，提供初始化方法。
"""

# 定义 SQLite 数据库文件路径及连接 URL
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLALCHEMY_DATABASE_URL = f"sqlite:///{os.path.join(BASE_DIR, 'app.db')}"

# 创建数据库引擎
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
# 创建本地会话类
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 模型基类
Base = declarative_base()

class Preinstall(Base):
    """
    功能: 预置风格 (Preinstall) 的数据库模型
    输入: 无（由 SQLAlchemy ORM 管理）
    输出: 映射到 'preinstalls' 表及其字段
    业务逻辑: 存储所有画风、背景、任务类型等预置参数，辅助首页顶部卡片渲染和 Prompt 拼接逻辑。
    """
    __tablename__ = "preinstalls"

    id = Column(Integer, primary_key=True, index=True)
    raw_image = Column(String, nullable=True) # 熊猫底图 URL
    target_image = Column(String, nullable=True) # 效果样图 URL
    modle = Column(String, nullable=True) # 使用的模型 (qwen/gemini)
    prompt = Column(Text, nullable=True) # 核心提示词模板
    Type = Column(String, nullable=True) # 任务类型 (如 TagElementTransfer)
    negative_prompt = Column(Text, nullable=True) # 负面提示词
    num_inference_steps = Column(Integer, nullable=True) # 推理步数
    guidance_scale = Column(Float, nullable=True) # 指导系数
    equipment = Column(String, nullable=True) # 设备分类 (cnc/laser)
    label = Column(String, nullable=True) # 分类标签 (逗号分隔)
    name = Column(String, nullable=True) # 风格显示名称

class Template(Base):
    """
    功能: 设计模板 (Template) 的数据库模型
    输入: 无（由 SQLAlchemy ORM 管理）
    输出: 映射到 'templates' 表及其字段
    业务逻辑: 存储供用户参考的具体作品设计稿，包含分类信息、动态标签和关联的工艺参数。
    """
    __tablename__ = "templates"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=True) # 模板标题
    category = Column(String, nullable=True) # 设备分类: 'cnc' 或 'laser'
    tags = Column(String, nullable=True) # 动态标签列表 (逗号分隔)
    image_path = Column(String, nullable=True) # 模板图片 URL 前缀路径
    params = Column(Text, nullable=True) # 序列化后的 JSON 字符串参数
    created_at = Column(DateTime, default=datetime.now)

def init_db():
    """
    功能: 初始化数据库表结构
    输入: 无
    输出: 在本地创建 app.db 并生成所有定义的表
    业务逻辑: 调用 SQLAlchemy 的 create_all 方法根据定义的模型创建相应的表。
    """
    # Base.metadata.drop_all(bind=engine) # 开发环境下如需重置表可启用
    Base.metadata.create_all(bind=engine)
