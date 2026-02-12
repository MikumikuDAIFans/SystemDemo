import os
from pathlib import Path

"""
功能: 后端全局配置模块
业务逻辑: 定义项目所有核心目录、URL前缀、环境变量加载逻辑，是整个后端系统的路径与授权基石。
"""

# 基础目录定义
# BACKEND_DIR: 指向 backend/ 目录
BACKEND_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
# BASE_DIR: 指向项目根目录 SystemDemo/
BASE_DIR = BACKEND_DIR.parent
# FRONTEND_DIR: 指向 frontend/ 目录
FRONTEND_DIR = BASE_DIR / "frontend"

# 存储目录定义
# RUNNING_IMAGE_DATA_DIR: 运行时产生的临时图像存储位置（原 template_data）
RUNNING_IMAGE_DATA_DIR = BACKEND_DIR / "running_image_data"
STATIC_DIR = FRONTEND_DIR / "static"
# PREINSTALLS_DATA_DIR: 预置的风格化图片资源库（原 data）
PREINSTALLS_DATA_DIR = BACKEND_DIR / "preinstalls_data"
# TEMPLATES_DATA_DIR: 供用户参考的设计模板图片库
TEMPLATES_DATA_DIR = BACKEND_DIR / "templates_data"
# HISTORY_DIR: 生成历史记录的备份目录
HISTORY_DIR = BACKEND_DIR / "history"

# 确保所有必要目录存在
RUNNING_IMAGE_DATA_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
PREINSTALLS_DATA_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DATA_DIR.mkdir(parents=True, exist_ok=True)

# 静态资源访问的前端 URL 前缀
TEMP_IMAGES_URL_PREFIX = "/temp_images"
STATIC_URL_PREFIX = "/static"
PREINSTALLS_DATA_URL_PREFIX = "/preinstalls_data"
TEMPLATES_DATA_URL_PREFIX = "/templates_data"

# 提示词提取配置
# SYSPT_PATH: 指向智能提示词提取系统所需的系统提示词文件 (syspt.txt)
if (BACKEND_DIR / "syspt.txt").exists():
    SYSPT_PATH = BACKEND_DIR / "syspt.txt"
else:
    SYSPT_PATH = BASE_DIR / "syspt.txt"

# .env 环境变量文件路径
ENV_PATH = BACKEND_DIR / ".env"

def load_env(path):
    """
    功能: 从指定文件加载环境变量并解析为字典
    输入: path (str/Path) - .env 文件的绝对或相对路径
    输出: config (dict) - 包含 key-value 对的配置字典
    业务逻辑: 逐行读取文件，忽略空行和以 '#' 开头的注释行，按第一个 '=' 分隔键值对。
    """
    config = {}
    if not os.path.exists(path):
        return config
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key, value = line.split('=', 1)
                config[key.strip()] = value.strip()
    return config

# 加载环境变量并导出核心配置常量
_env_config = load_env(ENV_PATH)
# API_KEY: 硅基流动 (SiliconFlow) 或通义万相的核心授权密钥
API_KEY = _env_config.get("API_KEY", "")
# API_KEYS_POOL: 多密钥池支持 (备用)
API_KEYS_POOL = _env_config.get("API_KEYS_POOL", "")
# MODEL_TAG_ANALYSE: 提示词反推所使用的视觉模型 ID
MODEL_TAG_ANALYSE = _env_config.get("TagAnalyseMode", "Qwen/Qwen3-VL-32B-Instruct")
