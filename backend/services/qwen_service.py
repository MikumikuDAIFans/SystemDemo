import sys
import os

"""
功能: 阿里通义万相 (Qwen-Image-Edit) 图像编辑服务
业务逻辑: 封装大模型 API 调用，支持多 API Key 自动轮询、图片元数据嵌入及备份逻辑。
"""

# 将父目录加入路径，以便导入 config 模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from config import RUNNING_IMAGE_DATA_DIR, TEMP_IMAGES_URL_PREFIX, HISTORY_DIR
import urllib3
import requests
import json

# 禁用不安全请求警告（针对 SSL 忽略场景）
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()

# 从环境变量获取核心配置
API_KEY = os.getenv("API_KEY")
API_URL = os.getenv("API_URL")
MODEL = os.getenv("MODEL")

# API 密钥池，用于处理高频并发时的授权轮询
API_KEYS_POOL_STR = os.getenv("API_KEYS_POOL", "")
API_KEYS = [k.strip() for k in API_KEYS_POOL_STR.split(",") if k.strip()]

# 如果主要的 API_KEY 不在池中，则将其加入首位
if API_KEY and API_KEY not in API_KEYS:
    API_KEYS.insert(0, API_KEY)

def generate_image(image_data, prompt, image2_data=None, negative_prompt="", seed=None, custom_metadata=None, aspect_ratio=None):
    """
    功能: 调用阿里的 Qwen 引擎生成或编辑图像
    输入: 
      image_data (str) - 主输入图的 Base64 数据流
      prompt (str) - 核心提示词
      image2_data (str) - 参考图 (Style/Ref) 的 Base64 数据流
      negative_prompt (str) - 负面提示词
      seed (int, optional) - 随机种子
      custom_metadata (str) - 需嵌入图片的 JSON 元数据
    输出: str - 生成图像在服务器上的访问 URL (及本地存储路径)
    业务逻辑: 
      1. 组装请求 Payload，包含模型参数、种子和提示词。
      2. 轮询 API 密钥池发送 POST 请求。
      3. 解析返回结果，提取图像 URL 并下载。
      4. 利用 PIL 将工艺元数据 (custom_metadata) 写入 PNG 的 tEXt 数据块。
      5. 同步备份生成结果到历史目录。
    """
    if not API_KEYS:
        raise Exception("No API Keys available")

    # 组装基础请求体
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "num_inference_steps": 30,
        "guidance_scale": 7.5
    }

    # 校验输入图是否存在，否则回退为文生图模式
    if image_data and len(image_data) > 100:
        payload["image"] = image_data
    else:
        print("Info: No valid image data provided, proceeding with Text-to-Image generation.")

    if seed is not None:
        try:
            payload["seed"] = int(seed)
        except:
            pass 

    if image2_data and len(image2_data) > 100:
        payload["image2"] = image2_data

    # 日志脱敏处理
    debug_payload = payload.copy()
    if "image" in payload and payload["image"]:
        debug_payload["image"] = f"<base64_data_length: {len(payload['image'])} chars>"
    if "image2" in payload and payload["image2"]:
        debug_payload["image2"] = f"<base64_data_length: {len(payload['image2'])} chars>"
    
    print("\n[Qwen API Payload]:")
    print(json.dumps(debug_payload, indent=2, ensure_ascii=False))
    
    last_exception = None
    proxies = {"http": None, "https": None} # 绕过本地代理

    # 密钥池轮询机制
    for i, current_key in enumerate(API_KEYS):
        try:
            print(f"Attempting with API Key #{i+1} (ends with {current_key[-4:]})...")
            
            headers = {
                "Authorization": f"Bearer {current_key}",
                "Content-Type": "application/json",
                "Connection": "close"
            }
            
            response = requests.post(
                API_URL, 
                headers=headers, 
                json=payload, 
                timeout=120,
                proxies=proxies,
                verify=False
            )
            
            if response.status_code != 200:
                response.raise_for_status()
                
            result = response.json()
            
            if "data" in result and len(result["data"]) > 0:
                image_url = result["data"][0]["url"]
            elif "images" in result:
                image_url = result["images"][0]["url"]
            else:
                raise Exception(f"No image data in response: {result}")

            # 图像本地化与元数据持久化
            try:
                import time
                from pathlib import Path
                
                template_data_dir = RUNNING_IMAGE_DATA_DIR
                filename = f"gen_{int(time.time())}.png"
                local_path = template_data_dir / filename
                
                img_response = requests.get(image_url)
                img_response.raise_for_status()
                
                # 嵌入元数据逻辑 (PNG Chunks)
                try:
                    from PIL import Image
                    from PIL.PngImagePlugin import PngInfo
                    import io
                    
                    image_obj = Image.open(io.BytesIO(img_response.content))
                    metadata = PngInfo()
                    
                    # 过滤大字段，仅保留逻辑元数据
                    meta_payload = payload.copy()
                    for key in ["image", "image2"]:
                        if key in meta_payload: del meta_payload[key]
                            
                    if custom_metadata:
                        try:
                            custom_json = json.loads(custom_metadata)
                            meta_payload.update(custom_json)
                        except:
                            meta_payload["custom_metadata_raw"] = custom_metadata

                    metadata.add_text("payload", json.dumps(meta_payload, ensure_ascii=True))
                    image_obj.save(local_path, "PNG", pnginfo=metadata)
                    
                    # 同时保存到备份目录
                    try:
                        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
                        backup_path = HISTORY_DIR / filename
                        image_obj.save(backup_path, "PNG", pnginfo=metadata)
                    except: pass

                except Exception as meta_error:
                    print(f"Warning: Failed to embed metadata: {meta_error}")
                    with open(local_path, "wb") as f: f.write(img_response.content)
                    
                return f"{TEMP_IMAGES_URL_PREFIX}/{filename}"
            except Exception as download_error:
                print(f"Failed to download generated image: {download_error}")
                return image_url
                
        except Exception as e:
            print(f"Error calling AI API with Key #{i+1}: {e}")
            last_exception = e
            continue

    if last_exception: raise last_exception
    else: raise Exception("All API keys failed with unknown error")
