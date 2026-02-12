import os
import requests
import json
from dotenv import load_dotenv
import time
from pathlib import Path
import urllib3
import sys
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

"""
功能: Google Gemini 2.5 Flash 图像编辑与生成服务
业务逻辑: 封装双图输入 API 调用，支持原生比例控制、会话重试机制、以及 PNG 工艺参数嵌入。
"""

# 将父目录加入路径，以便导入 config 模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import RUNNING_IMAGE_DATA_DIR, TEMP_IMAGES_URL_PREFIX, HISTORY_DIR

# 禁用不安全请求警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()

GOOGLE_API_KEY = os.getenv("GoogleAPIKey")
GOOGLE_URL = os.getenv("GoogleURL")
GOOGLE_MODEL = os.getenv("GOOGLE_MODEL", "gemini-2.5-flash-image")

def create_retry_session(retries=3, backoff_factor=0.5, status_forcelist=(500, 502, 504)):
    """
    功能: 创建具备自动重试机制的 HTTP 会话
    输入: 
      retries (int) - 最大重试次数
      backoff_factor (float) - 退避因子 (指数级延迟)
      status_forcelist (tuple) - 触发重试的状态码
    输出: requests.Session - 增强版的请求对象
    业务逻辑: 使用 urllib3 的 Retry 适配器，处理不稳定的网络连接和临时服务器错误。
    """
    session = requests.Session()
    retry = Retry(
        total=retries,
        read=retries,
        connect=retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

def generate_image_gemini(image_data, prompt, image2_data=None, negative_prompt="", seed=None, custom_metadata=None, aspect_ratio=None):
    """
    功能: 调度 Gemini 模型进行多模态图像处理
    输入: 
      image_data (str) - 主输入图 (Base64)
      prompt (str) - 编辑/生成指令
      image2_data (str) - 风格/参考图 (Base64, 可选)
      aspect_ratio (str) - 原生比例支持 (如 "16:9")
      custom_metadata (str) - 需持久化的工艺参数 (JSON)
    输出: str - 生成结果的本地引用 URL
    业务逻辑: 
      1. 构建 Gemini 专用 inlineData 格式的零件列表 (Parts)。
      2. 校验并映射 aspectRatio 原生属性。
      3. 发送 contentGenerate 多轮推理请求。
      4. 提取 inlineData 返回的图像 Base64 并解码。
      5. 使用 PIL 写入工艺元数据，保存并备份。
    """
    if not GOOGLE_API_KEY:
        raise Exception("No Google API Key available")

    # 构建 API 接入点 URL
    url = f"{GOOGLE_URL}/v1beta/models/{GOOGLE_MODEL}:generateContent?key={GOOGLE_API_KEY}"
    
    # 基础 Base64 解包
    try:
        header, base64_data = image_data.split(",", 1)
        mime_type = header.split(":")[1].split(";")[0]
    except Exception as e:
        raise Exception(f"Invalid image_data format: {e}")

    # 构建多模态零件列表
    parts = []
    full_prompt = prompt
    if negative_prompt:
        full_prompt += f"\n\nNegative prompt: {negative_prompt}"
    
    parts.append({"text": full_prompt})
    
    # 填充主图
    if base64_data and len(base64_data) > 100:
        parts.append({
            "inlineData": {
                "mimeType": mime_type,
                "data": base64_data
            }
        })
    
    # 填充参考图 (如果存在)
    if image2_data:
        try:
            h2, b2 = image2_data.split(",", 1)
            m2 = h2.split(":")[1].split(";")[0]
            parts.append({
                "inlineData": {
                    "mimeType": m2,
                    "data": b2
                }
            })
        except: pass

    # 构建高度定制化的推理配置
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.4,
            "topK": 32,
            "topP": 1,
            "maxOutputTokens": 4096
        }
    }

    if seed is not None:
        try: payload["generationConfig"]["seed"] = int(seed)
        except: pass

    # 处理 Gemini 原生比例映射
    if aspect_ratio:
        valid_ratios = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]
        if aspect_ratio in valid_ratios:
             if "imageConfig" not in payload["generationConfig"]:
                 payload["generationConfig"]["imageConfig"] = {}
             payload["generationConfig"]["imageConfig"]["aspectRatio"] = aspect_ratio
    
    # 日志脱敏与输出
    import copy
    debug_payload = copy.deepcopy(payload)
    for part in debug_payload.get("contents", [{}])[0].get("parts", []):
        if "inlineData" in part:
            part["inlineData"]["data"] = f"<base64_data_length: {len(part['inlineData']['data'])} chars>"
    
    print("\n[Gemini API Payload]:")
    print(json.dumps(debug_payload, indent=2, ensure_ascii=False))

    session = create_retry_session()
    try:
        response = session.post(
            url, 
            headers={"Content-Type": "application/json", "Connection": "close"}, 
            json=payload, 
            timeout=300,
            verify=False # 针对部分企业网环境忽略认证
        )
        
        if response.status_code != 200:
            response.raise_for_status()
            
        result = response.json()
        image_base64 = None
        
        # 深度解析候选结果，提取 inlineData
        if "candidates" in result and len(result["candidates"]) > 0:
            candidate = result["candidates"][0]
            if "content" in candidate and "parts" in candidate["content"]:
                for part in candidate["content"]["parts"]:
                    if "inlineData" in part:
                        image_base64 = part["inlineData"]["data"]
                        break
                    elif "inline_data" in part:
                        image_base64 = part["inline_data"]["data"]
                        break
        
        if not image_base64:
            raise Exception("No image data found in Gemini response")

        # 解码并物理保存
        import base64
        image_bytes = base64.b64decode(image_base64)
        
        template_data_dir = RUNNING_IMAGE_DATA_DIR
        template_data_dir.mkdir(parents=True, exist_ok=True)
        filename = f"gemini_{int(time.time())}.png"
        local_path = template_data_dir / filename
        
        # 针对 PNG 写入工艺元数据
        try:
            from PIL import Image
            from PIL.PngImagePlugin import PngInfo
            import io
            
            image_obj = Image.open(io.BytesIO(image_bytes))
            metadata = PngInfo()
            meta_payload = {"model": GOOGLE_MODEL, "prompt": prompt}
            
            if custom_metadata:
                try: meta_payload.update(json.loads(custom_metadata))
                except: meta_payload["custom_metadata"] = custom_metadata
                    
            metadata.add_text("payload", json.dumps(meta_payload, ensure_ascii=True))
            image_obj.save(local_path, "PNG", pnginfo=metadata)
            
            # 同时执行历史库备份
            try:
                HISTORY_DIR.mkdir(parents=True, exist_ok=True)
                backup_path = HISTORY_DIR / filename
                image_obj.save(backup_path, "PNG", pnginfo=metadata)
            except: pass
                
        except Exception as e:
            print(f"Metadata embedding failed, falling back to raw save: {e}")
            with open(local_path, "wb") as f: f.write(image_bytes)
                
        return f"{TEMP_IMAGES_URL_PREFIX}/{filename}"

    except Exception as e:
        print(f"Error calling Gemini API: {e}")
        raise e
    finally:
        session.close()
